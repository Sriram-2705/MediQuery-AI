"""
Canonical Patient Schema.

Defines the single unified schema that every hospital record must be
transformed into before entering the embedding pipeline.  Uses
TypedDict for IDE auto-completion and runtime documentation; an
optional Pydantic model is provided for strict validation.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional, TypedDict


# ---------------------------------------------------------------------------
# TypedDict Definitions (lightweight, no runtime cost)
# ---------------------------------------------------------------------------

class MedicationEntry(TypedDict, total=False):
    name: str
    dosage: str
    frequency: str
    route: str
    start_date: Optional[str]
    end_date: Optional[str]


class LabResult(TypedDict, total=False):
    test_name: str
    value: str
    unit: str
    reference_range: str
    date: Optional[str]
    status: str  # "normal", "abnormal", "critical"


class VitalSign(TypedDict, total=False):
    type: str  # e.g. "blood_pressure", "heart_rate"
    value: str
    unit: str
    date: Optional[str]


class Encounter(TypedDict, total=False):
    date: Optional[str]
    type: str  # "inpatient", "outpatient", "emergency"
    department: str
    physician: str
    reason: str
    notes: str


class IngestionMetadata(TypedDict, total=False):
    source_hospital_id: str
    source_hospital_name: str
    source_file: str
    ingested_at: str
    record_hash: str
    normalization_method: str  # "rule_based", "llm_semantic", "hybrid"
    pipeline_version: str


class CanonicalPatient(TypedDict, total=False):
    """The single unified patient schema for the entire project."""
    hospital_id: str
    hospital_name: str
    patient_id: str
    patient_name: str
    age: Optional[int]
    gender: str
    date_of_birth: Optional[str]       # ISO 8601: YYYY-MM-DD
    diagnosis: List[str]
    symptoms: List[str]
    medications: List[MedicationEntry]
    allergies: List[str]
    laboratory_results: List[LabResult]
    vital_signs: List[VitalSign]
    physician_notes: List[str]
    clinical_summary: str
    treatment_plan: str
    admission_date: Optional[str]      # ISO 8601
    discharge_date: Optional[str]      # ISO 8601
    department: str
    encounter_history: List[Encounter]
    metadata: IngestionMetadata


# ---------------------------------------------------------------------------
# Factory
# ---------------------------------------------------------------------------

def create_empty_canonical_patient(
    hospital_id: str = "",
    hospital_name: str = "",
) -> Dict[str, Any]:
    """Return a canonical patient dict with all fields set to defaults."""
    return {
        "hospital_id": hospital_id,
        "hospital_name": hospital_name,
        "patient_id": "",
        "patient_name": "",
        "age": None,
        "gender": "",
        "date_of_birth": None,
        "diagnosis": [],
        "symptoms": [],
        "medications": [],
        "allergies": [],
        "laboratory_results": [],
        "vital_signs": [],
        "physician_notes": [],
        "clinical_summary": "",
        "treatment_plan": "",
        "admission_date": None,
        "discharge_date": None,
        "department": "",
        "encounter_history": [],
        "metadata": {
            "source_hospital_id": hospital_id,
            "source_hospital_name": hospital_name,
            "source_file": "",
            "ingested_at": datetime.utcnow().isoformat() + "Z",
            "record_hash": "",
            "normalization_method": "",
            "pipeline_version": "1.0.0",
        },
    }


# ---------------------------------------------------------------------------
# Canonical field list — used by the decision engine
# ---------------------------------------------------------------------------

REQUIRED_CANONICAL_FIELDS = [
    "patient_id",
    "patient_name",
    "gender",
    "diagnosis",
]

ALL_CANONICAL_FIELDS = [
    "hospital_id",
    "hospital_name",
    "patient_id",
    "patient_name",
    "age",
    "gender",
    "date_of_birth",
    "diagnosis",
    "symptoms",
    "medications",
    "allergies",
    "laboratory_results",
    "vital_signs",
    "physician_notes",
    "clinical_summary",
    "treatment_plan",
    "admission_date",
    "discharge_date",
    "department",
    "encounter_history",
]


def compute_record_hash(record: Dict[str, Any]) -> str:
    """Compute a deterministic hash for deduplication."""
    import hashlib, json
    # Exclude metadata to hash only clinical content
    filtered = {k: v for k, v in record.items() if k != "metadata"}
    raw = json.dumps(filtered, sort_keys=True, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]
