"""
Ingestion Pipeline Configuration.

Central configuration for the Multi-Hospital Data Ingestion Pipeline.
All settings are configurable via environment variables with sensible defaults.

This configuration is COMPLETELY INDEPENDENT from the existing project's
config.py — it does not import or modify any existing settings.
"""

import os
from pathlib import Path

# ---------------------------------------------------------------------------
# Directory Paths
# ---------------------------------------------------------------------------
INGESTION_BASE_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = INGESTION_BASE_DIR.parent

# Hospital data input directories
HOSPITAL_DATA_DIR = INGESTION_BASE_DIR / "datasets" / "output"
HOSPITAL_FOLDERS = {
    "hospital_a": HOSPITAL_DATA_DIR / "hospital_a",
    "hospital_b": HOSPITAL_DATA_DIR / "hospital_b",
    "hospital_c": HOSPITAL_DATA_DIR / "hospital_c",
    "hospital_d": HOSPITAL_DATA_DIR / "hospital_d",
}

# Processing directories
PROCESSED_DIR = INGESTION_BASE_DIR / "datasets" / "processed"
ERROR_DIR = INGESTION_BASE_DIR / "datasets" / "errors"
DLQ_DIR = INGESTION_BASE_DIR / "datasets" / "dead_letter"
LOG_DIR = INGESTION_BASE_DIR / "logs"

# ---------------------------------------------------------------------------
# LM Studio Configuration (for Semantic Normalization ONLY)
# ---------------------------------------------------------------------------
LM_STUDIO_BASE_URL = os.getenv(
    "INGESTION_LM_STUDIO_URL", "http://127.0.0.1:1234/v1"
)
LM_STUDIO_MODEL = os.getenv(
    "INGESTION_LM_STUDIO_MODEL", "qwen2.5-3b-instruct"
)
LM_STUDIO_TIMEOUT = int(os.getenv("INGESTION_LM_STUDIO_TIMEOUT", "600"))
LM_STUDIO_MAX_TOKENS = int(os.getenv("INGESTION_LM_STUDIO_MAX_TOKENS", "2048"))
LM_STUDIO_TEMPERATURE = float(os.getenv("INGESTION_LM_STUDIO_TEMPERATURE", "0.1"))

# ---------------------------------------------------------------------------
# Worker Configuration
# ---------------------------------------------------------------------------
LLM_WORKER_COUNT = int(os.getenv("INGESTION_LLM_WORKERS", "3"))
EMBEDDING_WORKER_COUNT = int(os.getenv("INGESTION_EMBEDDING_WORKERS", "2"))

# ---------------------------------------------------------------------------
# Batch Configuration
# ---------------------------------------------------------------------------
BATCH_SIZE = int(os.getenv("INGESTION_BATCH_SIZE", "16"))
EMBEDDING_BATCH_SIZE = int(os.getenv("INGESTION_EMBEDDING_BATCH_SIZE", "32"))
QUEUE_MAX_SIZE = int(os.getenv("INGESTION_QUEUE_MAX_SIZE", "1000"))
BATCH_FLUSH_TIMEOUT = float(os.getenv("INGESTION_BATCH_FLUSH_TIMEOUT", "5.0"))

# ---------------------------------------------------------------------------
# Retry Configuration
# ---------------------------------------------------------------------------
MAX_RETRIES = int(os.getenv("INGESTION_MAX_RETRIES", "3"))
RETRY_BASE_DELAY = float(os.getenv("INGESTION_RETRY_BASE_DELAY", "1.0"))
RETRY_MAX_DELAY = float(os.getenv("INGESTION_RETRY_MAX_DELAY", "30.0"))

# ---------------------------------------------------------------------------
# ChromaDB Configuration (reuses existing collection)
# ---------------------------------------------------------------------------
CHROMA_DB_DIR = str(PROJECT_ROOT / "vector_embedding" / "chroma_db")
CHROMA_COLLECTION_NAME = os.getenv("INGESTION_COLLECTION", "patient_records")

# ---------------------------------------------------------------------------
# Decision Engine Thresholds
# ---------------------------------------------------------------------------
# Minimum percentage of canonical fields that must be populated
MIN_FIELD_COMPLETION = float(os.getenv("INGESTION_MIN_FIELD_COMPLETION", "0.6"))
# Minimum ratio of recognized/normalized terms
MIN_KNOWN_TERM_RATIO = float(os.getenv("INGESTION_MIN_KNOWN_TERM_RATIO", "0.8"))

# ---------------------------------------------------------------------------
# NiFi Simulator Configuration
# ---------------------------------------------------------------------------
FOLDER_WATCH_INTERVAL = float(os.getenv("INGESTION_WATCH_INTERVAL", "2.0"))

# ---------------------------------------------------------------------------
# LLM Normalization Cache
# ---------------------------------------------------------------------------
LLM_CACHE_MAX_SIZE = int(os.getenv("INGESTION_LLM_CACHE_SIZE", "500"))

# ---------------------------------------------------------------------------
# Logging Configuration
# ---------------------------------------------------------------------------
LOG_LEVEL = os.getenv("INGESTION_LOG_LEVEL", "INFO")
LOG_FORMAT = "json"  # "json" or "text"
LOG_FILE = LOG_DIR / "ingestion_pipeline.log"
LOG_MAX_BYTES = int(os.getenv("INGESTION_LOG_MAX_BYTES", str(10 * 1024 * 1024)))  # 10MB
LOG_BACKUP_COUNT = int(os.getenv("INGESTION_LOG_BACKUP_COUNT", "5"))

# ---------------------------------------------------------------------------
# Hospital Registry — add new hospitals here
# ---------------------------------------------------------------------------
HOSPITAL_REGISTRY = {
    "hospital_a": {
        "id": "HOSP_A",
        "name": "City General Hospital",
        "schema_type": "flat_json",
    },
    "hospital_b": {
        "id": "HOSP_B",
        "name": "Metropolitan Medical Center",
        "schema_type": "nested_json",
    },
    "hospital_c": {
        "id": "HOSP_C",
        "name": "Regional Health Network",
        "schema_type": "mixed_arrays",
    },
    "hospital_d": {
        "id": "HOSP_D",
        "name": "University Teaching Hospital",
        "schema_type": "highly_nested",
    },
}


def ensure_directories() -> None:
    """Create all required directories if they don't exist."""
    dirs = [
        PROCESSED_DIR,
        ERROR_DIR,
        DLQ_DIR,
        LOG_DIR,
    ]
    for folder in HOSPITAL_FOLDERS.values():
        dirs.append(folder)
    for d in dirs:
        d.mkdir(parents=True, exist_ok=True)
