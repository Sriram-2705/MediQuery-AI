"""
Patient Embedding Pipeline — Main Entry Point.

Reads patient records from a JSON file, converts each record into a
structured medical document, generates vector embeddings using
SentenceTransformers (all-MiniLM-L6-v2), and persists them in a
ChromaDB collection for downstream RAG retrieval.

Usage:
    python -m vector_embedding.embed_patients          # uses default path
    python -m vector_embedding.embed_patients --json path/to/data.json
"""

import argparse
import logging
import os
import sys
import time
from pathlib import Path

from .embedding_utils import (
    CHROMA_DB_PATH,
    COLLECTION_NAME,
    _get_chroma_client,
    get_embedding_model,
    load_patient_data,
    patient_to_document,
    normalized_patient_to_document,
)
from .normalization import normalize_dataset

# ---------------------------------------------------------------------------
# Logging Configuration
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Core Pipeline
# ---------------------------------------------------------------------------
def build_embeddings(
    json_path: str,
    db_path: str | None = None,
    collection_name: str = COLLECTION_NAME,
    batch_size: int = 32,
) -> None:
    """Run the full embedding pipeline.

    1. Normalize raw patient records JSON.
    2. Convert to normalized patient representation.
    3. Generate documents with citation tags.
    4. Generate embeddings and upsert into ChromaDB.
    """
    start = time.perf_counter()
    db_path = db_path or CHROMA_DB_PATH

    # --- 1. Normalize and Load patient records ---------------------------
    normalized_json_path = json_path.replace(".json", "_normalized.json")
    try:
        normalize_dataset(json_path, normalized_json_path)
    except Exception as ne:
        logger.error("Failed to run data normalization: %s", ne)
        sys.exit(1)

    import json
    try:
        logger.info("Loading normalized records from %s", normalized_json_path)
        with open(normalized_json_path, "r", encoding="utf-8") as f:
            normalized_data = json.load(f)
        patients = normalized_data.get("patients", [])
    except Exception as exc:
        logger.error("Failed to load normalized patient records: %s", exc)
        sys.exit(1)

    if not patients:
        logger.warning("No normalized patient records found — nothing to embed.")
        return

    # --- 2. Convert to documents -----------------------------------------
    documents: list[str] = []
    ids: list[str] = []
    metadatas: list[dict] = []

    for patient in patients:
        pat_details = patient.get("patient", {})
        pid = pat_details.get("patient_id", {}).get("value", "UNKNOWN")
        doc = normalized_patient_to_document(patient)
        documents.append(doc)
        ids.append(f"doc_{pid}")
        
        # Extract conditions, meds, labs list
        cond_list = [c.get("value", "") for c in patient.get("conditions", [])]
        med_list = [m.get("name", {}).get("value", "") for m in patient.get("medications", [])]
        lab_list = [l.get("test_name", {}).get("value", "") for l in patient.get("lab_results", [])]
        
        metadatas.append(
            {
                "patient_id": pid,
                "patient_name": pat_details.get("name", {}).get("value", "N/A"),
                "age": int(pat_details.get("age", {}).get("value", 0)),
                "gender": pat_details.get("gender", {}).get("value", "N/A"),
                "conditions": ", ".join(filter(None, cond_list)),
                "medications": ", ".join(filter(None, med_list)),
                "lab_tests": ", ".join(filter(None, lab_list)),
            },
        )

    logger.info("Converted %d patient records to documents with provenance tags", len(documents))

    # --- 3. Generate embeddings ------------------------------------------
    model = get_embedding_model()
    logger.info("Generating embeddings for %d documents …", len(documents))

    embeddings = model.encode(
        documents,
        batch_size=batch_size,
        show_progress_bar=True,
        normalize_embeddings=True,
    )
    embeddings_list = [emb.tolist() for emb in embeddings]
    logger.info("Embeddings generated — shape: (%d, %d)", len(embeddings_list), len(embeddings_list[0]))

    # --- 4. Store in ChromaDB --------------------------------------------
    client = _get_chroma_client(db_path)
    collection = client.get_or_create_collection(name=collection_name)

    # Upsert in batches to handle large datasets gracefully
    total = len(documents)
    for i in range(0, total, batch_size):
        end = min(i + batch_size, total)
        collection.upsert(
            ids=ids[i:end],
            documents=documents[i:end],
            metadatas=metadatas[i:end],
            embeddings=embeddings_list[i:end],
        )
        logger.info("Upserted batch %d–%d / %d", i + 1, end, total)

    elapsed = time.perf_counter() - start

    # --- 5. Summary ------------------------------------------------------
    print("\n" + "=" * 60)
    print("  PATIENT EMBEDDING PIPELINE — SUMMARY")
    print("=" * 60)
    print(f"  Patients processed  : {len(patients)}")
    print(f"  Vectors stored      : {collection.count()}")
    print(f"  ChromaDB location   : {os.path.abspath(db_path)}")
    print(f"  Collection name     : {collection_name}")
    print(f"  Embedding model     : all-MiniLM-L6-v2")
    print(f"  Embedding dimension : {len(embeddings_list[0])}")
    print(f"  Time elapsed        : {elapsed:.2f}s")
    print("=" * 60 + "\n")

    logger.info("Pipeline completed successfully in %.2fs", elapsed)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def main() -> None:
    """Parse CLI arguments and run the embedding pipeline."""
    parser = argparse.ArgumentParser(
        description="Generate patient record embeddings and store in ChromaDB.",
    )
    import sys
    sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from config import JSON_DATA_PATH

    parser.add_argument(
        "--json",
        type=str,
        default=JSON_DATA_PATH,
        help=f"Path to the patient JSON file (default: {JSON_DATA_PATH}).",
    )
    parser.add_argument(
        "--db-path",
        type=str,
        default=None,
        help=f"ChromaDB storage directory (default: {CHROMA_DB_PATH}).",
    )
    parser.add_argument(
        "--collection",
        type=str,
        default=COLLECTION_NAME,
        help=f"ChromaDB collection name (default: {COLLECTION_NAME}).",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=32,
        help="Embedding / upsert batch size (default: 32).",
    )
    args = parser.parse_args()

    build_embeddings(
        json_path=args.json,
        db_path=args.db_path,
        collection_name=args.collection,
        batch_size=args.batch_size,
    )


if __name__ == "__main__":
    main()
