"""
Hospital A — City General Hospital — Dataset Generator.

Schema: Flat JSON.
Date format: MM/DD/YYYY.
Gender: M / F / O.
Uses medical abbreviations (GBM, HTN, DM2, COPD, CHF, etc.).
Medications as semicolon-separated strings.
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

FIRST_NAMES_M = [
    "James", "Robert", "Michael", "William", "David", "Richard", "Joseph",
    "Thomas", "Charles", "Christopher", "Daniel", "Matthew", "Anthony",
    "Mark", "Steven", "Andrew", "Paul", "Joshua", "Kenneth", "Kevin",
    "Brian", "George", "Timothy", "Ronald", "Edward",
]
FIRST_NAMES_F = [
    "Mary", "Patricia", "Jennifer", "Linda", "Barbara", "Elizabeth",
    "Susan", "Jessica", "Sarah", "Karen", "Lisa", "Nancy", "Betty",
    "Margaret", "Sandra", "Ashley", "Dorothy", "Kimberly", "Emily",
    "Donna", "Michelle", "Carol", "Amanda", "Melissa", "Deborah",
]
LAST_NAMES = [
    "Smith", "Johnson", "Williams", "Brown", "Jones", "Garcia", "Miller",
    "Davis", "Rodriguez", "Martinez", "Hernandez", "Lopez", "Gonzalez",
    "Wilson", "Anderson", "Thomas", "Taylor", "Moore", "Jackson", "Martin",
    "Lee", "Perez", "Thompson", "White", "Harris",
]

# Abbreviations used by Hospital A (deliberately abbreviated)
DIAGNOSES_ABBREV = [
    "GBM", "HTN", "DM2", "COPD", "CHF", "CKD Stage III", "AFib",
    "DVT", "PE", "MI", "CAD", "TIA", "CVA", "GERD", "OA",
    "RA", "SLE", "MS", "PD", "ALS", "IPF", "HLD",
    "BPH", "UTI", "MRSA", "C.diff", "Sz disorder", "MDD",
    "GAD", "PTSD", "Bipolar I", "Schizophrenia", "Pancreatitis",
    "Cirrhosis", "HCC", "CRC", "NSCLC", "SCLC", "AML", "CLL",
]

MEDICATIONS_ABBREV = [
    "Metformin 500mg BID", "Lisinopril 10mg QD", "Atorvastatin 40mg QHS",
    "Amlodipine 5mg QD", "Omeprazole 20mg QD", "Losartan 50mg QD",
    "Albuterol 2puffs PRN", "Gabapentin 300mg TID", "HCTZ 25mg QD",
    "Sertraline 50mg QD", "Metoprolol 25mg BID", "Warfarin 5mg QD",
    "Insulin Glargine 20u QHS", "Furosemide 40mg QD", "Prednisone 10mg QD",
    "Azithromycin 250mg QD x5d", "Clopidogrel 75mg QD", "Aspirin 81mg QD",
    "Pantoprazole 40mg QD", "Duloxetine 60mg QD", "Tamsulosin 0.4mg QD",
    "Levothyroxine 50mcg QD", "Rivaroxaban 20mg QD", "Eliquis 5mg BID",
]

DEPARTMENTS = [
    "Internal Medicine", "Cardiology", "Pulmonology", "Neurology",
    "Oncology", "Nephrology", "Gastroenterology", "Endocrinology",
    "Rheumatology", "Psychiatry", "Orthopedics", "General Surgery",
    "Emergency Medicine", "ICU",
]

PHYSICIANS = [
    "Dr. R. Patel", "Dr. S. Kim", "Dr. A. Nguyen", "Dr. M. O'Brien",
    "Dr. J. Ramirez", "Dr. K. Nakamura", "Dr. L. Johansson",
    "Dr. P. Chakraborty", "Dr. T. Williams", "Dr. C. DeSilva",
]

LAB_TESTS = [
    ("CBC", "WBC 7.2, RBC 4.5, Hgb 13.2, Plt 250"),
    ("BMP", "Na 140, K 4.1, Cl 102, CO2 24, BUN 18, Cr 1.0, Glu 110"),
    ("HbA1c", None),  # Will generate a realistic value
    ("Lipid Panel", None),
    ("LFTs", "AST 25, ALT 30, ALP 70, T.Bili 0.8"),
    ("TSH", None),
    ("Urinalysis", "pH 6.0, SG 1.020, Protein neg, Glucose neg"),
    ("PT/INR", None),
    ("BNP", None),
    ("Troponin", None),
    ("CRP", None),
    ("ESR", None),
    ("Ferritin", None),
    ("Vitamin D", None),
    ("PSA", None),
]

DOCTOR_NOTE_TEMPLATES = [
    "Pt presents with c/o {symptom}. Vitals stable. {finding}. Plan: {plan}.",
    "F/U visit for {condition}. {assessment}. Continue current meds. RTC {weeks}w.",
    "New dx {condition}. Started on {med}. Educated pt re: compliance. Labs ordered.",
    "Pt admitted w/ acute {symptom}. {finding}. Consult {dept} for eval.",
    "Routine check. {condition} well-controlled. {assessment}. No changes to regimen.",
    "Pt reports worsening {symptom} x {days}d. Exam shows {finding}. Adjusting {med}.",
    "Post-op day {days}. Wound healing well. No signs of infection. Cont. ABx.",
    "Discharge summary: Admitted for {condition}. Treated w/ {med}. Stable for d/c.",
]

SYMPTOMS = [
    "chest pain", "SOB", "HA", "dizziness", "N/V", "abd pain",
    "fatigue", "wt loss", "edema", "palpitations", "syncope",
    "dyspnea on exertion", "orthopnea", "hemoptysis", "joint pain",
    "back pain", "numbness/tingling", "blurred vision", "polyuria",
    "polydipsia", "hematuria", "dysuria", "constipation", "diarrhea",
]

FINDINGS = [
    "Lungs CTA bilaterally", "S1S2 regular, no murmurs", "Abd soft, NT/ND",
    "Bilateral LE edema 2+", "JVD noted", "Crackles at bases",
    "Wheezing noted on auscultation", "Neuro exam grossly intact",
    "Tenderness at RUQ", "Guarding present", "Skin warm and dry",
]

PLANS = [
    "Cont. current regimen", "Start new med; recheck in 2w",
    "Refer to specialist", "Order imaging", "Admit for observation",
    "Adjust dose and monitor", "D/C home w/ f/u in 1w",
]

ALLERGIES = [
    "PCN", "Sulfa", "NKDA", "ASA", "Codeine", "Morphine", "Latex",
    "Iodine contrast", "Shellfish", "Peanuts", "Amoxicillin",
    "Ciprofloxacin", "NSAIDs", "ACE inhibitors", "Erythromycin",
]

CITIES = [
    "Springfield", "Riverside", "Georgetown", "Fairview", "Madison",
    "Clinton", "Franklin", "Chester", "Arlington", "Burlington",
]


def _random_date(start_year: int = 2023, end_year: int = 2025) -> str:
    """Generate random date in MM/DD/YYYY format (Hospital A's format)."""
    start = datetime(start_year, 1, 1)
    end = datetime(end_year, 12, 31)
    delta = (end - start).days
    d = start + timedelta(days=random.randint(0, delta))
    return d.strftime("%m/%d/%Y")


def _random_dob(min_age: int = 18, max_age: int = 90) -> str:
    """Generate DOB in MM/DD/YYYY with age between bounds."""
    age = random.randint(min_age, max_age)
    year = datetime.now().year - age
    month = random.randint(1, 12)
    day = random.randint(1, 28)
    return f"{month:02d}/{day:02d}/{year}"


def _generate_lab_value(test_name: str) -> str:
    """Generate a realistic lab value string."""
    if test_name == "HbA1c":
        return f"{random.uniform(4.5, 12.0):.1f}%"
    elif test_name == "Lipid Panel":
        tc = random.randint(150, 300)
        ldl = random.randint(70, 200)
        hdl = random.randint(30, 80)
        tg = random.randint(50, 400)
        return f"TC {tc}, LDL {ldl}, HDL {hdl}, TG {tg}"
    elif test_name == "TSH":
        return f"{random.uniform(0.3, 8.0):.2f} mIU/L"
    elif test_name == "PT/INR":
        return f"PT {random.uniform(10, 18):.1f}s, INR {random.uniform(0.9, 4.0):.1f}"
    elif test_name == "BNP":
        return f"{random.randint(10, 2000)} pg/mL"
    elif test_name == "Troponin":
        return f"{random.uniform(0.01, 5.0):.2f} ng/mL"
    elif test_name == "CRP":
        return f"{random.uniform(0.1, 15.0):.1f} mg/L"
    elif test_name == "ESR":
        return f"{random.randint(2, 80)} mm/hr"
    elif test_name == "Ferritin":
        return f"{random.randint(10, 500)} ng/mL"
    elif test_name == "Vitamin D":
        return f"{random.randint(8, 60)} ng/mL"
    elif test_name == "PSA":
        return f"{random.uniform(0.5, 15.0):.1f} ng/mL"
    return "See report"


def _generate_doctor_note(condition: str) -> str:
    """Generate a realistic abbreviated doctor note."""
    template = random.choice(DOCTOR_NOTE_TEMPLATES)
    return template.format(
        symptom=random.choice(SYMPTOMS),
        condition=condition,
        finding=random.choice(FINDINGS),
        plan=random.choice(PLANS),
        assessment=random.choice(FINDINGS),
        med=random.choice(MEDICATIONS_ABBREV).split(" ")[0],
        dept=random.choice(DEPARTMENTS),
        weeks=random.randint(1, 8),
        days=random.randint(1, 14),
    )


def generate_hospital_a_patient(index: int) -> Dict[str, Any]:
    """Generate a single Hospital A patient record (flat JSON)."""
    sex = random.choice(["M", "F"])
    if sex == "M":
        first = random.choice(FIRST_NAMES_M)
    else:
        first = random.choice(FIRST_NAMES_F)
    last = random.choice(LAST_NAMES)

    # Primary diagnosis + possible secondary
    primary_dx = random.choice(DIAGNOSES_ABBREV)
    diagnoses = [primary_dx]
    if random.random() > 0.4:
        secondary = random.choice([d for d in DIAGNOSES_ABBREV if d != primary_dx])
        diagnoses.append(secondary)

    # Medications as semicolon-separated string (Hospital A's format)
    num_meds = random.randint(1, 5)
    meds_str = "; ".join(random.sample(MEDICATIONS_ABBREV, min(num_meds, len(MEDICATIONS_ABBREV))))

    # Labs
    num_labs = random.randint(1, 4)
    lab_samples = random.sample(LAB_TESTS, min(num_labs, len(LAB_TESTS)))
    labs = []
    for test_name, default_val in lab_samples:
        val = default_val if default_val else _generate_lab_value(test_name)
        labs.append({
            "test": test_name,
            "result": val,
            "dt": _random_date(2024, 2025),
        })

    # Build the flat record
    record: Dict[str, Any] = {
        "mrn": f"CG-{10000 + index:06d}",
        "patient_name": f"{last}, {first}",
        "dob": _random_dob(),
        "sex": sex,
        "diagnosis": "; ".join(diagnoses),
        "medications": meds_str,
        "attending_physician": random.choice(PHYSICIANS),
        "dept": random.choice(DEPARTMENTS),
        "doctor_notes": _generate_doctor_note(primary_dx),
        "labs": labs,
        "admit_dt": _random_date(2024, 2025),
    }

    # Discharge date (sometimes missing — simulates current inpatients)
    if random.random() > 0.25:
        record["discharge_dt"] = _random_date(2025, 2025)
    else:
        record["discharge_dt"] = None

    # Allergies (sometimes missing)
    if random.random() > 0.2:
        record["allergies"] = "; ".join(random.sample(ALLERGIES, random.randint(1, 3)))
    # else: field is absent — simulating missing optional fields

    # Vitals (sometimes present)
    if random.random() > 0.3:
        record["vitals"] = (
            f"BP {random.randint(100, 180)}/{random.randint(60, 100)}, "
            f"HR {random.randint(55, 120)}, "
            f"T {random.uniform(97.0, 103.0):.1f}F, "
            f"RR {random.randint(12, 28)}, "
            f"SpO2 {random.randint(88, 100)}%"
        )

    # Contact info (sometimes missing)
    if random.random() > 0.15:
        record["phone"] = f"({random.randint(200,999)}) {random.randint(200,999)}-{random.randint(1000,9999)}"

    # Address (sometimes missing)
    if random.random() > 0.2:
        record["addr"] = f"{random.randint(100, 9999)} {random.choice(['Main St', 'Oak Ave', 'Elm Blvd', 'Pine Ln', 'Maple Dr'])}, {random.choice(CITIES)}"

    return record


def generate_hospital_a_dataset(count: int = 55) -> Dict[str, Any]:
    """Generate the complete Hospital A dataset."""
    records = [generate_hospital_a_patient(i + 1) for i in range(count)]
    return {
        "hospital_source": "City General Hospital",
        "hospital_code": "HOSP_A",
        "export_date": datetime.now().strftime("%m/%d/%Y"),
        "record_count": len(records),
        "records": records,
    }


def save_hospital_a_dataset(output_dir: str, count: int = 55) -> str:
    """Generate and save Hospital A dataset."""
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    data = generate_hospital_a_dataset(count)
    file_path = output_path / "city_general_hospital_export.json"
    with open(file_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    return str(file_path)


if __name__ == "__main__":
    result = save_hospital_a_dataset("ingestion/datasets/output/hospital_a")
    print(f"Generated Hospital A dataset: {result}")
