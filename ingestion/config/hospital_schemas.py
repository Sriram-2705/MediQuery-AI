"""
Hospital Schema Definitions.

Schema fingerprints for auto-detecting which hospital produced a given
JSON file.  Each entry maps a hospital key to a set of "signature" fields
that uniquely identify that hospital's data format.

To onboard a new hospital, add an entry here and a corresponding
field-mapping rule in field_mapping_rules.json.
"""

from typing import Dict, Set

# ---------------------------------------------------------------------------
# Schema Fingerprints
# ---------------------------------------------------------------------------
# Each hospital's JSON uses a unique combination of top-level / nested keys.
# The detector checks which fingerprint has the highest overlap with the
# incoming record's keys.

HOSPITAL_FINGERPRINTS: Dict[str, Set[str]] = {
    "hospital_a": {
        "mrn",
        "patient_name",
        "dob",
        "sex",
        "diagnosis",
        "doctor_notes",
        "attending_physician",
        "admit_dt",
        "discharge_dt",
        "dept",
    },
    "hospital_b": {
        "patient_info",
        "clinical",
        "encounter_history",
        "insurance",
    },
    "hospital_c": {
        "demographics",
        "encounters",
        "observations",
        "laboratory",
        "care_team",
    },
    "hospital_d": {
        "admission",
        "discharge",
        "radiology",
        "physician_notes",
        "pharmacy",
        "patient_demographics",
    },
}

# ---------------------------------------------------------------------------
# Nested Key Signatures — for deeper fingerprinting when top-level
# keys are ambiguous
# ---------------------------------------------------------------------------
HOSPITAL_NESTED_SIGNATURES: Dict[str, Dict[str, Set[str]]] = {
    "hospital_b": {
        "patient_info": {"full_name", "date_of_birth", "gender", "medical_record_number"},
        "clinical": {"disease", "physician", "prescription", "observations"},
    },
    "hospital_c": {
        "demographics": {"first_name", "last_name", "birth_date", "biological_sex"},
        "laboratory": set(),  # array — presence alone is a signal
    },
    "hospital_d": {
        "admission": {"admitting_diagnosis", "admission_date", "ward"},
        "discharge": {"discharge_summary", "discharge_date", "follow_up"},
    },
}
