"""
Hospital Detector Processor.

Auto-detects which hospital produced a given JSON record by matching
its field structure against known hospital fingerprints.
Emulates NiFi's RouteOnAttribute processor for source detection.
"""

from typing import Any, Dict, Optional, Set

from ingestion.config.hospital_schemas import (
    HOSPITAL_FINGERPRINTS,
    HOSPITAL_NESTED_SIGNATURES,
)
from ingestion.pipeline_logging.pipeline_logger import get_pipeline_logger, log_event

logger = get_pipeline_logger("ingestion.nifi.hospital_detector")


class HospitalDetector:
    """Detects the source hospital from a record's field structure."""

    def __init__(self):
        self.fingerprints = HOSPITAL_FINGERPRINTS
        self.nested_sigs = HOSPITAL_NESTED_SIGNATURES
        self._detection_count = 0
        self._unknown_count = 0

    def _collect_keys(self, data: Dict[str, Any], depth: int = 0) -> Set[str]:
        """Collect all keys from a dict, including nested keys."""
        keys = set()
        if not isinstance(data, dict):
            return keys
        for key in data.keys():
            keys.add(key)
            if depth < 1 and isinstance(data[key], dict):
                for sub_key in data[key].keys():
                    keys.add(f"{key}.{sub_key}")
        return keys

    def detect(
        self,
        record: Dict[str, Any],
        hint: Optional[str] = None,
    ) -> Optional[str]:
        """
        Detect the hospital source from a record.

        Args:
            record: A single patient record dict.
            hint: Optional hospital_id hint (e.g. from folder name).

        Returns:
            Hospital identifier (e.g. "hospital_a") or None.
        """
        # If we have a hint, validate it
        if hint and hint in self.fingerprints:
            record_keys = set(record.keys())
            fingerprint = self.fingerprints[hint]
            overlap = len(record_keys & fingerprint)
            if overlap >= 2:  # At least 2 matching keys
                self._detection_count += 1
                return hint

        # Auto-detect by fingerprint matching
        record_keys = set(record.keys())
        best_match = None
        best_score = 0

        for hospital_id, fingerprint in self.fingerprints.items():
            overlap = len(record_keys & fingerprint)
            total = len(fingerprint)
            score = overlap / total if total > 0 else 0

            # Check nested signatures for higher confidence
            if hospital_id in self.nested_sigs:
                for parent_key, expected_children in self.nested_sigs[hospital_id].items():
                    if parent_key in record and isinstance(record[parent_key], dict):
                        child_keys = set(record[parent_key].keys())
                        nested_overlap = len(child_keys & expected_children)
                        score += nested_overlap * 0.1  # Boost score for nested matches

            if score > best_score:
                best_score = score
                best_match = hospital_id

        if best_match and best_score >= 0.3:  # Minimum confidence threshold
            self._detection_count += 1
            log_event(logger, "hospital_detected",
                      f"Detected hospital: {best_match} (confidence: {best_score:.2f})",
                      hospital=best_match,
                      stage="hospital_detector")
            return best_match

        self._unknown_count += 1
        log_event(logger, "hospital_detection_failed",
                  f"Could not detect hospital source (best score: {best_score:.2f})",
                  stage="hospital_detector")
        return None

    def detect_from_wrapper(self, data: Dict[str, Any]) -> Optional[str]:
        """
        Detect hospital from the file-level wrapper metadata.

        Args:
            data: The full parsed JSON file (including wrapper).

        Returns:
            Hospital identifier or None.
        """
        # Check for explicit hospital identifiers in wrapper
        identifiers = {
            "HOSP_A": "hospital_a",
            "HOSP_B": "hospital_b",
            "HOSP_C": "hospital_c",
            "HOSP_D": "hospital_d",
        }

        for key in ("hospital_code", "facility_code", "facility_id", "klinik_id"):
            code = data.get(key, "")
            if code in identifiers:
                return identifiers[code]

        # Fallback: detect from wrapper structure
        if "hospital_source" in data and "records" in data:
            return "hospital_a"
        if "facility_name" in data and "patient_records" in data:
            return "hospital_b"
        if "resource_type" in data and "entry" in data:
            return "hospital_c"
        if "klinik" in data and "patienten" in data:
            return "hospital_d"

        return None

    @property
    def stats(self) -> Dict[str, int]:
        return {
            "successful_detections": self._detection_count,
            "unknown_sources": self._unknown_count,
        }
