"""
Hospital B — Metropolitan Medical Center — Dataset Generator.

Schema: Nested JSON with deep object hierarchy.
Date format: DD-Mon-YYYY (e.g. 15-Jan-2025).
Gender: Male / Female / Non-binary.
Uses full clinical terms (not abbreviated).
Medications as array of detailed prescription objects.
55 realistic synthetic patients.
"""

import json
import random
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

# ---------------------------------------------------------------------------
# Clinical Reference Data
# ---------------------------------------------------------------------------

FIRST_NAMES = [
    "Arjun", "Priya", "Rahul", "Meera", "Vikram", "Ananya", "Sanjay",
    "Kavya", "Rajesh", "Divya", "Arun", "Nisha", "Suresh", "Pooja",
    "Amit", "Ritu", "Deepak", "Shreya", "Varun", "Isha", "Kiran",
    "Neha", "Manoj", "Swathi", "Ravi", "Lakshmi", "Harish", "Gayathri",
]
LAST_NAMES = [
    "Sharma", "Patel", "Gupta", "Singh", "Kumar", "Reddy", "Nair",
    "Iyer", "Menon", "Rao", "Pillai", "Verma", "Joshi", "Mehta",
    "Shah", "Chopra", "Bhat", "Desai", "Kulkarni", "Kapoor",
]

DISEASES = [
    "Hypertension", "Type 2 Diabetes Mellitus", "Chronic Obstructive Pulmonary Disease",
    "Coronary Artery Disease", "Congestive Heart Failure", "Atrial Fibrillation",
    "Chronic Kidney Disease", "Gastroesophageal Reflux Disease",
    "Rheumatoid Arthritis", "Systemic Lupus Erythematosus",
    "Major Depressive Disorder", "Generalized Anxiety Disorder",
    "Osteoarthritis", "Hypothyroidism", "Hyperlipidemia",
    "Asthma", "Parkinson Disease", "Epilepsy",
    "Deep Vein Thrombosis", "Pulmonary Embolism",
    "Glioblastoma Multiforme", "Hepatocellular Carcinoma",
    "Non-Small Cell Lung Cancer", "Acute Myeloid Leukemia",
    "Chronic Lymphocytic Leukemia", "Colorectal Carcinoma",
    "Benign Prostatic Hyperplasia", "Urinary Tract Infection",
    "Community-Acquired Pneumonia", "Celiac Disease",
]

PRESCRIPTIONS = [
    {"drug_name": "Metformin Hydrochloride", "dose": "500 mg", "route": "Oral", "schedule": "Twice daily with meals"},
    {"drug_name": "Lisinopril", "dose": "10 mg", "route": "Oral", "schedule": "Once daily in the morning"},
    {"drug_name": "Atorvastatin Calcium", "dose": "40 mg", "route": "Oral", "schedule": "Once daily at bedtime"},
    {"drug_name": "Amlodipine Besylate", "dose": "5 mg", "route": "Oral", "schedule": "Once daily"},
    {"drug_name": "Omeprazole", "dose": "20 mg", "route": "Oral", "schedule": "Once daily before breakfast"},
    {"drug_name": "Losartan Potassium", "dose": "50 mg", "route": "Oral", "schedule": "Once daily"},
    {"drug_name": "Salbutamol Sulphate", "dose": "100 mcg/puff", "route": "Inhalation", "schedule": "As needed"},
    {"drug_name": "Gabapentin", "dose": "300 mg", "route": "Oral", "schedule": "Three times daily"},
    {"drug_name": "Sertraline Hydrochloride", "dose": "50 mg", "route": "Oral", "schedule": "Once daily in the morning"},
    {"drug_name": "Metoprolol Succinate", "dose": "25 mg", "route": "Oral", "schedule": "Twice daily"},
    {"drug_name": "Warfarin Sodium", "dose": "5 mg", "route": "Oral", "schedule": "Once daily as per INR"},
    {"drug_name": "Insulin Glargine", "dose": "20 units", "route": "Subcutaneous", "schedule": "Once daily at bedtime"},
    {"drug_name": "Furosemide", "dose": "40 mg", "route": "Oral", "schedule": "Once daily in the morning"},
    {"drug_name": "Prednisolone", "dose": "10 mg", "route": "Oral", "schedule": "Once daily with food"},
    {"drug_name": "Clopidogrel Bisulphate", "dose": "75 mg", "route": "Oral", "schedule": "Once daily"},
    {"drug_name": "Levothyroxine Sodium", "dose": "50 mcg", "route": "Oral", "schedule": "Once daily on empty stomach"},
    {"drug_name": "Rivaroxaban", "dose": "20 mg", "route": "Oral", "schedule": "Once daily with food"},
    {"drug_name": "Duloxetine", "dose": "60 mg", "route": "Oral", "schedule": "Once daily"},
    {"drug_name": "Tamsulosin Hydrochloride", "dose": "0.4 mg", "route": "Oral", "schedule": "Once daily after meals"},
    {"drug_name": "Pantoprazole Sodium", "dose": "40 mg", "route": "Oral", "schedule": "Once daily before breakfast"},
    {"drug_name": "Enoxaparin Sodium", "dose": "40 mg", "route": "Subcutaneous", "schedule": "Once daily"},
    {"drug_name": "Dexamethasone", "dose": "4 mg", "route": "Intravenous", "schedule": "Every 6 hours"},
]

