"""
Rule-Based Normalization Engine.

Applies deterministic transformations to hospital records before
(and sometimes instead of) LLM-based semantic normalization.

Responsibilities:
- Abbreviation expansion
- Field name mapping
- Gender normalization
- Date normalization
- Medication format standardization
- Known value canonicalization
- Per-hospital record extraction and field mapping
"""

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from ingestion.config.ingestion_config import HOSPITAL_REGISTRY
from ingestion.rules.date_rules import calculate_age, normalize_date
from ingestion.schema.canonical_schema import (
    create_empty_canonical_patient,
    compute_record_hash,
)
from ingestion.pipeline_logging.pipeline_logger import get_pipeline_logger, log_event

logger = get_pipeline_logger("ingestion.rules")

# ---------------------------------------------------------------------------
# Load rule files
# ---------------------------------------------------------------------------
_RULES_DIR = Path(__file__).resolve().parent


def _load_json_rules(filename: str) -> Dict:
    path = _RULES_DIR / filename
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


ABBREVIATION_RULES: Dict[str, str] = _load_json_rules("abbreviation_rules.json")
FIELD_MAPPING_RULES: Dict[str, Any] = _load_json_rules("field_mapping_rules.json")
GENDER_RULES: Dict[str, str] = _load_json_rules("gender_rules.json")["mappings"]


# ---------------------------------------------------------------------------
# Core Normalization Functions
# ---------------------------------------------------------------------------

def normalize_gender(value: Optional[str]) -> str:
    """Normalize gender to canonical form (Male/Female/Non-binary/Other/Unknown)."""
    if not value:
        return "Unknown"
    return GENDER_RULES.get(value.strip(), GENDER_RULES.get(value.strip().lower(), "Unknown"))


def expand_abbreviations(text: Optional[str]) -> Tuple[str, List[str]]:
    """
    Expand known medical abbreviations in text.

    Returns:
        Tuple of (expanded_text, list_of_expansions_applied).
    """
    if not text or not isinstance(text, str):
        return text or "", []

    expansions = []
    result = text

    # Sort abbreviations by length (longest first) to avoid partial matches
    sorted_abbrevs = sorted(ABBREVIATION_RULES.keys(), key=len, reverse=True)

    for abbrev in sorted_abbrevs:
        full_form = ABBREVIATION_RULES[abbrev]
        # Use word boundary matching to avoid partial replacements
        pattern = r'\b' + re.escape(abbrev) + r'\b'
        if re.search(pattern, result):
            result = re.sub(pattern, full_form, result)
            expansions.append(f"{abbrev} → {full_form}")

    return result, expansions


def expand_abbreviations_in_list(items: List[str]) -> Tuple[List[str], List[str]]:
    """Expand abbreviations in a list of strings."""
    expanded = []
    all_expansions = []
    for item in items:
        exp_text, exps = expand_abbreviations(item)
        expanded.append(exp_text)
        all_expansions.extend(exps)
    return expanded, all_expansions


# ---------------------------------------------------------------------------
# Hospital-Specific Record Extractors
# ---------------------------------------------------------------------------

def _get_nested(data: Dict, dotted_path: str, default=None):
    """Safely traverse a nested dict using dot notation."""
    keys = dotted_path.split(".")
    current = data
    for key in keys:
        if isinstance(current, dict):
            current = current.get(key, default)
        else:
            return default
        if current is None:
            return default
    return current


