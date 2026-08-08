"""
Hospital C — Regional Health Network — Dataset Generator.

Schema: Mixed arrays with HL7-like structure.
Date format: YYYY/MM/DD HH:MM.
Gender: biological_sex field with values "male" / "female" / "other".
Uses LOINC-style codes for lab tests.
Data organized into encounters[], observations[], laboratory[] arrays.
55 realistic synthetic patients.
"""

import json
import random
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List

# ---------------------------------------------------------------------------
# Clinical Reference Data
# ---------------------------------------------------------------------------

FIRST_NAMES = [
    "Alexander", "Sophia", "Benjamin", "Isabella", "Ethan", "Olivia",
    "Mason", "Ava", "Logan", "Emma", "Lucas", "Mia", "Jacob",
    "Charlotte", "Liam", "Amelia", "Noah", "Harper", "Oliver",
    "Evelyn", "Elijah", "Abigail", "Aiden", "Ella", "James",
    "Scarlett", "Carter", "Grace", "Sebastian", "Chloe",
]
LAST_NAMES = [
    "O'Sullivan", "MacDonald", "Fitzgerald", "O'Connor", "McCarthy",
    "Reilly", "O'Brien", "Gallagher", "Murray", "Walsh",
    "Brennan", "Burke", "Collins", "Doyle", "Flynn",
    "Hayes", "Kelly", "Kennedy", "Lynch", "Murphy",
]

# LOINC-style lab codes
LAB_TESTS_C = [
    {"code": "2093-3", "name": "Total Cholesterol", "unit": "mg/dL", "range": (120, 300)},
    {"code": "2571-8", "name": "Triglycerides", "unit": "mg/dL", "range": (50, 400)},
    {"code": "2085-9", "name": "HDL Cholesterol", "unit": "mg/dL", "range": (25, 90)},
    {"code": "13457-7", "name": "LDL Cholesterol", "unit": "mg/dL", "range": (50, 220)},
    {"code": "4548-4", "name": "Hemoglobin A1c", "unit": "%", "range": None},
    {"code": "2345-7", "name": "Glucose", "unit": "mg/dL", "range": (60, 350)},
    {"code": "2160-0", "name": "Creatinine", "unit": "mg/dL", "range": None},
    {"code": "3094-0", "name": "Blood Urea Nitrogen", "unit": "mg/dL", "range": (6, 45)},
    {"code": "6690-2", "name": "White Blood Cell Count", "unit": "x10^3/uL", "range": None},
    {"code": "718-7", "name": "Hemoglobin", "unit": "g/dL", "range": None},
    {"code": "4544-3", "name": "Hematocrit", "unit": "%", "range": None},
    {"code": "777-3", "name": "Platelet Count", "unit": "x10^3/uL", "range": (150, 400)},
    {"code": "1742-6", "name": "ALT", "unit": "U/L", "range": (5, 80)},
    {"code": "1920-8", "name": "AST", "unit": "U/L", "range": (5, 70)},
    {"code": "3016-3", "name": "TSH", "unit": "mIU/L", "range": None},
    {"code": "2823-3", "name": "Potassium", "unit": "mEq/L", "range": None},
    {"code": "2951-2", "name": "Sodium", "unit": "mEq/L", "range": None},
    {"code": "1988-5", "name": "CRP", "unit": "mg/L", "range": None},
    {"code": "30313-1", "name": "Hemoglobin A1c/Hemoglobin.total", "unit": "%", "range": None},
    {"code": "14749-6", "name": "Glucose Fasting", "unit": "mg/dL", "range": (60, 300)},
]

CONDITION_CODES = [
    {"icd10": "I10", "description": "Essential hypertension"},
    {"icd10": "E11.9", "description": "Type 2 diabetes mellitus without complications"},
    {"icd10": "J44.1", "description": "Chronic obstructive pulmonary disease with acute exacerbation"},
    {"icd10": "I25.10", "description": "Atherosclerotic heart disease of native coronary artery"},
    {"icd10": "I50.9", "description": "Heart failure, unspecified"},
    {"icd10": "I48.91", "description": "Unspecified atrial fibrillation"},
    {"icd10": "N18.3", "description": "Chronic kidney disease, stage 3"},
    {"icd10": "K21.0", "description": "Gastroesophageal reflux disease with esophagitis"},
    {"icd10": "M06.9", "description": "Rheumatoid arthritis, unspecified"},
    {"icd10": "M32.9", "description": "Systemic lupus erythematosus, unspecified"},
    {"icd10": "F33.1", "description": "Major depressive disorder, recurrent, moderate"},
    {"icd10": "F41.1", "description": "Generalized anxiety disorder"},
    {"icd10": "M17.9", "description": "Osteoarthritis of knee, unspecified"},
    {"icd10": "E03.9", "description": "Hypothyroidism, unspecified"},
    {"icd10": "E78.5", "description": "Hyperlipidemia, unspecified"},
    {"icd10": "J45.20", "description": "Mild intermittent asthma, uncomplicated"},
    {"icd10": "G20", "description": "Parkinson disease"},
    {"icd10": "G40.909", "description": "Epilepsy, unspecified, not intractable"},
    {"icd10": "C71.9", "description": "Malignant neoplasm of brain, unspecified"},
    {"icd10": "C34.90", "description": "Malignant neoplasm of unspecified part of bronchus or lung"},
]

