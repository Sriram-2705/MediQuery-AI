"""
Decision Engine.

After rule-based normalization, evaluates whether a record is fully
normalized or needs LLM semantic normalization.

Routing logic:
  - If record meets completeness thresholds → Embedding Queue
  - If record has gaps or unknown terms     → Semantic Normalization Queue

Thresholds are configurable via ingestion_config.
"""

from typing import Any, Dict, List, Tuple

from ingestion.config.ingestion_config import MIN_FIELD_COMPLETION, MIN_KNOWN_TERM_RATIO
from ingestion.schema.canonical_schema import ALL_CANONICAL_FIELDS, REQUIRED_CANONICAL_FIELDS
from ingestion.rules.rule_engine import ABBREVIATION_RULES
from ingestion.pipeline_logging.pipeline_logger import get_pipeline_logger, log_event

logger = get_pipeline_logger("ingestion.decision_engine")


class DecisionEngine:
    """
    Routes normalized records to either the embedding queue (fully
    normalized) or the semantic normalization queue (needs LLM).
    """

    def __init__(
        self,
        min_field_completion: float = MIN_FIELD_COMPLETION,
        min_known_term_ratio: float = MIN_KNOWN_TERM_RATIO,
    ):
        """
        Args:
            min_field_completion: Minimum fraction of canonical fields
                that must be non-empty (0.0–1.0).
            min_known_term_ratio: Minimum fraction of diagnosis/medication
                terms that must be recognized (0.0–1.0).
        """
        self.min_field_completion = min_field_completion
        self.min_known_term_ratio = min_known_term_ratio
        self._routed_to_embedding = 0
        self._routed_to_llm = 0

    def evaluate(self, record: Dict[str, Any]) -> Tuple[str, Dict[str, Any]]:
        """
        Evaluate a normalized record and decide the routing.

        Args:
            record: A canonical patient record.

        Returns:
            Tuple of (route, details) where:
                route: "embedding" or "semantic_normalization"
                details: Dict with evaluation metrics.
        """
        details: Dict[str, Any] = {
            "field_completion": 0.0,
            "required_fields_present": False,
            "missing_required": [],
            "missing_optional": [],
            "has_clinical_summary": False,
            "diagnosis_count": 0,
            "medication_count": 0,
            "needs_llm_reasons": [],
        }

        # --- Check required fields ---
        missing_required = []
        for field in REQUIRED_CANONICAL_FIELDS:
            val = record.get(field)
            if not val or (isinstance(val, list) and len(val) == 0):
                missing_required.append(field)

        details["missing_required"] = missing_required
        details["required_fields_present"] = len(missing_required) == 0

        # --- Check overall field completion ---
        populated = 0
        total = len(ALL_CANONICAL_FIELDS)
        missing_optional = []

        for field in ALL_CANONICAL_FIELDS:
            val = record.get(field)
            if val and (not isinstance(val, (list, dict)) or len(val) > 0):
                populated += 1
            else:
                if field not in REQUIRED_CANONICAL_FIELDS:
                    missing_optional.append(field)

        completion = populated / total if total > 0 else 0.0
        details["field_completion"] = round(completion, 3)
        details["missing_optional"] = missing_optional

        # --- Check clinical summary ---
        details["has_clinical_summary"] = bool(record.get("clinical_summary"))

        # --- Count diagnoses and medications ---
        details["diagnosis_count"] = len(record.get("diagnosis", []))
        details["medication_count"] = len(record.get("medications", []))

        # --- Determine routing ---
        needs_llm_reasons = []

        # Only send to LLM if there are raw physician notes that need to be
        # refactored/expanded into a readable clinical summary.
        physician_notes = record.get("physician_notes", [])
        if physician_notes:
            needs_llm_reasons.append("Contains raw physician notes requiring semantic refactoring")

        details["needs_llm_reasons"] = needs_llm_reasons

        # Final routing decision
        if needs_llm_reasons:
            route = "semantic_normalization"
            self._routed_to_llm += 1
        else:
            route = "embedding"
            self._routed_to_embedding += 1

        patient_id = record.get("patient_id", "UNKNOWN")
        log_event(
            logger, "decision_routing",
            f"Record {patient_id} routed to: {route}",
            patient_id=patient_id,
            hospital=record.get("hospital_id"),
            stage="decision_engine",
        )

        return route, details

    @property
    def stats(self) -> Dict[str, int]:
        """Return routing statistics."""
        return {
            "routed_to_embedding": self._routed_to_embedding,
            "routed_to_llm": self._routed_to_llm,
            "total": self._routed_to_embedding + self._routed_to_llm,
        }
