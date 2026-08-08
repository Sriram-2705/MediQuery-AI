"""
Multi-Hospital Data Ingestion Pipeline — Main Entry Point.

Orchestrates the complete end-to-end ingestion flow:
1. (Optional) Generate synthetic datasets
2. Start NiFi simulator (folder watcher)
3. Start worker pools
4. Process records: NiFi → Rules → Decision → LLM/Embed → ChromaDB
5. Report pipeline statistics
6. Graceful shutdown

Usage:
    python -m ingestion.run_pipeline [--generate-data] [--workers 3] [--batch-size 16]
"""

import argparse
import os
import sys
import time
import threading
from pathlib import Path
from typing import Any, Dict, List

# Ensure project root is on path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from ingestion.config.ingestion_config import (
    BATCH_SIZE,
    EMBEDDING_BATCH_SIZE,
    EMBEDDING_WORKER_COUNT,
    LLM_WORKER_COUNT,
    ensure_directories,
)
from ingestion.pipeline_logging.pipeline_logger import get_pipeline_logger, log_event
from ingestion.nifi.nifi_simulator import NiFiSimulator
from ingestion.rules.rule_engine import RuleEngine
from ingestion.decision_engine.decision_engine import DecisionEngine
from ingestion.queue.batch_queue import BatchQueue
from ingestion.queue.retry_queue import RetryQueue
from ingestion.queue.dead_letter_queue import DeadLetterQueue
from ingestion.workers.worker_pool import WorkerPool

logger = get_pipeline_logger("ingestion.pipeline")


