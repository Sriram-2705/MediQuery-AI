"""
Dead Letter Queue.

Persists records that have exhausted all retry attempts to disk
as JSON files for manual inspection and future replay.
"""

import json
import os
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

from ingestion.config.ingestion_config import DLQ_DIR
from ingestion.pipeline_logging.pipeline_logger import get_pipeline_logger, log_event

logger = get_pipeline_logger("ingestion.queue.dead_letter")


class DeadLetterQueue:
    """
    Dead-letter queue that persists permanently failed records
    to disk for manual review.
    """

    def __init__(self, output_dir: str = str(DLQ_DIR)):
        """
        Args:
            output_dir: Directory to store dead-letter records.
        """
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self._count = 0
        self._lock = threading.Lock()

    def add(
        self,
        record: Dict[str, Any],
        error: str,
        retry_count: int = 0,
    ) -> str:
        """
        Persist a failed record to disk.

        Args:
            record: The failed record.
            error: The final error message.
            retry_count: Number of retries attempted.

        Returns:
            Path to the saved dead-letter file.
        """
        with self._lock:
            self._count += 1
            seq = self._count

        patient_id = record.get("patient_id", "UNKNOWN")
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")

        envelope = {
            "dead_letter_id": f"DLQ-{seq:06d}",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "patient_id": patient_id,
            "hospital_id": record.get("hospital_id", "UNKNOWN"),
            "error": error,
            "retry_count": retry_count,
            "record": record,
        }

        filename = f"dlq_{timestamp}_{patient_id}_{seq:04d}.json"
        file_path = self.output_dir / filename

        with open(file_path, "w", encoding="utf-8") as f:
            json.dump(envelope, f, indent=2, default=str, ensure_ascii=False)

        log_event(logger, "dead_letter_persisted",
                  f"Record {patient_id} persisted to dead letter queue: {file_path}",
                  patient_id=patient_id,
                  error=error,
                  retry_count=retry_count,
                  file_path=str(file_path),
                  stage="dead_letter_queue")

        return str(file_path)

    def list_entries(self) -> List[str]:
        """List all dead-letter files."""
        return sorted(str(p) for p in self.output_dir.glob("dlq_*.json"))

    def replay_entry(self, file_path: str) -> Dict[str, Any]:
        """Load a dead-letter record for replay."""
        with open(file_path, "r", encoding="utf-8") as f:
            envelope = json.load(f)
        return envelope.get("record", {})

    @property
    def count(self) -> int:
        with self._lock:
            return self._count

    @property
    def stats(self) -> Dict[str, Any]:
        return {
            "total_dead_lettered": self._count,
            "files_on_disk": len(self.list_entries()),
            "output_dir": str(self.output_dir),
        }