CARE_TEAM_ROLES = [
    "Primary Care Physician", "Attending Physician", "Consulting Specialist",
    "Nurse Practitioner", "Registered Nurse", "Pharmacist",
    "Physical Therapist", "Social Worker", "Case Manager",
]

CARE_TEAM_MEMBERS = [
    "Dr. Emily Watson", "Dr. Sean O'Brien", "Dr. Claire Fitzgerald",
    "Dr. Patrick Murray", "Dr. Laura Collins", "NP Sarah Hayes",
    "RN Michael Kelly", "PharmD Jennifer Lynch", "PT David Burke",
    "SW Karen Doyle", "CM Lisa Brennan",
]

OBSERVATION_CATEGORIES = [
    "vital-signs", "social-history", "exam-finding", "functional-status",
]

OBSERVATION_TYPES = [
    {"category": "vital-signs", "code": "85354-9", "display": "Blood pressure panel",
     "gen_value": lambda: f"{random.randint(100,180)}/{random.randint(60,100)} mmHg"},
    {"category": "vital-signs", "code": "8867-4", "display": "Heart rate",
     "gen_value": lambda: f"{random.randint(55,120)} /min"},
    {"category": "vital-signs", "code": "8310-5", "display": "Body temperature",
     "gen_value": lambda: f"{random.uniform(36.0,39.5):.1f} degC"},
    {"category": "vital-signs", "code": "9279-1", "display": "Respiratory rate",
     "gen_value": lambda: f"{random.randint(12,28)} /min"},
    {"category": "vital-signs", "code": "2708-6", "display": "Oxygen saturation",
     "gen_value": lambda: f"{random.randint(88,100)} %"},
    {"category": "vital-signs", "code": "29463-7", "display": "Body weight",
     "gen_value": lambda: f"{random.randint(40,130)} kg"},
    {"category": "vital-signs", "code": "8302-2", "display": "Body height",
     "gen_value": lambda: f"{random.randint(140,200)} cm"},
    {"category": "social-history", "code": "72166-2", "display": "Tobacco smoking status",
     "gen_value": lambda: random.choice(["Current smoker", "Former smoker", "Never smoker"])},
    {"category": "social-history", "code": "11331-6", "display": "Alcohol use",
     "gen_value": lambda: random.choice(["Social drinker", "Non-drinker", "Heavy drinker", "Occasional"])},
]

MEDICATIONS_C = [
    {"rxnorm": "860975", "display": "Metformin 500 MG Oral Tablet", "sig": "Take 1 tablet by mouth twice daily"},
    {"rxnorm": "314076", "display": "Lisinopril 10 MG Oral Tablet", "sig": "Take 1 tablet by mouth once daily"},
    {"rxnorm": "259255", "display": "Atorvastatin 40 MG Oral Tablet", "sig": "Take 1 tablet by mouth at bedtime"},
    {"rxnorm": "197361", "display": "Amlodipine 5 MG Oral Tablet", "sig": "Take 1 tablet by mouth once daily"},
    {"rxnorm": "198211", "display": "Omeprazole 20 MG Delayed Release Oral Capsule", "sig": "Take 1 capsule by mouth once daily"},
    {"rxnorm": "979480", "display": "Losartan 50 MG Oral Tablet", "sig": "Take 1 tablet by mouth once daily"},
    {"rxnorm": "435", "display": "Albuterol 0.083 MG/ML Inhalation Solution", "sig": "Inhale 1 vial via nebulizer every 4-6 hours as needed"},
    {"rxnorm": "310429", "display": "Gabapentin 300 MG Oral Capsule", "sig": "Take 1 capsule by mouth three times daily"},
    {"rxnorm": "312938", "display": "Sertraline 50 MG Oral Tablet", "sig": "Take 1 tablet by mouth once daily"},
    {"rxnorm": "866924", "display": "Metoprolol Succinate 25 MG Extended Release Oral Tablet", "sig": "Take 1 tablet by mouth twice daily"},
    {"rxnorm": "855332", "display": "Warfarin Sodium 5 MG Oral Tablet", "sig": "Take 1 tablet by mouth once daily"},
    {"rxnorm": "311036", "display": "Furosemide 40 MG Oral Tablet", "sig": "Take 1 tablet by mouth once daily"},
    {"rxnorm": "197591", "display": "Clopidogrel 75 MG Oral Tablet", "sig": "Take 1 tablet by mouth once daily"},
    {"rxnorm": "966247", "display": "Levothyroxine Sodium 50 MCG Oral Tablet", "sig": "Take 1 tablet by mouth once daily on empty stomach"},
]

