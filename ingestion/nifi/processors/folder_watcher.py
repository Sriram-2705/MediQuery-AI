"""
Folder Watcher Processor.

Monitors hospital data directories for new JSON files.
Emulates NiFi's GetFile processor behavior.
"""

import os
import time
import threading
from pathlib import Path
from typing import Callable, Dict, List, Optional, Set

from ingestion.config.ingestion_config import (
    FOLDER_WATCH_INTERVAL,
    HOSPITAL_FOLDERS,
    PROCESSED_DIR,
)
from ingestion.pipeline_logging.pipeline_logger import get_pipeline_logger, log_event

logger = get_pipeline_logger("ingestion.nifi.folder_watcher")


class FolderWatcher:
    """
    Watches hospital directories for new JSON files.

    Tracks which files have been processed to avoid re-processing.
    """

    def __init__(
        self,
        watch_dirs: Optional[Dict[str, Path]] = None,
        poll_interval: float = FOLDER_WATCH_INTERVAL,
        on_file_found: Optional[Callable[[str, str], None]] = None,
    ):
        """
        Args:
            watch_dirs: Dict mapping hospital_id to directory path.
            poll_interval: Seconds between directory scans.
            on_file_found: Callback(file_path, hospital_id) when a new file is found.
        """
        self.watch_dirs = watch_dirs or HOSPITAL_FOLDERS
        self.poll_interval = poll_interval
        self._on_file_found = on_file_found
        self._processed_files: Set[str] = set()
        self._shutdown = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._files_discovered = 0

    def scan_once(self) -> List[tuple]:
        """
        Scan all hospital directories once.

        Returns:
            List of (file_path, hospital_id) for new files.
        """
        new_files = []
        for hospital_id, dir_path in self.watch_dirs.items():
            dir_path = Path(dir_path)
            if not dir_path.exists():
                continue

            for json_file in dir_path.glob("*.json"):
                file_key = str(json_file.resolve())
                if file_key not in self._processed_files:
                    self._processed_files.add(file_key)
                    new_files.append((str(json_file), hospital_id))
                    self._files_discovered += 1

                    log_event(logger, "file_discovered",
                              f"New file discovered: {json_file.name}",
                              hospital=hospital_id,
                              file_path=str(json_file),
                              stage="folder_watcher")

        return new_files

    def _watch_loop(self) -> None:
        """Background thread that polls directories."""
        while not self._shutdown.is_set():
            new_files = self.scan_once()
            for file_path, hospital_id in new_files:
                if self._on_file_found:
                    try:
                        self._on_file_found(file_path, hospital_id)
                    except Exception as e:
                        log_event(logger, "file_processing_error",
                                  f"Error processing file {file_path}: {e}",
                                  hospital=hospital_id,
                                  file_path=file_path,
                                  error=str(e),
                                  stage="folder_watcher")

            self._shutdown.wait(self.poll_interval)

    def start(self) -> None:
        """Start watching directories in a background thread."""
        self._shutdown.clear()
        self._thread = threading.Thread(
            target=self._watch_loop,
            name="FolderWatcher",
            daemon=True,
        )
        self._thread.start()
        log_event(logger, "watcher_started",
                  f"Folder watcher started — monitoring {len(self.watch_dirs)} directories",
                  stage="folder_watcher")

    def stop(self, timeout: float = 5.0) -> None:
        """Stop the watcher."""
        self._shutdown.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=timeout)

    @property
    def stats(self) -> Dict:
        return {
            "directories_watched": len(self.watch_dirs),
            "files_discovered": self._files_discovered,
            "files_tracked": len(self._processed_files),
        }