PHYSICIANS_B = [
    {"name": "Dr. Sunil Mehta", "specialization": "Internal Medicine", "reg_no": "MMC-2345"},
    {"name": "Dr. Anjali Desai", "specialization": "Cardiology", "reg_no": "MMC-3456"},
    {"name": "Dr. Ramesh Iyer", "specialization": "Pulmonology", "reg_no": "MMC-4567"},
    {"name": "Dr. Priya Nair", "specialization": "Neurology", "reg_no": "MMC-5678"},
    {"name": "Dr. Vikash Singh", "specialization": "Oncology", "reg_no": "MMC-6789"},
    {"name": "Dr. Deepa Rao", "specialization": "Nephrology", "reg_no": "MMC-7890"},
    {"name": "Dr. Ashok Pillai", "specialization": "Gastroenterology", "reg_no": "MMC-8901"},
    {"name": "Dr. Geeta Sharma", "specialization": "Endocrinology", "reg_no": "MMC-9012"},
]

OBSERVATIONS_TEMPLATES = [
    "Patient appears well-nourished and in no acute distress.",
    "Patient is alert and oriented to time, place, and person.",
    "Mild pallor noted. No icterus or cyanosis.",
    "Bilateral pedal edema present, grade II.",
    "Jugular venous pressure elevated.",
    "Breath sounds diminished at bilateral lung bases.",
    "Expiratory wheezes heard on auscultation.",
    "Heart sounds normal, S1 S2 heard, no murmurs.",
    "Systolic murmur grade III/VI at apex.",
    "Abdomen soft, non-tender, no organomegaly.",
    "Hepatomegaly noted, liver palpable 3 cm below costal margin.",
    "Neurological examination within normal limits.",
    "Reduced power in bilateral lower limbs (4/5).",
    "Fine tremor noted in both hands.",
    "Skin rash over extensor surfaces of both forearms.",
]

ALLERGIES_B = [
    {"allergen": "Penicillin", "reaction": "Urticaria", "severity": "Moderate"},
    {"allergen": "Sulfonamides", "reaction": "Rash", "severity": "Mild"},
    {"allergen": "Aspirin", "reaction": "Bronchospasm", "severity": "Severe"},
    {"allergen": "Iodinated Contrast", "reaction": "Anaphylaxis", "severity": "Severe"},
    {"allergen": "Latex", "reaction": "Contact Dermatitis", "severity": "Mild"},
    {"allergen": "Shellfish", "reaction": "Angioedema", "severity": "Moderate"},
    {"allergen": "Peanuts", "reaction": "Anaphylaxis", "severity": "Severe"},
    {"allergen": "Codeine", "reaction": "Nausea and Vomiting", "severity": "Mild"},
    {"allergen": "NSAID", "reaction": "Gastric Irritation", "severity": "Moderate"},
    {"allergen": "No Known Allergies", "reaction": "N/A", "severity": "N/A"},
]