ALLERGIES_C = [
    {"substance": "Penicillin V", "criticality": "high", "manifestation": "Anaphylaxis"},
    {"substance": "Sulfonamide Antibacterial", "criticality": "low", "manifestation": "Skin rash"},
    {"substance": "Aspirin", "criticality": "high", "manifestation": "Bronchospasm"},
    {"substance": "Iodine", "criticality": "high", "manifestation": "Anaphylactoid reaction"},
    {"substance": "Latex", "criticality": "low", "manifestation": "Contact dermatitis"},
    {"substance": "Peanut protein", "criticality": "high", "manifestation": "Angioedema"},
    {"substance": "Codeine phosphate", "criticality": "low", "manifestation": "Nausea"},
    {"substance": "No Known Drug Allergies", "criticality": "none", "manifestation": "N/A"},
]


def _random_datetime_c(start_year: int = 2023, end_year: int = 2025) -> str:
    """Generate datetime in YYYY/MM/DD HH:MM format (Hospital C's format)."""
    start = datetime(start_year, 1, 1)
    end = datetime(end_year, 12, 31)
    delta = (end - start).days
    d = start + timedelta(days=random.randint(0, delta), hours=random.randint(0, 23), minutes=random.randint(0, 59))
    return d.strftime("%Y/%m/%d %H:%M")


def _random_dob_c(min_age: int = 18, max_age: int = 88) -> str:
    """Generate DOB in YYYY/MM/DD."""
    age = random.randint(min_age, max_age)
    year = datetime.now().year - age
    month = random.randint(1, 12)
    day = random.randint(1, 28)
    return f"{year}/{month:02d}/{day:02d}"


def _generate_lab_value(test: Dict) -> str:
    """Generate a realistic lab value."""
    name = test["name"]
    if "A1c" in name:
        return f"{random.uniform(4.5, 12.0):.1f}"
    elif name == "Creatinine":
        return f"{random.uniform(0.5, 5.0):.2f}"
    elif "WBC" in name or "White" in name:
        return f"{random.uniform(3.0, 18.0):.1f}"
    elif name == "Hemoglobin":
        return f"{random.uniform(7.0, 17.0):.1f}"
    elif name == "Hematocrit":
        return f"{random.uniform(25.0, 52.0):.1f}"
    elif name == "TSH":
        return f"{random.uniform(0.3, 8.0):.2f}"
    elif name == "Potassium":
        return f"{random.uniform(3.0, 6.0):.1f}"
    elif name == "Sodium":
        return f"{random.randint(130, 150)}"
    elif name == "CRP":
        return f"{random.uniform(0.1, 20.0):.1f}"
    elif test.get("range"):
        lo, hi = test["range"]
        return str(random.randint(lo, hi))
    return str(random.randint(10, 200))