def _extract_hospital_a(record: Dict[str, Any]) -> Dict[str, Any]:
    """Extract fields from Hospital A (flat JSON)."""
    hospital_info = HOSPITAL_REGISTRY["hospital_a"]
    patient = create_empty_canonical_patient(hospital_info["id"], hospital_info["name"])

    patient["patient_id"] = record.get("mrn", "")

    # Patient name — Hospital A uses "Last, First" format
    raw_name = record.get("patient_name", "")
    if "," in raw_name:
        parts = raw_name.split(",", 1)
        patient["patient_name"] = f"{parts[1].strip()} {parts[0].strip()}"
    else:
        patient["patient_name"] = raw_name

    patient["date_of_birth"] = normalize_date(record.get("dob"))
    patient["age"] = calculate_age(record.get("dob"))
    patient["gender"] = normalize_gender(record.get("sex"))
    patient["department"] = record.get("dept", "")
    patient["admission_date"] = normalize_date(record.get("admit_dt"))
    patient["discharge_date"] = normalize_date(record.get("discharge_dt"))

    # Diagnosis — semicolon-separated, with abbreviations
    diag_raw = record.get("diagnosis", "")
    if diag_raw:
        diags = [d.strip() for d in diag_raw.split(";") if d.strip()]
        expanded_diags, _ = expand_abbreviations_in_list(diags)
        patient["diagnosis"] = expanded_diags

    # Medications — semicolon-separated string
    meds_raw = record.get("medications", "")
    if meds_raw:
        med_entries = [m.strip() for m in meds_raw.split(";") if m.strip()]
        medications = []
        for entry in med_entries:
            expanded, _ = expand_abbreviations(entry)
            medications.append({
                "name": expanded,
                "dosage": "",
                "frequency": "",
                "route": "Oral",
            })
        patient["medications"] = medications

    # Allergies — semicolon-separated
    allergies_raw = record.get("allergies", "")
    if allergies_raw:
        allergy_list = [a.strip() for a in allergies_raw.split(";") if a.strip()]
        expanded_allergies, _ = expand_abbreviations_in_list(allergy_list)
        patient["allergies"] = expanded_allergies

    # Labs
    labs = record.get("labs", [])
    lab_results = []
    for lab in labs:
        test_name, _ = expand_abbreviations(lab.get("test", ""))
        lab_results.append({
            "test_name": test_name,
            "value": lab.get("result", ""),
            "unit": "",
            "reference_range": "",
            "date": normalize_date(lab.get("dt")),
            "status": "",
        })
    patient["laboratory_results"] = lab_results

    # Vitals — parse from string
    vitals_raw = record.get("vitals", "")
    if vitals_raw:
        patient["vital_signs"] = [{"type": "composite", "value": vitals_raw, "unit": "", "date": None}]

    # Doctor notes
    notes_raw = record.get("doctor_notes", "")
    if notes_raw:
        expanded_notes, _ = expand_abbreviations(notes_raw)
        patient["physician_notes"] = [expanded_notes]

    # Attending physician
    attending = record.get("attending_physician", "")
    if attending:
        patient["encounter_history"] = [{
            "physician": attending,
            "department": patient["department"],
        }]

    # Address / phone
    if record.get("addr"):
        patient["metadata"]["address"] = record["addr"]
    if record.get("phone"):
        patient["metadata"]["phone"] = record["phone"]

    return patient