SYMPTOMS_B = [
    "Chest pain radiating to left arm", "Progressive shortness of breath",
    "Persistent headache for 3 days", "Dizziness and lightheadedness",
    "Nausea and vomiting since morning", "Severe abdominal pain",
    "Chronic fatigue and malaise", "Unintentional weight loss of 5 kg",
    "Lower extremity swelling", "Palpitations at rest",
    "Episode of syncope", "Difficulty breathing on exertion",
    "Joint pain and morning stiffness", "Lower back pain for 2 weeks",
    "Burning micturition", "Blood in urine",
]

INSURANCE_PROVIDERS = [
    "Star Health Insurance", "ICICI Lombard", "Max Bupa", "HDFC ERGO",
    "National Insurance", "New India Assurance", "Bajaj Allianz",
]


def _random_date_b(start_year: int = 2023, end_year: int = 2025) -> str:
    """Generate date in DD-Mon-YYYY format (Hospital B's format)."""
    start = datetime(start_year, 1, 1)
    end = datetime(end_year, 12, 31)
    delta = (end - start).days
    d = start + timedelta(days=random.randint(0, delta))
    return d.strftime("%d-%b-%Y")


def _random_dob_b(min_age: int = 18, max_age: int = 85) -> str:
    """Generate DOB in DD-Mon-YYYY."""
    age = random.randint(min_age, max_age)
    year = datetime.now().year - age
    month = random.randint(1, 12)
    day = random.randint(1, 28)
    return datetime(year, month, day).strftime("%d-%b-%Y")


