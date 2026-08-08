"""
NiFi Simulator.

A Python-based ETL simulator that replicates the Apache NiFi flow
for development and testing.  Orchestrates folder watching, JSON
validation, hospital detection, and record routing.

In production, these operations would be handled by a running
Apache NiFi cluster using the provided flow template.
"""

import time
from typing import Any, Callable, Dict, List, Optional

from ingestion.nifi.processors.folder_watcher import FolderWatcher
from ingestion.nifi.processors.json_validator import JSONValidator
from ingestion.nifi.processors.hospital_detector import HospitalDetector
from ingestion.nifi.processors.record_router import RecordRouter
from ingestion.pipeline_logging.pipeline_logger import get_pipeline_logger, log_event

logger = get_pipeline_logger("ingestion.nifi.simulator")


class NiFiSimulator:
    """
    Simulates the complete NiFi ETL flow.

    Pipeline: Watch Folders → Validate JSON → Detect Hospital
              → Extract Records → Route Records → Downstream
    """

    def __init__(
        self,
        on_record: Optional[Callable[[Dict[str, Any], str, str], None]] = None,
        on_error: Optional[Callable[[Dict[str, Any], str, str], None]] = None,
    ):
        """
        Args:
            on_record: Callback for each valid, routed record.
            on_error: Callback for errored records.
        """
        self.validator = JSONValidator()
        self.detector = HospitalDetector()
        self.router = RecordRouter(on_record=on_record, on_error=on_error)
        self.watcher = FolderWatcher(on_file_found=self._process_file)
        self._files_processed = 0
        self._total_records = 0

    def _process_file(self, file_path: str, hospital_hint: str) -> None:
        """Process a single discovered file through the NiFi pipeline."""
        start = time.time()

        # Step 1: Validate JSON
        is_valid, data, error = self.validator.validate_file(file_path)
        if not is_valid:
            log_event(logger, "file_rejected",
                      f"File rejected: {file_path} — {error}",
                      file_path=file_path, error=error,
                      stage="nifi_simulator")
            return

        # Step 2: Detect hospital from wrapper
        hospital_id = self.detector.detect_from_wrapper(data)
        if not hospital_id:
            hospital_id = hospital_hint  # Fall back to folder-based hint

        if not hospital_id:
            log_event(logger, "hospital_unknown",
                      f"Cannot determine hospital for: {file_path}",
                      file_path=file_path,
                      stage="nifi_simulator")
            return

        # Step 3: Extract individual records
        records = self.validator.extract_records(data)
        if not records:
            log_event(logger, "no_records",
                      f"No records found in: {file_path}",
                      file_path=file_path, hospital=hospital_id,
                      stage="nifi_simulator")
            return

        # Step 4: Route records
        stats = self.router.route_records(records, hospital_id, file_path)

        self._files_processed += 1
        self._total_records += stats.get("routed", 0)

        duration_ms = (time.time() - start) * 1000
        log_event(logger, "file_processed",
                  f"Processed {file_path}: {stats}",
                  file_path=file_path,
                  hospital=hospital_id,
                  duration_ms=duration_ms,
                  batch_size=len(records),
                  stage="nifi_simulator")

    def process_directory_sync(self) -> Dict[str, Any]:
        """
        Synchronously scan and process all files in watch directories.

        Returns:
            Processing statistics.
        """
        log_event(logger, "sync_scan_start",
                  "Starting synchronous directory scan",
                  stage="nifi_simulator")

        start = time.time()
        new_files = self.watcher.scan_once()

        for file_path, hospital_id in new_files:
            self._process_file(file_path, hospital_id)

        duration = time.time() - start

        stats = {
            "files_found": len(new_files),
            "files_processed": self._files_processed,
            "total_records_routed": self._total_records,
            "duration_seconds": round(duration, 2),
            "validator_stats": self.validator.stats,
            "detector_stats": self.detector.stats,
            "router_stats": self.router.stats,
        }

        log_event(logger, "sync_scan_complete",
                  f"Scan complete: {stats}",
                  duration_ms=duration * 1000,
                  stage="nifi_simulator")

        return stats

    def start_watching(self) -> None:
        """Start async folder watching (background thread)."""
        self.watcher.start()

    def stop_watching(self) -> None:
        """Stop folder watching."""
        self.watcher.stop()

    @property
    def stats(self) -> Dict[str, Any]:
        return {
            "files_processed": self._files_processed,
            "total_records": self._total_records,
            "watcher": self.watcher.stats,
            "validator": self.validator.stats,
            "detector": self.detector.stats,
            "router": self.router.stats,
        }