def _extract_hospital_b(record: Dict[str, Any]) -> Dict[str, Any]:
    """Extract fields from Hospital B (nested JSON)."""
    hospital_info = HOSPITAL_REGISTRY["hospital_b"]
    patient = create_empty_canonical_patient(hospital_info["id"], hospital_info["name"])

    # Patient info
    pinfo = record.get("patient_info", {})
    patient["patient_id"] = pinfo.get("medical_record_number", "")
    patient["patient_name"] = pinfo.get("full_name", "")
    patient["date_of_birth"] = normalize_date(pinfo.get("date_of_birth"))
    patient["age"] = calculate_age(pinfo.get("date_of_birth"))
    patient["gender"] = normalize_gender(pinfo.get("gender"))

    # Contact
    contact = pinfo.get("contact_details", {})
    if contact:
        patient["metadata"]["phone"] = contact.get("mobile", "")
        patient["metadata"]["email"] = contact.get("email", "")

    # Address
    addr = pinfo.get("address", {})
    if addr:
        parts = [addr.get("line1", ""), addr.get("city", ""), addr.get("state", ""), addr.get("pincode", "")]
        patient["metadata"]["address"] = ", ".join(p for p in parts if p)

    # Clinical
    clinical = record.get("clinical", {})

    # Diseases
    diseases = clinical.get("disease", [])
    if isinstance(diseases, list):
        patient["diagnosis"] = diseases
    elif isinstance(diseases, str):
        patient["diagnosis"] = [diseases]

    # Symptoms
    complaints = clinical.get("presenting_complaints", [])
    patient["symptoms"] = complaints if isinstance(complaints, list) else [complaints]

    # Prescriptions → medications
    prescriptions = clinical.get("prescription", [])
    medications = []
    for rx in prescriptions:
        medications.append({
            "name": rx.get("drug_name", ""),
            "dosage": rx.get("dose", ""),
            "frequency": rx.get("schedule", ""),
            "route": rx.get("route", ""),
        })
    patient["medications"] = medications

    # Observations → physician notes
    observations = clinical.get("observations", [])
    patient["physician_notes"] = observations if isinstance(observations, list) else [observations]

    # Allergies
    allergies = clinical.get("known_allergies", [])
    if allergies:
        patient["allergies"] = [
            a["allergen"] if isinstance(a, dict) else str(a) for a in allergies
        ]

    # Investigations → lab results
    investigations = clinical.get("investigations", [])
    lab_results = []
    for inv in investigations:
        lab_results.append({
            "test_name": inv.get("investigation_name", ""),
            "value": inv.get("result_summary", ""),
            "unit": "",
            "reference_range": "",
            "date": normalize_date(inv.get("date_performed")),
            "status": "",
        })
    patient["laboratory_results"] = lab_results

    # Vital signs
    vitals = clinical.get("vital_signs", {})
    if vitals and isinstance(vitals, dict):
        vital_list = []
        for vtype, vval in vitals.items():
            vital_list.append({"type": vtype, "value": str(vval), "unit": "", "date": None})
        patient["vital_signs"] = vital_list

    # Encounter history
    encounters = record.get("encounter_history", [])
    enc_list = []
    for enc in encounters:
        enc_list.append({
            "date": normalize_date(enc.get("date")),
            "type": enc.get("type", ""),
            "department": enc.get("department", ""),
            "physician": enc.get("consulting_doctor", ""),
            "reason": enc.get("chief_complaint", ""),
            "notes": enc.get("outcome", ""),
        })
    patient["encounter_history"] = enc_list

    # Department from physician
    physician = clinical.get("physician", {})
    if isinstance(physician, dict):
        patient["department"] = physician.get("specialization", "")

    return patient


def _extract_hospital_c(record: Dict[str, Any]) -> Dict[str, Any]:
    """Extract fields from Hospital C (mixed arrays)."""
    hospital_info = HOSPITAL_REGISTRY["hospital_c"]
    patient = create_empty_canonical_patient(hospital_info["id"], hospital_info["name"])

    # Demographics
    demo = record.get("demographics", {})
    patient["patient_id"] = demo.get("identifier", "")
    first = demo.get("first_name", "")
    last = demo.get("last_name", "")
    patient["patient_name"] = f"{first} {last}".strip()
    patient["date_of_birth"] = normalize_date(demo.get("birth_date"))
    patient["age"] = calculate_age(demo.get("birth_date"))
    patient["gender"] = normalize_gender(demo.get("biological_sex"))

    # Telecom
    telecoms = demo.get("telecom", [])
    for tc in telecoms:
        if tc.get("system") == "phone":
            patient["metadata"]["phone"] = tc.get("value", "")
        elif tc.get("system") == "email":
            patient["metadata"]["email"] = tc.get("value", "")

    # Address
    addr = demo.get("address", {})
    if addr:
        lines = addr.get("line", [])
        parts = lines + [addr.get("city", ""), addr.get("state", ""), addr.get("postal_code", "")]
        patient["metadata"]["address"] = ", ".join(p for p in parts if p)

    # Conditions → diagnoses
    conditions = record.get("conditions", [])
    patient["diagnosis"] = [c.get("description", "") for c in conditions if isinstance(c, dict)]

    # Encounters
    encounters = record.get("encounters", [])
    enc_list = []
    for enc in encounters:
        period = enc.get("period", {})
        enc_list.append({
            "date": normalize_date(period.get("start")),
            "type": enc.get("class", ""),
            "department": "",
            "physician": enc.get("participant", ""),
            "reason": enc.get("reason", ""),
            "notes": "",
        })
    patient["encounter_history"] = enc_list

    # Observations → vital signs
    observations = record.get("observations", [])
    vital_list = []
    for obs in observations:
        vital_list.append({
            "type": obs.get("display", ""),
            "value": obs.get("value", ""),
            "unit": "",
            "date": normalize_date(obs.get("effective_date")),
        })
    patient["vital_signs"] = vital_list

    # Laboratory
    labs = record.get("laboratory", [])
    lab_results = []
    for lab in labs:
        lab_results.append({
            "test_name": lab.get("display", ""),
            "value": lab.get("value", ""),
            "unit": lab.get("unit", ""),
            "reference_range": lab.get("reference_range", ""),
            "date": normalize_date(lab.get("date_collected")),
            "status": lab.get("interpretation", ""),
        })
    patient["laboratory_results"] = lab_results

    # Medications
    med_stmts = record.get("medication_statements", [])
    medications = []
    for ms in med_stmts:
        medications.append({
            "name": ms.get("medication_display", ""),
            "dosage": ms.get("dosage_instruction", ""),
            "frequency": "",
            "route": "",
        })
    patient["medications"] = medications

    # Allergies
    allergies = record.get("allergy_intolerances", [])
    patient["allergies"] = [
        a.get("substance", "") for a in allergies if isinstance(a, dict)
    ]

    return patient


