"""
Structured Pipeline Logger.

Provides JSON-structured logging for every stage of the ingestion pipeline:
record received, validation, rule normalization, LLM routing, LLM completion,
embedding completion, ChromaDB insertion, errors, and retries.
"""

import json
import logging
import logging.handlers
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

from ingestion.config.ingestion_config import (
    LOG_BACKUP_COUNT,
    LOG_DIR,
    LOG_FILE,
    LOG_LEVEL,
    LOG_MAX_BYTES,
)


# ---------------------------------------------------------------------------
# Custom JSON Formatter
# ---------------------------------------------------------------------------

class JSONFormatter(logging.Formatter):
    """Formats log records as single-line JSON objects."""

    def format(self, record: logging.LogRecord) -> str:
        log_entry: Dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }

        # Include extra structured fields if present
        for key in ("event", "hospital", "patient_id", "record_hash",
                     "stage", "duration_ms", "error", "retry_count",
                     "batch_size", "worker_id", "file_path"):
            val = getattr(record, key, None)
            if val is not None:
                log_entry[key] = val

        if record.exc_info and record.exc_info[1]:
            log_entry["exception"] = self.formatException(record.exc_info)

        return json.dumps(log_entry, default=str)


# ---------------------------------------------------------------------------
# Logger Factory
# ---------------------------------------------------------------------------

_loggers_initialized: set = set()


def get_pipeline_logger(name: str = "ingestion") -> logging.Logger:
    """
    Return a structured logger for the ingestion pipeline.

    The logger writes to both console (stderr) and a rotating file.
    Each log line is a JSON object for machine-parseable observability.

    Args:
        name: Logger name (dot-separated hierarchy supported).

    Returns:
        A configured logging.Logger instance.
    """
    logger = logging.getLogger(name)

    if name in _loggers_initialized:
        return logger

    logger.setLevel(getattr(logging, LOG_LEVEL.upper(), logging.INFO))
    logger.propagate = False  # avoid duplicate output from root logger

    # --- Console handler ---------------------------------------------------
    console_handler = logging.StreamHandler(sys.stderr)
    console_handler.setLevel(logging.INFO)
    console_handler.setFormatter(JSONFormatter())
    logger.addHandler(console_handler)

    # --- File handler (rotating) -------------------------------------------
    try:
        Path(LOG_DIR).mkdir(parents=True, exist_ok=True)
        file_handler = logging.handlers.RotatingFileHandler(
            filename=str(LOG_FILE),
            maxBytes=LOG_MAX_BYTES,
            backupCount=LOG_BACKUP_COUNT,
            encoding="utf-8",
        )
        file_handler.setLevel(logging.DEBUG)
        file_handler.setFormatter(JSONFormatter())
        logger.addHandler(file_handler)
    except OSError as exc:
        logger.warning("Could not create file handler: %s", exc)

    _loggers_initialized.add(name)
    return logger


# ---------------------------------------------------------------------------
# Convenience Logging Helpers
# ---------------------------------------------------------------------------

def log_event(
    logger: logging.Logger,
    event: str,
    message: str,
    *,
    level: int = logging.INFO,
    hospital: Optional[str] = None,
    patient_id: Optional[str] = None,
    record_hash: Optional[str] = None,
    stage: Optional[str] = None,
    duration_ms: Optional[float] = None,
    error: Optional[str] = None,
    retry_count: Optional[int] = None,
    batch_size: Optional[int] = None,
    worker_id: Optional[str] = None,
    file_path: Optional[str] = None,
    **extra: Any,
) -> None:
    """
    Emit a structured log event with optional metadata fields.

    Args:
        logger: The logger instance to use.
        event: Canonical event name (e.g. "record_received", "validation_success").
        message: Human-readable message.
        level: Log level (default INFO).
        hospital: Hospital identifier.
        patient_id: Patient identifier.
        record_hash: Hash of the record for deduplication tracking.
        stage: Pipeline stage name.
        duration_ms: Duration in milliseconds.
        error: Error message if applicable.
        retry_count: Current retry count.
        batch_size: Size of the batch being processed.
        worker_id: Worker identifier.
        file_path: Source file path.
    """
    logger.log(
        level,
        message,
        extra={
            "event": event,
            "hospital": hospital,
            "patient_id": patient_id,
            "record_hash": record_hash,
            "stage": stage,
            "duration_ms": duration_ms,
            "error": error,
            "retry_count": retry_count,
            "batch_size": batch_size,
            "worker_id": worker_id,
            "file_path": file_path,
            **extra,
        },
    )
