"""
Retry Queue with Exponential Backoff.

Records that fail processing are placed here with increasing delays
between retries.  After max retries, records are moved to the
dead-letter queue.
"""

import queue
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

from ingestion.config.ingestion_config import (
    MAX_RETRIES,
    RETRY_BASE_DELAY,
    RETRY_MAX_DELAY,
)
from ingestion.pipeline_logging.pipeline_logger import get_pipeline_logger, log_event

logger = get_pipeline_logger("ingestion.queue.retry")


@dataclass
class RetryItem:
    """A record queued for retry."""
    record: Dict[str, Any]
    retry_count: int = 0
    last_error: str = ""
    next_retry_at: float = 0.0
    original_queue: str = ""  # which queue it came from


class RetryQueue:
    """
    Queue that holds failed records and retries them with
    exponential backoff.
    """

    def __init__(
        self,
        max_retries: int = MAX_RETRIES,
        base_delay: float = RETRY_BASE_DELAY,
        max_delay: float = RETRY_MAX_DELAY,
        on_retry: Optional[Callable[[Dict[str, Any], str], None]] = None,
        on_dead_letter: Optional[Callable[[Dict[str, Any], str, int], None]] = None,
    ):
        """
        Args:
            max_retries: Maximum retry attempts before dead-lettering.
            base_delay: Initial retry delay in seconds.
            max_delay: Maximum retry delay in seconds.
            on_retry: Callback(record, original_queue) for retried items.
            on_dead_letter: Callback(record, last_error, retry_count) for
                items that exceeded max retries.
        """
        self.max_retries = max_retries
        self.base_delay = base_delay
        self.max_delay = max_delay
        self._on_retry = on_retry
        self._on_dead_letter = on_dead_letter

        self._items: List[RetryItem] = []
        self._lock = threading.Lock()
        self._shutdown = threading.Event()
        self._thread: Optional[threading.Thread] = None

        # Stats
        self._total_enqueued = 0
        self._total_retried = 0
        self._total_dead_lettered = 0

    def enqueue(
        self,
        record: Dict[str, Any],
        error: str,
        original_queue: str = "",
        retry_count: int = 0,
    ) -> None:
        """
        Add a failed record to the retry queue.

        Args:
            record: The failed record.
            error: Error message describing the failure.
            original_queue: Name of the queue it came from.
            retry_count: Current retry count (0 for first failure).
        """
        new_count = retry_count + 1

        if new_count > self.max_retries:
            # Exceeded max retries — dead-letter it
            self._total_dead_lettered += 1
            patient_id = record.get("patient_id", "UNKNOWN")
            log_event(logger, "dead_lettered",
                      f"Record {patient_id} exceeded max retries ({self.max_retries})",
                      patient_id=patient_id,
                      retry_count=new_count,
                      error=error,
                      stage="retry_queue")
            if self._on_dead_letter:
                self._on_dead_letter(record, error, new_count)
            return

        # Calculate next retry time with exponential backoff
        delay = min(self.base_delay * (2 ** retry_count), self.max_delay)
        next_retry = time.time() + delay

        item = RetryItem(
            record=record,
            retry_count=new_count,
            last_error=error,
            next_retry_at=next_retry,
            original_queue=original_queue,
        )

        with self._lock:
            self._items.append(item)
            self._total_enqueued += 1

        patient_id = record.get("patient_id", "UNKNOWN")
        log_event(logger, "retry_enqueued",
                  f"Record {patient_id} queued for retry #{new_count} in {delay:.1f}s",
                  patient_id=patient_id,
                  retry_count=new_count,
                  error=error,
                  stage="retry_queue")

    def _process_loop(self) -> None:
        """Background thread that processes due retry items."""
        while not self._shutdown.is_set():
            now = time.time()
            ready_items = []

            with self._lock:
                remaining = []
                for item in self._items:
                    if item.next_retry_at <= now:
                        ready_items.append(item)
                    else:
                        remaining.append(item)
                self._items = remaining

            for item in ready_items:
                self._total_retried += 1
                if self._on_retry:
                    try:
                        self._on_retry(item.record, item.original_queue)
                    except Exception as e:
                        # Re-enqueue on failure
                        self.enqueue(
                            item.record,
                            str(e),
                            item.original_queue,
                            item.retry_count,
                        )

            time.sleep(1.0)

    def start(self) -> None:
        """Start the retry processing thread."""
        self._shutdown.clear()
        self._thread = threading.Thread(
            target=self._process_loop,
            name="RetryQueue",
            daemon=True,
        )
        self._thread.start()
        log_event(logger, "retry_queue_started",
                  "Retry queue started", stage="retry_queue")

    def stop(self, timeout: float = 5.0) -> None:
        """Stop the retry processing thread."""
        self._shutdown.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=timeout)

    @property
    def pending_count(self) -> int:
        with self._lock:
            return len(self._items)

    @property
    def stats(self) -> Dict[str, int]:
        return {
            "total_enqueued": self._total_enqueued,
            "total_retried": self._total_retried,
            "total_dead_lettered": self._total_dead_lettered,
            "currently_pending": self.pending_count,
        }
