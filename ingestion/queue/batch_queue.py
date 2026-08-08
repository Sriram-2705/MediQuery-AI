"""
Thread-Safe Batch Queue.

Collects records and flushes them as batches when either the batch
size threshold or the timeout is reached.  Supports backpressure
via a configurable max queue size.
"""

import queue
import threading
import time
from typing import Any, Callable, Dict, List, Optional

from ingestion.config.ingestion_config import (
    BATCH_FLUSH_TIMEOUT,
    BATCH_SIZE,
    QUEUE_MAX_SIZE,
)
from ingestion.pipeline_logging.pipeline_logger import get_pipeline_logger, log_event

logger = get_pipeline_logger("ingestion.queue.batch")


class BatchQueue:
    """
    Thread-safe queue that groups items into batches.

    Items are collected until either ``batch_size`` items accumulate
    or ``flush_timeout`` seconds elapse, then the batch is delivered
    to the registered callback.
    """

    def __init__(
        self,
        name: str = "batch_queue",
        batch_size: int = BATCH_SIZE,
        flush_timeout: float = BATCH_FLUSH_TIMEOUT,
        max_size: int = QUEUE_MAX_SIZE,
        on_batch: Optional[Callable[[List[Dict[str, Any]]], None]] = None,
    ):
        """
        Args:
            name: Queue name for logging.
            batch_size: Number of items per batch.
            flush_timeout: Max seconds to wait before flushing a partial batch.
            max_size: Max items in the internal queue (backpressure).
            on_batch: Callback invoked with each batch.
        """
        self.name = name
        self.batch_size = batch_size
        self.flush_timeout = flush_timeout
        self._queue: queue.Queue = queue.Queue(maxsize=max_size)
        self._on_batch = on_batch
        self._shutdown = threading.Event()
        self._flush_thread: Optional[threading.Thread] = None

        # Stats
        self._items_received = 0
        self._batches_flushed = 0
        self._items_flushed = 0
        self._lock = threading.Lock()

    def put(self, item: Dict[str, Any], timeout: float = 5.0) -> bool:
        """
        Add an item to the queue.

        Args:
            item: Record to queue.
            timeout: Max seconds to wait if queue is full.

        Returns:
            True if the item was queued, False if the queue is full.
        """
        try:
            self._queue.put(item, timeout=timeout)
            with self._lock:
                self._items_received += 1
            return True
        except queue.Full:
            log_event(logger, "queue_full",
                      f"Queue '{self.name}' is full — backpressure applied",
                      stage="queue")
            return False

    def _flush_batch(self, batch: List[Dict[str, Any]]) -> None:
        """Deliver a batch to the callback."""
        if not batch:
            return
        if self._on_batch:
            try:
                self._on_batch(batch)
            except Exception as e:
                log_event(logger, "batch_callback_error",
                          f"Batch callback error in '{self.name}': {e}",
                          stage="queue", error=str(e),
                          batch_size=len(batch))

        with self._lock:
            self._batches_flushed += 1
            self._items_flushed += len(batch)

        log_event(logger, "batch_flushed",
                  f"Queue '{self.name}' flushed batch of {len(batch)} items",
                  stage="queue", batch_size=len(batch))

    def _flush_loop(self) -> None:
        """Background thread that periodically flushes partial batches."""
        batch: List[Dict[str, Any]] = []
        last_flush = time.time()

        while not self._shutdown.is_set():
            try:
                item = self._queue.get(timeout=0.5)
                batch.append(item)

                if len(batch) >= self.batch_size:
                    self._flush_batch(batch)
                    batch = []
                    last_flush = time.time()

            except queue.Empty:
                # Check timeout flush
                if batch and (time.time() - last_flush) >= self.flush_timeout:
                    self._flush_batch(batch)
                    batch = []
                    last_flush = time.time()

        # Flush remaining items on shutdown
        while not self._queue.empty():
            try:
                batch.append(self._queue.get_nowait())
            except queue.Empty:
                break
        if batch:
            self._flush_batch(batch)

    def start(self) -> None:
        """Start the background flush thread."""
        self._shutdown.clear()
        self._flush_thread = threading.Thread(
            target=self._flush_loop,
            name=f"BatchQueue-{self.name}",
            daemon=True,
        )
        self._flush_thread.start()
        log_event(logger, "queue_started",
                  f"Queue '{self.name}' started (batch_size={self.batch_size})",
                  stage="queue")

    def stop(self, timeout: float = 10.0) -> None:
        """Stop the flush thread and flush remaining items."""
        self._shutdown.set()
        if self._flush_thread and self._flush_thread.is_alive():
            self._flush_thread.join(timeout=timeout)
        log_event(logger, "queue_stopped",
                  f"Queue '{self.name}' stopped",
                  stage="queue")

    @property
    def size(self) -> int:
        return self._queue.qsize()

    @property
    def stats(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "name": self.name,
                "items_received": self._items_received,
                "batches_flushed": self._batches_flushed,
                "items_flushed": self._items_flushed,
                "current_size": self._queue.qsize(),
            }