def generate_hospital_c_patient(index: int) -> Dict[str, Any]:
    """Generate a single Hospital C patient record (mixed arrays)."""
    sex = random.choice(["male", "female", "other"])
    first = random.choice(FIRST_NAMES)
    last = random.choice(LAST_NAMES)
    dob = _random_dob_c()

    # Demographics block
    demographics = {
        "resource_type": "Patient",
        "identifier": f"RHN-{30000 + index:06d}",
        "first_name": first,
        "last_name": last,
        "birth_date": dob,
        "biological_sex": sex,
        "marital_status": random.choice(["Married", "Single", "Divorced", "Widowed", None]),
        "language": random.choice(["English", "Spanish", "French", "Mandarin", "English"]),
        "blood_type": random.choice(["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"]),
        "telecom": [
            {"system": "phone", "value": f"+1-{random.randint(200,999)}-{random.randint(200,999)}-{random.randint(1000,9999)}", "use": "mobile"},
        ],
    }

    # Sometimes add email
    if random.random() > 0.2:
        clean_last = last.lower().replace("'", "")
        demographics["telecom"].append(
            {"system": "email", "value": f"{first.lower()}.{clean_last}@regionhealth.org", "use": "work"}
        )

    # Address
    if random.random() > 0.15:
        demographics["address"] = {
            "line": [f"{random.randint(1, 9999)} {random.choice(['Broadway', 'Fifth Ave', 'Elm Street', 'Maple Drive', 'Oak Boulevard'])}"],
            "city": random.choice(["Boston", "Hartford", "Providence", "Portland", "Burlington", "Manchester"]),
            "state": random.choice(["MA", "CT", "RI", "ME", "VT", "NH"]),
            "postal_code": f"0{random.randint(1000, 9999)}",
            "country": "US",
        }

    # Conditions
    num_conditions = random.randint(1, 3)
    conditions = random.sample(CONDITION_CODES, min(num_conditions, len(CONDITION_CODES)))

    # Encounters
    encounters = []
    num_encounters = random.randint(1, 4)
    for enc_i in range(num_encounters):
        enc = {
            "encounter_id": f"RHN-ENC-{index:04d}-{enc_i + 1:03d}",
            "status": random.choice(["finished", "in-progress", "cancelled"]),
            "class": random.choice(["ambulatory", "inpatient", "emergency", "observation"]),
            "period": {
                "start": _random_datetime_c(2024, 2025),
            },
            "reason": random.choice(conditions)["description"],
            "service_provider": "Regional Health Network",
            "participant": random.choice(CARE_TEAM_MEMBERS),
        }
        if enc["status"] == "finished":
            enc["period"]["end"] = _random_datetime_c(2025, 2025)
        encounters.append(enc)

    # Observations (vitals + social history)
    observations = []
    num_obs = random.randint(3, 6)
    obs_samples = random.sample(OBSERVATION_TYPES, min(num_obs, len(OBSERVATION_TYPES)))
    for obs_type in obs_samples:
        obs = {
            "category": obs_type["category"],
            "code": obs_type["code"],
            "display": obs_type["display"],
            "value": obs_type["gen_value"](),
            "effective_date": _random_datetime_c(2024, 2025),
            "status": "final",
        }
        observations.append(obs)

    # Laboratory
    laboratory = []
    num_labs = random.randint(1, 5)
    lab_samples = random.sample(LAB_TESTS_C, min(num_labs, len(LAB_TESTS_C)))
    for test in lab_samples:
        lab_entry = {
            "code": test["code"],
            "display": test["name"],
            "value": _generate_lab_value(test),
            "unit": test["unit"],
            "reference_range": f"{test['range'][0]}-{test['range'][1]} {test['unit']}" if test.get("range") else "See reference",
            "date_collected": _random_datetime_c(2024, 2025),
            "status": random.choice(["final", "preliminary"]),
            "interpretation": random.choice(["normal", "abnormal", "critical", "normal", "normal"]),
        }
        laboratory.append(lab_entry)

    # Medications
    num_meds = random.randint(1, 5)
    active_meds = random.sample(MEDICATIONS_C, min(num_meds, len(MEDICATIONS_C)))
    medication_statements = []
    for med in active_meds:
        med_stmt = {
            "rxnorm_code": med["rxnorm"],
            "medication_display": med["display"],
            "dosage_instruction": med["sig"],
            "status": random.choice(["active", "completed", "on-hold"]),
            "date_asserted": _random_datetime_c(2023, 2025),
        }
        medication_statements.append(med_stmt)

    # Care team
    num_team = random.randint(2, 4)
    care_team = []
    team_members = random.sample(list(zip(CARE_TEAM_MEMBERS, CARE_TEAM_ROLES)), min(num_team, len(CARE_TEAM_MEMBERS)))
    for member, role in team_members:
        care_team.append({"member": member, "role": role})

    # Allergies
    if random.random() > 0.15:
        num_allergies = random.randint(1, 3)
        allergies = random.sample(ALLERGIES_C, min(num_allergies, len(ALLERGIES_C)))
    else:
        allergies = []

    # Build the record
    record: Dict[str, Any] = {
        "demographics": demographics,
        "conditions": conditions,
        "encounters": encounters,
        "observations": observations,
        "laboratory": laboratory,
        "medication_statements": medication_statements,
        "care_team": care_team,
    }

    if allergies:
        record["allergy_intolerances"] = allergies

    return record


def generate_hospital_c_dataset(count: int = 55) -> Dict[str, Any]:
    """Generate the complete Hospital C dataset."""
    records = [generate_hospital_c_patient(i + 1) for i in range(count)]
    return {
        "resource_type": "Bundle",
        "type": "collection",
        "facility": "Regional Health Network",
        "facility_id": "HOSP_C",
        "generated_at": datetime.now().strftime("%Y/%m/%d %H:%M"),
        "entry_count": len(records),
        "entry": records,
    }


def save_hospital_c_dataset(output_dir: str, count: int = 55) -> str:
    """Generate and save Hospital C dataset."""
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    data = generate_hospital_c_dataset(count)
    file_path = output_path / "regional_health_network_bundle.json"
    with open(file_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    return str(file_path)


if __name__ == "__main__":
    result = save_hospital_c_dataset("ingestion/datasets/output/hospital_c")
    print(f"Generated Hospital C dataset: {result}")
