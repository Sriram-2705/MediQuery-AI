"""
Embedding Worker.

Takes normalized patient records, converts them to document strings,
generates embeddings using the existing SentenceTransformer model,
and batch-upserts into the existing ChromaDB collection.

This worker integrates with the EXISTING embedding infrastructure
without modifying it.
"""

import sys
import os
import threading
import time
from typing import Any, Dict, List, Optional

# Add project root to path so we can import existing modules
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from ingestion.config.ingestion_config import (
    CHROMA_COLLECTION_NAME,
    CHROMA_DB_DIR,
    EMBEDDING_BATCH_SIZE,
)
from ingestion.schema.canonical_schema import compute_record_hash
from ingestion.pipeline_logging.pipeline_logger import get_pipeline_logger, log_event

logger = get_pipeline_logger("ingestion.workers.embedding")


def _canonical_to_document(record: Dict[str, Any]) -> str:
    """
    Convert a canonical patient record into a document string
    suitable for embedding.

    This mirrors the format used by the existing
    `patient_to_document` function in vector_embedding/embedding_utils.py
    to ensure compatibility with the existing RAG pipeline.
    """
    lines: List[str] = []

    lines.append(f"Patient ID: {record.get('patient_id', 'N/A')}")
    lines.append(f"Name: {record.get('patient_name', 'N/A')}")
    lines.append(f"Age: {record.get('age', 'N/A')}")
    lines.append(f"Gender: {record.get('gender', 'N/A')}")
    lines.append(f"Hospital: {record.get('hospital_name', 'N/A')}")

    if record.get("date_of_birth"):
        lines.append(f"Date of Birth: {record['date_of_birth']}")

    if record.get("department"):
        lines.append(f"Department: {record['department']}")

    # Conditions / Diagnoses
    diagnoses = record.get("diagnosis", [])
    if diagnoses:
        lines.append(f"Conditions: {', '.join(diagnoses)}")

    # Symptoms
    symptoms = record.get("symptoms", [])
    if symptoms:
        lines.append(f"Symptoms: {', '.join(symptoms)}")

    # Allergies
    allergies = record.get("allergies", [])
    if allergies:
        lines.append(f"Allergies: {', '.join(allergies)}")

    # Medications
    medications = record.get("medications", [])
    if medications:
        lines.append("Medications:")
        for med in medications:
            if isinstance(med, dict):
                name = med.get("name", "Unknown")
                dosage = med.get("dosage", "")
                freq = med.get("frequency", "")
                lines.append(f"  - {name} {dosage} {freq}".strip())
            elif isinstance(med, str):
                lines.append(f"  - {med}")

    # Lab Results
    lab_results = record.get("laboratory_results", [])
    if lab_results:
        lines.append("Lab Reports:")
        for lab in lab_results:
            if isinstance(lab, dict):
                test = lab.get("test_name", "Unknown")
                value = lab.get("value", "N/A")
                date = lab.get("date", "N/A")
                lines.append(f"  - {test}: {value} (Date: {date})")

    # Vital Signs
    vitals = record.get("vital_signs", [])
    if vitals:
        lines.append("Vital Signs:")
        for vs in vitals:
            if isinstance(vs, dict):
                vtype = vs.get("type", "")
                vval = vs.get("value", "")
                lines.append(f"  - {vtype}: {vval}")

    # Physician Notes
    notes = record.get("physician_notes", [])
    if notes:
        lines.append("Physician Notes:")
        for note in notes[:3]:  # Limit to first 3 notes
            lines.append(f"  - {note}")

    # Clinical Summary
    summary = record.get("clinical_summary", "")
    if summary:
        lines.append(f"Clinical Summary: {summary}")

    # Treatment Plan
    plan = record.get("treatment_plan", "")
    if plan:
        lines.append(f"Treatment Plan: {plan}")

    # Encounter History
    encounters = record.get("encounter_history", [])
    if encounters:
        lines.append("Encounter History:")
        for enc in encounters[:3]:
            if isinstance(enc, dict):
                date = enc.get("date", "N/A")
                reason = enc.get("reason", "N/A")
                physician = enc.get("physician", "N/A")
                lines.append(f"  - {reason} on {date} with {physician}")

    # Admission / Discharge
    if record.get("admission_date"):
        lines.append(f"Admission Date: {record['admission_date']}")
    if record.get("discharge_date"):
        lines.append(f"Discharge Date: {record['discharge_date']}")

    return "\n".join(lines)


