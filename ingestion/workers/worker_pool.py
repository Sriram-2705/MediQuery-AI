"""
Worker Pool Manager.

Manages configurable pools of LLM workers and embedding workers.
Provides round-robin work distribution and coordinated
startup/shutdown.
"""

import threading
from typing import Any, Dict, List, Optional

from ingestion.config.ingestion_config import (
    EMBEDDING_WORKER_COUNT,
    LLM_WORKER_COUNT,
)
from ingestion.semantic_normalizer.llm_normalizer import LLMNormalizer
from ingestion.workers.llm_worker import LLMWorker
from ingestion.workers.embedding_worker import EmbeddingWorker
from ingestion.pipeline_logging.pipeline_logger import get_pipeline_logger, log_event

logger = get_pipeline_logger("ingestion.workers.pool")


class WorkerPool:
    """
    Manages pools of LLM and embedding workers.

    Distributes work via round-robin across workers and
    provides coordinated lifecycle management.
    """

    def __init__(
        self,
        llm_worker_count: int = LLM_WORKER_COUNT,
        embedding_worker_count: int = EMBEDDING_WORKER_COUNT,
        on_llm_success: Optional[callable] = None,
        on_llm_failure: Optional[callable] = None,
    ):
        """
        Args:
            llm_worker_count: Number of LLM worker threads.
            embedding_worker_count: Number of embedding worker threads.
            on_llm_success: Callback when LLM normalization succeeds.
            on_llm_failure: Callback when LLM normalization fails.
        """
        self.llm_worker_count = llm_worker_count
        self.embedding_worker_count = embedding_worker_count

        # Shared normalizer (thread-safe via requests)
        self._normalizer = LLMNormalizer()

        # LLM workers
        self._llm_workers: List[LLMWorker] = []
        for i in range(llm_worker_count):
            worker = LLMWorker(
                worker_id=f"llm-{i + 1}",
                normalizer=self._normalizer,
                on_success=on_llm_success,
                on_failure=on_llm_failure,
            )
            self._llm_workers.append(worker)

        # Embedding workers
        self._embedding_workers: List[EmbeddingWorker] = []
        for i in range(embedding_worker_count):
            worker = EmbeddingWorker(worker_id=f"embed-{i + 1}")
            self._embedding_workers.append(worker)

        # Round-robin counters
        self._llm_rr_index = 0
        self._embed_rr_index = 0
        self._rr_lock = threading.Lock()

    def start(self) -> None:
        """Start all workers."""
        log_event(logger, "pool_starting",
                  f"Starting worker pool: {self.llm_worker_count} LLM + "
                  f"{self.embedding_worker_count} embedding workers",
                  stage="worker_pool")

        for worker in self._llm_workers:
            worker.start()

        # Embedding workers are stateless — they process synchronously
        # No thread needed; embed_and_store is called directly

        log_event(logger, "pool_started",
                  "All workers started",
                  stage="worker_pool")

    def stop(self, timeout: float = 15.0) -> None:
        """Stop all workers gracefully."""
        log_event(logger, "pool_stopping",
                  "Stopping worker pool...",
                  stage="worker_pool")

        for worker in self._llm_workers:
            worker.stop(timeout=timeout / max(len(self._llm_workers), 1))

        log_event(logger, "pool_stopped",
                  "All workers stopped",
                  stage="worker_pool")

    def submit_to_llm(self, record: Dict[str, Any], issues: List[str]) -> None:
        """Submit a record to an LLM worker (round-robin)."""
        with self._rr_lock:
            worker = self._llm_workers[self._llm_rr_index % self.llm_worker_count]
            self._llm_rr_index += 1

        worker.submit(record, issues)

    def submit_batch_to_embedding(
        self, records: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """Submit a batch of records to an embedding worker (round-robin)."""
        with self._rr_lock:
            worker = self._embedding_workers[
                self._embed_rr_index % self.embedding_worker_count
            ]
            self._embed_rr_index += 1

        return worker.embed_and_store(records)

    @property
    def llm_normalizer(self) -> LLMNormalizer:
        """Access the shared LLM normalizer instance."""
        return self._normalizer

    @property
    def stats(self) -> Dict[str, Any]:
        return {
            "llm_workers": [w.stats for w in self._llm_workers],
            "embedding_workers": [w.stats for w in self._embedding_workers],
            "normalizer": self._normalizer.stats,
        }