def _extract_hospital_d(record: Dict[str, Any]) -> Dict[str, Any]:
    """Extract fields from Hospital D (highly nested, German terms)."""
    hospital_info = HOSPITAL_REGISTRY["hospital_d"]
    patient = create_empty_canonical_patient(hospital_info["id"], hospital_info["name"])

    # Demographics
    demo = record.get("patient_demographics", {})
    patient["patient_id"] = demo.get("patienten_id", "")
    vorname = demo.get("vorname", "")
    nachname = demo.get("nachname", "")
    patient["patient_name"] = f"{vorname} {nachname}".strip()
    patient["date_of_birth"] = normalize_date(demo.get("geburtsdatum"))
    patient["age"] = calculate_age(demo.get("geburtsdatum"))
    patient["gender"] = normalize_gender(demo.get("geschlecht"))

    # Contact
    kontakt = demo.get("kontakt", {})
    patient["metadata"]["phone"] = kontakt.get("telefon", "")
    patient["metadata"]["email"] = kontakt.get("email", "")

    # Address
    anschrift = demo.get("anschrift", {})
    if anschrift:
        parts = [anschrift.get("strasse", ""), anschrift.get("plz", ""), anschrift.get("ort", "")]
        patient["metadata"]["address"] = ", ".join(p for p in parts if p)

    # Allergies
    allergien = demo.get("allergien", [])
    if allergien:
        expanded_allergies, _ = expand_abbreviations_in_list(
            allergien if isinstance(allergien, list) else [allergien]
        )
        patient["allergies"] = expanded_allergies

    # Admission
    admission = record.get("admission", {})
    patient["admission_date"] = normalize_date(admission.get("aufnahmedatum"))
    patient["department"] = admission.get("ward", "")

    # Diagnoses
    diagnosen = admission.get("diagnosen", [])
    diag_list = []
    for dx in diagnosen:
        if isinstance(dx, dict):
            diag_text = dx.get("diagnose", "")
            expanded, _ = expand_abbreviations(diag_text)
            diag_list.append(expanded)
        elif isinstance(dx, str):
            expanded, _ = expand_abbreviations(dx)
            diag_list.append(expanded)
    patient["diagnosis"] = diag_list

    # Discharge
    discharge = record.get("discharge", {})
    if discharge:
        patient["discharge_date"] = normalize_date(discharge.get("entlassungsdatum"))
        brief = discharge.get("entlassungsbrief", "")
        if brief:
            patient["clinical_summary"] = brief

    # Pharmacy → medications
    pharmacy = record.get("pharmacy", {})
    orders = pharmacy.get("aktive_verordnungen", [])
    medications = []
    for order in orders:
        expanded_name, _ = expand_abbreviations(order.get("wirkstoff", ""))
        medications.append({
            "name": expanded_name,
            "dosage": f"{order.get('staerke', '')} {order.get('darreichung', '')}".strip(),
            "frequency": order.get("dosierung", ""),
            "route": order.get("verabreichung", ""),
        })
    patient["medications"] = medications

    # Physician notes
    notes_section = record.get("physician_notes", {})
    verlauf = notes_section.get("verlaufsberichte", [])
    note_texts = []
    for note in verlauf:
        text = note.get("text", "")
        if text:
            expanded, _ = expand_abbreviations(text)
            note_texts.append(expanded)
    patient["physician_notes"] = note_texts

    # Radiology → additional notes
    radiology = record.get("radiology", {})
    berichte = radiology.get("berichte", [])
    for bericht in berichte:
        finding = bericht.get("befund", "")
        untersuchung = bericht.get("untersuchung", "")
        if finding:
            patient["physician_notes"].append(f"[Radiology - {untersuchung}] {finding}")

    # Laboratory
    labor = record.get("labor", {})
    laborwerte = labor.get("laborwerte", [])
    lab_results = []
    for lw in laborwerte:
        test_name, _ = expand_abbreviations(lw.get("parameter", ""))
        lab_results.append({
            "test_name": test_name,
            "value": lw.get("wert", ""),
            "unit": "",
            "reference_range": lw.get("referenzbereich", ""),
            "date": normalize_date(lw.get("datum")),
            "status": "abnormal" if lw.get("auffaellig") else "normal",
        })
    patient["laboratory_results"] = lab_results

    return patient


