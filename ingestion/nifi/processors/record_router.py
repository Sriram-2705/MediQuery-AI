"""
Record Router Processor.

Routes individual records through the normalization pipeline.
Emulates NiFi's RouteOnAttribute and PutRecord processors.
"""

import hashlib
import json
import time
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional, Set

from ingestion.pipeline_logging.pipeline_logger import get_pipeline_logger, log_event

logger = get_pipeline_logger("ingestion.nifi.record_router")


class RecordRouter:
    """
    Routes validated records to the rule engine and tracks
    deduplication via content hashing.
    """

    def __init__(
        self,
        on_record: Optional[Callable[[Dict[str, Any], str, str], None]] = None,
        on_error: Optional[Callable[[Dict[str, Any], str, str], None]] = None,
    ):
        """
        Args:
            on_record: Callback(record, hospital_id, source_file)
                for each valid record.
            on_error: Callback(record, error, source_file)
                for records that fail routing.
        """
        self._on_record = on_record
        self._on_error = on_error
        
        from ingestion.config.ingestion_config import PROCESSED_DIR
        import os
        self._hash_file = os.path.join(PROCESSED_DIR, ".ingested_hashes.json")
        self._seen_hashes: Set[str] = set()
        self._load_hashes()
        
        self._total_routed = 0
        self._duplicates_skipped = 0
        self._errors = 0

    def _load_hashes(self):
        import os, json
        if os.path.exists(self._hash_file):
            try:
                with open(self._hash_file, "r") as f:
                    self._seen_hashes = set(json.load(f))
            except Exception as e:
                logger.error(f"Failed to load hashes: {e}")

    def _save_hashes(self):
        import json
        try:
            with open(self._hash_file, "w") as f:
                json.dump(list(self._seen_hashes), f)
        except Exception as e:
            logger.error(f"Failed to save hashes: {e}")

    def _hash_record(self, record: Dict[str, Any]) -> str:
        """Compute content hash for deduplication."""
        raw = json.dumps(record, sort_keys=True, default=str)
        return hashlib.sha256(raw.encode()).hexdigest()[:16]

    def route_records(
        self,
        records: List[Dict[str, Any]],
        hospital_id: str,
        source_file: str = "",
    ) -> Dict[str, int]:
        """
        Route a batch of records to the processing pipeline.

        Args:
            records: List of raw patient records.
            hospital_id: Detected hospital identifier.
            source_file: Source file path.

        Returns:
            Dict with routing statistics for this batch.
        """
        stats = {"routed": 0, "duplicates": 0, "errors": 0}

        for i, record in enumerate(records):
            try:
                # Deduplication check
                record_hash = self._hash_record(record)
                if record_hash in self._seen_hashes:
                    self._duplicates_skipped += 1
                    stats["duplicates"] += 1
                    log_event(logger, "duplicate_skipped",
                              f"Duplicate record skipped (hash: {record_hash})",
                              hospital=hospital_id,
                              record_hash=record_hash,
                              stage="record_router")
                    continue

                self._seen_hashes.add(record_hash)

                # Add ingestion metadata
                record["_ingestion_metadata"] = {
                    "source_hospital": hospital_id,
                    "source_file": source_file,
                    "record_index": i,
                    "ingested_at": datetime.now(timezone.utc).isoformat(),
                    "content_hash": record_hash,
                }

                # Route to processing
                if self._on_record:
                    self._on_record(record, hospital_id, source_file)

                self._total_routed += 1
                stats["routed"] += 1

            except Exception as e:
                self._errors += 1
                stats["errors"] += 1
                log_event(logger, "routing_error",
                          f"Error routing record {i}: {e}",
                          hospital=hospital_id,
                          error=str(e),
                          stage="record_router")
                if self._on_error:
                    self._on_error(record, str(e), source_file)

        # Save hashes if any new ones were added
        self._save_hashes()

        log_event(logger, "batch_routed",
                  f"Routed batch from {hospital_id}: {stats}",
                  hospital=hospital_id,
                  stage="record_router",
                  batch_size=len(records))

        return stats

    @property
    def stats(self) -> Dict[str, int]:
        return {
            "total_routed": self._total_routed,
            "duplicates_skipped": self._duplicates_skipped,
            "errors": self._errors,
            "unique_hashes_tracked": len(self._seen_hashes),
        }
