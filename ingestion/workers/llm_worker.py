"""
LLM Normalization Worker.

Pulls records from the semantic normalization queue, calls the
LLM normalizer, and pushes enriched records to the embedding queue.
Handles failures by routing to the retry queue.
"""

import threading
import time
from typing import Any, Callable, Dict, List, Optional

from ingestion.semantic_normalizer.llm_normalizer import LLMNormalizer
from ingestion.pipeline_logging.pipeline_logger import get_pipeline_logger, log_event

logger = get_pipeline_logger("ingestion.workers.llm")


class LLMWorker:
    """
    Worker thread that processes batches of records through
    the LLM semantic normalizer.
    """

    def __init__(
        self,
        worker_id: str,
        normalizer: LLMNormalizer,
        on_success: Optional[Callable[[Dict[str, Any]], None]] = None,
        on_failure: Optional[Callable[[Dict[str, Any], str], None]] = None,
    ):
        """
        Args:
            worker_id: Unique identifier for this worker.
            normalizer: Shared LLMNormalizer instance.
            on_success: Callback for successfully normalized records.
            on_failure: Callback for failed records.
        """
        self.worker_id = worker_id
        self.normalizer = normalizer
        self._on_success = on_success
        self._on_failure = on_failure
        self._records_processed = 0
        self._records_failed = 0
        self._total_duration_ms = 0.0
        self._shutdown = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._input_queue: List[Dict[str, Any]] = []
        self._input_lock = threading.Lock()
        self._input_event = threading.Event()
        self._is_processing = False

    def submit(self, record: Dict[str, Any], issues: List[str]) -> None:
        """Submit a record for LLM normalization."""
        with self._input_lock:
            self._input_queue.append({"record": record, "issues": issues})
        self._input_event.set()

    def submit_batch(self, batch: List[Dict[str, Any]]) -> None:
        """Submit a batch of records (each with embedded issues)."""
        with self._input_lock:
            for item in batch:
                self._input_queue.append(item)
        self._input_event.set()

    def _process_record(self, record: Dict[str, Any], issues: List[str]) -> None:
        """Process a single record through the LLM normalizer."""
        patient_id = record.get("patient_id", "UNKNOWN")
        start = time.time()

        try:
            enriched = self.normalizer.normalize(record, issues)
            duration_ms = (time.time() - start) * 1000
            self._total_duration_ms += duration_ms

            if enriched:
                self._records_processed += 1
                log_event(logger, "llm_worker_success",
                          f"Worker {self.worker_id}: normalized {patient_id}",
                          worker_id=self.worker_id,
                          patient_id=patient_id,
                          duration_ms=duration_ms,
                          stage="llm_worker")
                if self._on_success:
                    self._on_success(enriched)
            else:
                self._records_failed += 1
                error = "LLM returned None"
                log_event(logger, "llm_worker_failure",
                          f"Worker {self.worker_id}: failed {patient_id}",
                          worker_id=self.worker_id,
                          patient_id=patient_id,
                          error=error,
                          stage="llm_worker")
                if self._on_failure:
                    self._on_failure(record, error)

        except Exception as e:
            self._records_failed += 1
            duration_ms = (time.time() - start) * 1000
            self._total_duration_ms += duration_ms
            log_event(logger, "llm_worker_error",
                      f"Worker {self.worker_id}: error on {patient_id}: {e}",
                      worker_id=self.worker_id,
                      patient_id=patient_id,
                      error=str(e),
                      duration_ms=duration_ms,
                      stage="llm_worker")
            if self._on_failure:
                self._on_failure(record, str(e))

    def _work_loop(self) -> None:
        """Main worker loop."""
        while not self._shutdown.is_set():
            self._input_event.wait(timeout=1.0)
            self._input_event.clear()

            while True:
                with self._input_lock:
                    if not self._input_queue:
                        break
                    item = self._input_queue.pop(0)

                self._is_processing = True
                try:
                    record = item.get("record", {})
                    issues = item.get("issues", [])
                    self._process_record(record, issues)
                finally:
                    self._is_processing = False

    def start(self) -> None:
        """Start the worker thread."""
        self._shutdown.clear()
        self._thread = threading.Thread(
            target=self._work_loop,
            name=f"LLMWorker-{self.worker_id}",
            daemon=True,
        )
        self._thread.start()
        log_event(logger, "llm_worker_started",
                  f"LLM Worker {self.worker_id} started",
                  worker_id=self.worker_id, stage="llm_worker")

    def stop(self, timeout: float = 10.0) -> None:
        """Stop the worker thread."""
        self._shutdown.set()
        self._input_event.set()  # Wake up the loop
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=timeout)

    @property
    def is_idle(self) -> bool:
        with self._input_lock:
            return len(self._input_queue) == 0 and not self._is_processing

    @property
    def stats(self) -> Dict[str, Any]:
        avg_ms = (self._total_duration_ms / self._records_processed
                  if self._records_processed > 0 else 0)
        return {
            "worker_id": self.worker_id,
            "records_processed": self._records_processed,
            "records_failed": self._records_failed,
            "avg_duration_ms": round(avg_ms, 1),
            "pending": len(self._input_queue),
        }
