"""
JSON Validator Processor.

Validates incoming JSON files for structural correctness.
Emulates NiFi's ValidateRecord processor.
"""

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from ingestion.pipeline_logging.pipeline_logger import get_pipeline_logger, log_event

logger = get_pipeline_logger("ingestion.nifi.json_validator")


class JSONValidator:
    """Validates JSON files and extracts patient records."""

    def __init__(self):
        self._valid_count = 0
        self._invalid_count = 0

    def validate_file(self, file_path: str) -> Tuple[bool, Optional[Dict], Optional[str]]:
        """
        Validate a JSON file.

        Args:
            file_path: Path to the JSON file.

        Returns:
            Tuple of (is_valid, parsed_data, error_message).
        """
        path = Path(file_path)

        # Check file exists
        if not path.exists():
            self._invalid_count += 1
            return False, None, f"File not found: {file_path}"

        # Check file extension
        if path.suffix.lower() != ".json":
            self._invalid_count += 1
            return False, None, f"Not a JSON file: {path.suffix}"

        # Check file is not empty
        if path.stat().st_size == 0:
            self._invalid_count += 1
            return False, None, "Empty file"

        # Try parsing JSON
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except json.JSONDecodeError as e:
            self._invalid_count += 1
            error = f"Invalid JSON: {e.msg} at line {e.lineno}, column {e.colno}"
            log_event(logger, "validation_failure",
                      error, file_path=str(file_path), stage="json_validator")
            return False, None, error
        except UnicodeDecodeError as e:
            self._invalid_count += 1
            error = f"Encoding error: {e}"
            return False, None, error

        # Validate it's a dict (not a list or primitive)
        if not isinstance(data, dict):
            self._invalid_count += 1
            return False, None, f"Root element must be an object, got {type(data).__name__}"

        self._valid_count += 1
        log_event(logger, "validation_success",
                  f"File validated: {path.name}",
                  file_path=str(file_path), stage="json_validator")

        return True, data, None

    def extract_records(self, data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        Extract individual patient records from a validated JSON file.

        Handles various wrapper formats used by different hospitals.

        Args:
            data: Parsed JSON data.

        Returns:
            List of individual patient record dicts.
        """
        # Hospital A uses "records"
        if "records" in data and isinstance(data["records"], list):
            return data["records"]

        # Hospital B uses "patient_records"
        if "patient_records" in data and isinstance(data["patient_records"], list):
            return data["patient_records"]

        # Hospital C uses "entry"
        if "entry" in data and isinstance(data["entry"], list):
            return data["entry"]

        # Hospital D uses "patienten"
        if "patienten" in data and isinstance(data["patienten"], list):
            return data["patienten"]

        # Generic — try common keys
        for key in ("patients", "data", "items", "results"):
            if key in data and isinstance(data[key], list):
                return data[key]

        # If the root is itself a single record, wrap it
        if any(k in data for k in ("patient_id", "mrn", "patient_info",
                                    "demographics", "patient_demographics")):
            return [data]

        log_event(logger, "record_extraction_warning",
                  "Could not identify record array in JSON — treating as single record",
                  stage="json_validator")
        return [data]

    @property
    def stats(self) -> Dict[str, int]:
        return {
            "valid_files": self._valid_count,
            "invalid_files": self._invalid_count,
        }