def generate_hospital_b_patient(index: int) -> Dict[str, Any]:
    """Generate a single Hospital B patient record (nested JSON)."""
    gender = random.choice(["Male", "Female", "Non-binary"])
    first = random.choice(FIRST_NAMES)
    last = random.choice(LAST_NAMES)
    dob = _random_dob_b()

    # Primary + secondary diseases
    primary = random.choice(DISEASES)
    diseases = [primary]
    if random.random() > 0.35:
        secondary = random.choice([d for d in DISEASES if d != primary])
        diseases.append(secondary)
    if random.random() > 0.7:
        tertiary = random.choice([d for d in DISEASES if d not in diseases])
        diseases.append(tertiary)

    physician = random.choice(PHYSICIANS_B)
    num_prescriptions = random.randint(1, 5)

    # Build nested record
    record: Dict[str, Any] = {
        "patient_info": {
            "medical_record_number": f"MMC-{20000 + index:06d}",
            "full_name": f"{first} {last}",
            "date_of_birth": dob,
            "gender": gender,
            "blood_group": random.choice(["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"]),
            "contact_details": {
                "mobile": f"+91-{random.randint(70000, 99999)}{random.randint(10000, 99999)}",
                "email": f"{first.lower()}.{last.lower()}@email.com" if random.random() > 0.3 else None,
                "emergency_contact": {
                    "name": f"{random.choice(FIRST_NAMES)} {last}",
                    "relationship": random.choice(["Spouse", "Parent", "Sibling", "Child"]),
                    "phone": f"+91-{random.randint(70000, 99999)}{random.randint(10000, 99999)}",
                },
            },
            "address": {
                "line1": f"{random.randint(1, 500)}, {random.choice(['MG Road', 'Brigade Road', 'Park Street', 'Nehru Place', 'Connaught Place'])}",
                "city": random.choice(["Mumbai", "Delhi", "Bangalore", "Chennai", "Hyderabad", "Pune", "Kolkata"]),
                "state": random.choice(["Maharashtra", "Karnataka", "Tamil Nadu", "Delhi", "Telangana"]),
                "pincode": str(random.randint(100000, 999999)),
            },
        },
        "clinical": {
            "disease": diseases,
            "presenting_complaints": random.sample(SYMPTOMS_B, random.randint(1, 3)),
            "physician": physician,
            "prescription": random.sample(PRESCRIPTIONS, min(num_prescriptions, len(PRESCRIPTIONS))),
            "observations": random.sample(OBSERVATIONS_TEMPLATES, random.randint(2, 4)),
        },
        "encounter_history": [],
    }

    # Encounter history
    num_encounters = random.randint(1, 4)
    for enc_i in range(num_encounters):
        encounter = {
            "encounter_id": f"ENC-{index:04d}-{enc_i + 1:02d}",
            "date": _random_date_b(2024, 2025),
            "type": random.choice(["Outpatient Consultation", "Inpatient Admission", "Emergency Visit", "Day Care"]),
            "department": physician["specialization"],
            "consulting_doctor": physician["name"],
            "chief_complaint": random.choice(SYMPTOMS_B),
            "outcome": random.choice(["Discharged", "Admitted", "Referred", "Follow-up advised", "Under observation"]),
        }
        record["encounter_history"].append(encounter)

    # Allergies (sometimes a nested object, sometimes missing)
    if random.random() > 0.15:
        record["clinical"]["known_allergies"] = random.sample(
            ALLERGIES_B, random.randint(1, 3)
        )

    # Insurance (Hospital B tracks this)
    if random.random() > 0.3:
        record["insurance"] = {
            "provider": random.choice(INSURANCE_PROVIDERS),
            "policy_number": f"POL-{random.randint(100000, 999999)}",
            "valid_until": _random_date_b(2025, 2027),
        }

    # Lab investigations (nested under clinical)
    if random.random() > 0.2:
        investigations = []
        num_inv = random.randint(1, 3)
        for _ in range(num_inv):
            inv = {
                "investigation_name": random.choice([
                    "Complete Blood Count", "Liver Function Test",
                    "Renal Function Test", "Glycated Haemoglobin",
                    "Lipid Profile", "Thyroid Function Test",
                    "Serum Electrolytes", "Chest X-Ray", "ECG",
                    "CT Brain", "MRI Spine", "Echocardiography",
                ]),
                "date_performed": _random_date_b(2024, 2025),
                "result_summary": random.choice([
                    "Within normal limits",
                    "Mildly elevated values noted",
                    "Significantly abnormal — requires follow-up",
                    "Borderline values — repeat after 3 months",
                    "Critical values — immediate attention required",
                ]),
            }
            investigations.append(inv)
        record["clinical"]["investigations"] = investigations

    # Vital signs (nested under clinical)
    if random.random() > 0.25:
        record["clinical"]["vital_signs"] = {
            "blood_pressure": f"{random.randint(100, 180)}/{random.randint(60, 100)} mmHg",
            "pulse_rate": f"{random.randint(55, 120)} bpm",
            "temperature": f"{random.uniform(36.0, 39.5):.1f} °C",
            "respiratory_rate": f"{random.randint(12, 28)} /min",
            "spo2": f"{random.randint(88, 100)}%",
            "weight": f"{random.randint(40, 120)} kg",
            "height": f"{random.randint(140, 195)} cm",
        }

    return record


def generate_hospital_b_dataset(count: int = 55) -> Dict[str, Any]:
    """Generate the complete Hospital B dataset."""
    records = [generate_hospital_b_patient(i + 1) for i in range(count)]
    return {
        "facility_name": "Metropolitan Medical Center",
        "facility_code": "HOSP_B",
        "export_timestamp": datetime.now().strftime("%d-%b-%Y %H:%M:%S"),
        "total_records": len(records),
        "patient_records": records,
    }


def save_hospital_b_dataset(output_dir: str, count: int = 55) -> str:
    """Generate and save Hospital B dataset."""
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    data = generate_hospital_b_dataset(count)
    file_path = output_path / "metropolitan_medical_center_export.json"
    with open(file_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    return str(file_path)


if __name__ == "__main__":
    result = save_hospital_b_dataset("ingestion/datasets/output/hospital_b")
    print(f"Generated Hospital B dataset: {result}")
