import json
import logging
from pathlib import Path
from typing import Any, Dict, List

logger = logging.getLogger(__name__)

def make_field(value: Any, path: str) -> Dict[str, Any]:
    """Helper to structure normalized fields with value and source path provenance."""
    return {
        "value": value if value is not None else "Not Available",
        "source_path": path
    }

def normalize_single_patient(p: Dict[str, Any], p_idx: int) -> Dict[str, Any]:
    """Normalize a single patient dict into structured sub-entities with provenance."""
    pid = p.get("patient_id", "UNKNOWN")
    
    # 1. Patient entity fields
    patient_entity = {
        "patient_id": make_field(pid, f"patients[{p_idx}].patient_id"),
        "name": make_field(p.get("name"), f"patients[{p_idx}].name"),
        "age": make_field(p.get("age"), f"patients[{p_idx}].age"),
        "gender": make_field(p.get("gender"), f"patients[{p_idx}].gender"),
        "blood_group": make_field(p.get("blood_group"), f"patients[{p_idx}].blood_group"),
        "address": make_field(p.get("address"), f"patients[{p_idx}].address"),
    }
    
    # Nested contact info
    contact = p.get("contact", {})
    patient_entity["phone"] = make_field(contact.get("phone"), f"patients[{p_idx}].contact.phone")
    patient_entity["email"] = make_field(contact.get("email"), f"patients[{p_idx}].contact.email")

    # 2. Medications
    medications = []
    for m_idx, med in enumerate(p.get("medications", [])):
        medications.append({
            "entity_id": f"{pid}_medication_{m_idx}",
            "name": make_field(med.get("name"), f"patients[{p_idx}].medications[{m_idx}].name"),
            "dosage": make_field(med.get("dosage"), f"patients[{p_idx}].medications[{m_idx}].dosage"),
            "frequency": make_field(med.get("frequency"), f"patients[{p_idx}].medications[{m_idx}].frequency"),
            "start_date": make_field(med.get("start_date"), f"patients[{p_idx}].medications[{m_idx}].start_date")
        })

    # 3. Encounters (Visits)
    encounters = []
    notes = []
    for v_idx, visit in enumerate(p.get("visits", [])):
        encounters.append({
            "entity_id": f"{pid}_encounter_{v_idx}",
            "date": make_field(visit.get("date"), f"patients[{p_idx}].visits[{v_idx}].date"),
            "doctor": make_field(visit.get("doctor"), f"patients[{p_idx}].visits[{v_idx}].doctor"),
            "reason": make_field(visit.get("reason"), f"patients[{p_idx}].visits[{v_idx}].reason")
        })
        # If there's a reason or clinician comment, create a note entity
        if visit.get("reason"):
            notes.append({
                "entity_id": f"{pid}_note_{v_idx}",
                "note_text": make_field(f"Reason for visit: {visit.get('reason')}", f"patients[{p_idx}].visits[{v_idx}].reason"),
                "author": make_field(visit.get("doctor"), f"patients[{p_idx}].visits[{v_idx}].doctor"),
                "date": make_field(visit.get("date"), f"patients[{p_idx}].visits[{v_idx}].date")
            })

    # 4. Lab Results
    lab_results = []
    for l_idx, lab in enumerate(p.get("lab_reports", [])):
        lab_results.append({
            "entity_id": f"{pid}_lab_result_{l_idx}",
            "test_name": make_field(lab.get("test_name"), f"patients[{p_idx}].lab_reports[{l_idx}].test_name"),
            "value": make_field(lab.get("value"), f"patients[{p_idx}].lab_reports[{l_idx}].value"),
            "date": make_field(lab.get("date"), f"patients[{p_idx}].lab_reports[{l_idx}].date")
        })

    # 5. Allergies
    allergies = []
    for a_idx, allergy in enumerate(p.get("allergies", [])):
        # Sometimes allergies is just a list of strings
        if isinstance(allergy, str):
            allergies.append({
                "entity_id": f"{pid}_allergy_{a_idx}",
                "allergen": make_field(allergy, f"patients[{p_idx}].allergies[{a_idx}]")
            })
        elif isinstance(allergy, dict):
            allergies.append({
                "entity_id": f"{pid}_allergy_{a_idx}",
                "allergen": make_field(allergy.get("allergen"), f"patients[{p_idx}].allergies[{a_idx}].allergen")
            })

    return {
        "patient": patient_entity,
        "medications": medications,
        "encounters": encounters,
        "lab_results": lab_results,
        "allergies": allergies,
        "notes": notes,
        "conditions": [make_field(c, f"patients[{p_idx}].conditions[{c_idx}]") for c_idx, c in enumerate(p.get("conditions", []))]
    }

def normalize_dataset(json_path: str, output_path: str) -> List[Dict[str, Any]]:
    """Load, normalize and save the patient database."""
    json_path_obj = Path(json_path).resolve()
    output_path_obj = Path(output_path).resolve()

    logger.info(f"Normalizing dataset from {json_path_obj}")
    with open(json_path_obj, "r", encoding="utf-8") as f:
        data = json.load(f)

    patients_raw = data.get("patients", [])
    normalized_list = []
    
    for idx, p in enumerate(patients_raw):
        normalized_list.append(normalize_single_patient(p, idx))

    logger.info(f"Writing normalized dataset to {output_path_obj}")
    with open(output_path_obj, "w", encoding="utf-8") as f:
        json.dump({"patients": normalized_list}, f, indent=2)

    return normalized_list