class IngestionPipeline:
    """
    Orchestrator for the complete Multi-Hospital Data Ingestion Pipeline.

    Architecture:
        Hospital Sources → NiFi ETL → Rule Engine → Decision Engine
        → Batch Queue → LLM Workers / Embedding Workers → ChromaDB
    """

    def __init__(
        self,
        llm_workers: int = LLM_WORKER_COUNT,
        embedding_workers: int = EMBEDDING_WORKER_COUNT,
        batch_size: int = BATCH_SIZE,
        embedding_batch_size: int = EMBEDDING_BATCH_SIZE,
    ):
        ensure_directories()

        # Core engines
        self.rule_engine = RuleEngine()
        self.decision_engine = DecisionEngine()
        self.dead_letter_queue = DeadLetterQueue()

        # Embedding buffer
        self._embedding_buffer: List[Dict[str, Any]] = []
        self._embedding_lock = threading.Lock()
        self._embedding_batch_size = embedding_batch_size

        # Worker pool
        self.worker_pool = WorkerPool(
            llm_worker_count=llm_workers,
            embedding_worker_count=embedding_workers,
            on_llm_success=self._on_llm_success,
            on_llm_failure=self._on_llm_failure,
        )

        # Retry queue
        self.retry_queue = RetryQueue(
            on_retry=self._on_retry,
            on_dead_letter=self._on_dead_letter,
        )

        # NiFi simulator
        self.nifi = NiFiSimulator(
            on_record=self._on_record_from_nifi,
            on_error=self._on_nifi_error,
        )

        # Stats
        self._total_records = 0
        self._direct_to_embedding = 0
        self._sent_to_llm = 0
        self._start_time = None

    # ------------------------------------------------------------------
    # NiFi Callbacks
    # ------------------------------------------------------------------

    def _on_record_from_nifi(
        self,
        raw_record: Dict[str, Any],
        hospital_id: str,
        source_file: str,
    ) -> None:
        """Called by NiFi simulator for each extracted record."""
        self._total_records += 1

        try:
            # Step 1: Rule-based normalization
            canonical = self.rule_engine.normalize_record(
                raw_record, hospital_id, source_file
            )

            # Step 2: Decision engine
            route, details = self.decision_engine.evaluate(canonical)

            if route == "embedding":
                # Directly to embedding
                self._direct_to_embedding += 1
                self._buffer_for_embedding(canonical)
            else:
                # Needs LLM semantic normalization
                self._sent_to_llm += 1
                issues = details.get("needs_llm_reasons", [])
                self.worker_pool.submit_to_llm(canonical, issues)

        except Exception as e:
            log_event(logger, "record_processing_error",
                      f"Error processing record from {hospital_id}: {e}",
                      hospital=hospital_id,
                      error=str(e),
                      stage="pipeline")
            self.retry_queue.enqueue(
                raw_record, str(e), original_queue="nifi"
            )

    def _on_nifi_error(
        self,
        record: Dict[str, Any],
        error: str,
        source_file: str,
    ) -> None:
        """Called by NiFi simulator when a record fails routing."""
        log_event(logger, "nifi_error",
                  f"NiFi error: {error}",
                  error=error, file_path=source_file,
                  stage="pipeline")
        self.retry_queue.enqueue(record, error, original_queue="nifi")

    # ------------------------------------------------------------------
    # LLM Worker Callbacks
    # ------------------------------------------------------------------

    def _on_llm_success(self, enriched_record: Dict[str, Any]) -> None:
        """Called when LLM normalization succeeds."""
        self._buffer_for_embedding(enriched_record)

    def _on_llm_failure(self, record: Dict[str, Any], error: str) -> None:
        """Called when LLM normalization fails."""
        self.retry_queue.enqueue(
            record, error, original_queue="semantic_normalization"
        )

    # ------------------------------------------------------------------
    # Retry Callbacks
    # ------------------------------------------------------------------

    def _on_retry(self, record: Dict[str, Any], original_queue: str) -> None:
        """Called when a retry item is due."""
        if original_queue == "nifi":
            hospital_id = record.get("_ingestion_metadata", {}).get(
                "source_hospital", "unknown"
            )
            self._on_record_from_nifi(record, hospital_id, "retry")
        else:
            # Re-submit to LLM
            self.worker_pool.submit_to_llm(record, ["Retry attempt"])

    def _on_dead_letter(
        self,
        record: Dict[str, Any],
        error: str,
        retry_count: int,
    ) -> None:
        """Called when a record exceeds max retries."""
        self.dead_letter_queue.add(record, error, retry_count)

    # ------------------------------------------------------------------
    # Embedding Buffer
    # ------------------------------------------------------------------

    def _buffer_for_embedding(self, record: Dict[str, Any]) -> None:
        """Buffer records and flush to embedding when batch is full."""
        batch = []
        with self._embedding_lock:
            self._embedding_buffer.append(record)

            if len(self._embedding_buffer) >= self._embedding_batch_size:
                batch = self._embedding_buffer[:]
                self._embedding_buffer = []
        
        # Submit batch to embedding worker OUTSIDE the lock
        if batch:
            try:
                self.worker_pool.submit_batch_to_embedding(batch)
            except Exception as e:
                log_event(logger, "embedding_error",
                          f"Embedding batch error: {e}",
                          error=str(e), batch_size=len(batch),
                          stage="pipeline")

    def _flush_embedding_buffer(self) -> None:
        """Flush any remaining records in the embedding buffer."""
        batch = []
        with self._embedding_lock:
            if self._embedding_buffer:
                batch = self._embedding_buffer[:]
                self._embedding_buffer = []

        if batch:
            try:
                self.worker_pool.submit_batch_to_embedding(batch)
            except Exception as e:
                log_event(logger, "embedding_flush_error",
                          f"Embedding flush error: {e}",
                          error=str(e), batch_size=len(batch),
                          stage="pipeline")

    # ------------------------------------------------------------------
    # Pipeline Lifecycle
    # ------------------------------------------------------------------

    def run(self, generate_data: bool = False) -> Dict[str, Any]:
        """
        Execute the complete ingestion pipeline.

        Args:
            generate_data: If True, generate synthetic datasets first.

        Returns:
            Pipeline execution statistics.
        """
        self._start_time = time.time()

        print("\n" + "=" * 70)
        print("  MULTI-HOSPITAL DATA INGESTION PIPELINE")
        print("=" * 70)

        # Step 0: Generate data if requested
        if generate_data:
            print("\n  [1/5] Generating synthetic datasets...")
            from ingestion.datasets.generate_all import generate_all_datasets
            generate_all_datasets()

        # Step 1: Start workers
        print("\n  [2/5] Starting worker pools...")
        self.worker_pool.start()
        self.retry_queue.start()

        # Step 2: Run NiFi ETL (synchronous scan)
        print("\n  [3/5] Running NiFi ETL simulator...")
        nifi_stats = self.nifi.process_directory_sync()
        print(f"         Files processed: {nifi_stats['files_processed']}")
        print(f"         Records found:   {nifi_stats['total_records_routed']}")

        # Step 3: Wait for LLM workers to finish
        print("\n  [4/5] Waiting for LLM workers to complete...")
        self._wait_for_llm_workers(timeout=7200)

        # Step 4: Flush embedding buffer
        print("\n  [5/5] Flushing embedding buffer...")
        self._flush_embedding_buffer()

        # Give embedding a moment to complete
        time.sleep(2)

        # Stop everything
        self.worker_pool.stop()
        self.retry_queue.stop()

        # Compute final stats
        elapsed = time.time() - self._start_time
        stats = self._compute_stats(elapsed, nifi_stats)
        self._print_summary(stats)

        return stats

    def _wait_for_llm_workers(self, timeout: float = 7200.0) -> None:
        """Wait for all LLM workers to finish their queues."""
        deadline = time.time() + timeout
        while time.time() < deadline:
            all_idle = all(w.is_idle for w in self.worker_pool._llm_workers)
            if all_idle:
                break
            time.sleep(1.0)

    def _compute_stats(
        self,
        elapsed: float,
        nifi_stats: Dict[str, Any],
    ) -> Dict[str, Any]:
        return {
            "pipeline": {
                "total_records_processed": self._total_records,
                "direct_to_embedding": self._direct_to_embedding,
                "sent_to_llm": self._sent_to_llm,
                "elapsed_seconds": round(elapsed, 2),
                "records_per_second": round(self._total_records / elapsed, 1) if elapsed > 0 else 0,
            },
            "nifi": nifi_stats,
            "rule_engine": {
                "normalizations": self.rule_engine.normalization_count,
            },
            "decision_engine": self.decision_engine.stats,
            "workers": self.worker_pool.stats,
            "retry_queue": self.retry_queue.stats,
            "dead_letter_queue": self.dead_letter_queue.stats,
        }

    def _print_summary(self, stats: Dict[str, Any]) -> None:
        """Print pipeline execution summary."""
        p = stats["pipeline"]
        d = stats["decision_engine"]
        r = stats["retry_queue"]
        dlq = stats["dead_letter_queue"]

        print("\n" + "=" * 70)
        print("  INGESTION PIPELINE — EXECUTION SUMMARY")
        print("=" * 70)
        print(f"  Total Records Processed    : {p['total_records_processed']}")
        print(f"  Direct to Embedding (rules): {p['direct_to_embedding']}")
        print(f"  Sent to LLM (semantic)     : {p['sent_to_llm']}")
        print(f"  Routed to Embedding        : {d.get('routed_to_embedding', 0)}")
        print(f"  Routed to LLM              : {d.get('routed_to_llm', 0)}")
        print(f"  Retries                    : {r.get('total_retried', 0)}")
        print(f"  Dead-Lettered              : {dlq.get('total_dead_lettered', 0)}")
        print(f"  Elapsed Time               : {p['elapsed_seconds']:.2f}s")
        print(f"  Throughput                 : {p['records_per_second']:.1f} records/sec")
        print("=" * 70)
        print()


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main() -> None:
    """CLI entry point for the ingestion pipeline."""
    parser = argparse.ArgumentParser(
        description="Multi-Hospital Data Ingestion Pipeline",
    )
    parser.add_argument(
        "--generate-data",
        action="store_true",
        help="Generate synthetic datasets before running the pipeline.",
    )
    parser.add_argument(
        "--llm-workers",
        type=int,
        default=LLM_WORKER_COUNT,
        help=f"Number of LLM normalization workers (default: {LLM_WORKER_COUNT}).",
    )
    parser.add_argument(
        "--embedding-workers",
        type=int,
        default=EMBEDDING_WORKER_COUNT,
        help=f"Number of embedding workers (default: {EMBEDDING_WORKER_COUNT}).",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=BATCH_SIZE,
        help=f"Batch size for processing (default: {BATCH_SIZE}).",
    )
    parser.add_argument(
        "--embedding-batch-size",
        type=int,
        default=EMBEDDING_BATCH_SIZE,
        help=f"Embedding batch size (default: {EMBEDDING_BATCH_SIZE}).",
    )
    args = parser.parse_args()

    pipeline = IngestionPipeline(
        llm_workers=args.llm_workers,
        embedding_workers=args.embedding_workers,
        batch_size=args.batch_size,
        embedding_batch_size=args.embedding_batch_size,
    )

    try:
        stats = pipeline.run(generate_data=args.generate_data)
    except KeyboardInterrupt:
        print("\n\nPipeline interrupted — shutting down...")
        pipeline.worker_pool.stop()
        pipeline.retry_queue.stop()
    except Exception as e:
        logger.error(f"Pipeline failed: {e}", exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