# ---------------------------------------------------------------------------
# Extractor Registry
# ---------------------------------------------------------------------------

HOSPITAL_EXTRACTORS = {
    "hospital_a": _extract_hospital_a,
    "hospital_b": _extract_hospital_b,
    "hospital_c": _extract_hospital_c,
    "hospital_d": _extract_hospital_d,
}


# ---------------------------------------------------------------------------
# Main Rule Engine Interface
# ---------------------------------------------------------------------------

class RuleEngine:
    """
    Rule-based normalization engine.

    Applies deterministic transformations to convert hospital-specific
    records into the canonical patient schema without LLM involvement.
    """

    def __init__(self):
        self.abbreviation_rules = ABBREVIATION_RULES
        self.gender_rules = GENDER_RULES
        self.field_mapping_rules = FIELD_MAPPING_RULES
        self._normalization_count = 0

    def normalize_record(
        self,
        raw_record: Dict[str, Any],
        hospital_id: str,
        source_file: str = "",
    ) -> Dict[str, Any]:
        """
        Normalize a raw hospital record to canonical schema.

        Args:
            raw_record: The raw record from the hospital.
            hospital_id: Hospital identifier (e.g. "hospital_a").
            source_file: Source file path for provenance.

        Returns:
            A dict conforming to the canonical patient schema.
        """
        extractor = HOSPITAL_EXTRACTORS.get(hospital_id)
        if not extractor:
            log_event(
                logger, "rule_normalization_error",
                f"No extractor found for hospital: {hospital_id}",
                hospital=hospital_id,
                stage="rule_engine",
            )
            raise ValueError(f"No extractor registered for hospital: {hospital_id}")

        # Apply hospital-specific extraction
        canonical = extractor(raw_record)

        # Compute record hash for deduplication
        canonical["metadata"]["record_hash"] = compute_record_hash(canonical)
        canonical["metadata"]["source_file"] = source_file
        canonical["metadata"]["normalization_method"] = "rule_based"

        self._normalization_count += 1

        log_event(
            logger, "rule_normalization_success",
            f"Record normalized via rules: {canonical.get('patient_id', 'UNKNOWN')}",
            hospital=hospital_id,
            patient_id=canonical.get("patient_id"),
            record_hash=canonical["metadata"]["record_hash"],
            stage="rule_engine",
        )

        return canonical

    @property
    def normalization_count(self) -> int:
        return self._normalization_count