class EmbeddingWorker:
    """
    Worker that embeds normalized records and inserts them
    into ChromaDB.

    Uses the existing SentenceTransformer model and ChromaDB
    utilities from the vector_embedding module.
    """

    def __init__(
        self,
        worker_id: str,
        batch_size: int = EMBEDDING_BATCH_SIZE,
    ):
        self.worker_id = worker_id
        self.batch_size = batch_size
        self._model = None
        self._collection = None
        self._records_embedded = 0
        self._batches_processed = 0
        self._total_duration_ms = 0.0
        self._lock = threading.Lock()

    def _ensure_initialized(self) -> None:
        """Lazy-initialize the embedding model and ChromaDB connection."""
        if self._model is None:
            from vector_embedding.embedding_utils import (
                get_embedding_model,
                _get_chroma_client,
            )
            self._model = get_embedding_model()
            client = _get_chroma_client(CHROMA_DB_DIR)
            self._collection = client.get_or_create_collection(
                name=CHROMA_COLLECTION_NAME
            )
            log_event(logger, "embedding_worker_init",
                      f"Worker {self.worker_id} initialized — model loaded, ChromaDB connected",
                      worker_id=self.worker_id,
                      stage="embedding_worker")

    def embed_and_store(self, records: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Embed a batch of canonical patient records and store in ChromaDB.

        Args:
            records: List of canonical patient dicts.

        Returns:
            Processing statistics.
        """
        self._ensure_initialized()

        start = time.time()
        documents = []
        ids = []
        metadatas = []

        for record in records:
            patient_id = record.get("patient_id", "UNKNOWN")
            doc = _canonical_to_document(record)
            documents.append(doc)

            # Use hospital_id prefix to avoid ID collision with existing records
            doc_id = f"doc_{record.get('hospital_id', 'UNK')}_{patient_id}"
            ids.append(doc_id)

            # Build metadata compatible with existing retrieval
            metadatas.append({
                "patient_id": patient_id,
                "patient_name": record.get("patient_name", "N/A"),
                "age": record.get("age", 0) or 0,
                "gender": record.get("gender", "N/A"),
                "conditions": ", ".join(record.get("diagnosis", [])),
                "medications": ", ".join(
                    m.get("name", "") if isinstance(m, dict) else str(m)
                    for m in record.get("medications", [])
                ),
                "hospital": record.get("hospital_name", "N/A"),
                "hospital_id": record.get("hospital_id", "N/A"),
            })

        if not documents:
            return {"embedded": 0, "duration_ms": 0}

        # Generate embeddings
        embeddings = self._model.encode(
            documents,
            batch_size=self.batch_size,
            show_progress_bar=False,
            normalize_embeddings=True,
        )
        embeddings_list = [emb.tolist() for emb in embeddings]

        # Batch upsert into ChromaDB
        total = len(documents)
        for i in range(0, total, self.batch_size):
            end = min(i + self.batch_size, total)
            self._collection.upsert(
                ids=ids[i:end],
                documents=documents[i:end],
                metadatas=metadatas[i:end],
                embeddings=embeddings_list[i:end],
            )

        duration_ms = (time.time() - start) * 1000

        with self._lock:
            self._records_embedded += total
            self._batches_processed += 1
            self._total_duration_ms += duration_ms

        log_event(logger, "embedding_batch_complete",
                  f"Worker {self.worker_id}: embedded {total} records into ChromaDB",
                  worker_id=self.worker_id,
                  batch_size=total,
                  duration_ms=duration_ms,
                  stage="embedding_worker")

        return {
            "embedded": total,
            "duration_ms": round(duration_ms, 1),
            "collection_total": self._collection.count() if self._collection else 0,
        }

    @property
    def stats(self) -> Dict[str, Any]:
        with self._lock:
            avg_ms = (self._total_duration_ms / self._batches_processed
                      if self._batches_processed > 0 else 0)
            return {
                "worker_id": self.worker_id,
                "records_embedded": self._records_embedded,
                "batches_processed": self._batches_processed,
                "avg_batch_duration_ms": round(avg_ms, 1),
            }
