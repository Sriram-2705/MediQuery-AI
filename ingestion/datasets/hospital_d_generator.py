"""
Hospital D — University Teaching Hospital — Dataset Generator.

Schema: Highly nested with German-influenced terminology.
Date format: DD.MM.YYYY.
Gender: "maennlich" / "weiblich" / "divers" (German terms).
Contains radiology, pathology, pharmacy sub-structures.
Deeply nested admission/discharge/progress notes hierarchy.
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

FIRST_NAMES_M = [
    "Hans", "Friedrich", "Karl", "Wolfgang", "Klaus", "Helmut", "Dieter",
    "Werner", "Heinrich", "Stefan", "Markus", "Thomas", "Andreas",
    "Juergen", "Rainer", "Bernd", "Uwe", "Peter",
]
FIRST_NAMES_F = [
    "Ingrid", "Helga", "Ursula", "Brigitte", "Renate", "Monika",
    "Erika", "Gertrude", "Sabine", "Petra", "Claudia", "Martina",
    "Stefanie", "Katrin", "Susanne", "Andrea", "Birgit", "Gisela",
]
LAST_NAMES = [
    "Mueller", "Schmidt", "Schneider", "Fischer", "Weber", "Meyer",
    "Wagner", "Becker", "Schulz", "Hoffmann", "Schaefer", "Koch",
    "Bauer", "Richter", "Klein", "Wolf", "Schroeder", "Neumann",
    "Schwarz", "Zimmermann",
]

# Diagnoses — mix of German clinical terms and standard
DIAGNOSES_D = [
    "Glioblastoma multiforme (WHO Grad IV)",
    "Arterielle Hypertonie",
    "Diabetes mellitus Typ 2",
    "Chronisch obstruktive Lungenerkrankung",
    "Koronare Herzkrankheit",
    "Herzinsuffizienz NYHA III",
    "Vorhofflimmern",
    "Chronische Niereninsuffizienz Stadium III",
    "Gastroösophageale Refluxkrankheit",
    "Rheumatoide Arthritis",
    "Systemischer Lupus erythematodes",
    "Rezidivierende depressive Störung",
    "Generalisierte Angststörung",
    "Gonarthrose beidseits",
    "Hypothyreose",
    "Hyperlipidämie",
    "Bronchialasthma",
    "Morbus Parkinson",
    "Epilepsie",
    "Tiefe Beinvenenthrombose",
    "Lungenembolie",
    "Hepatozelluläres Karzinom",
    "Nicht-kleinzelliges Bronchialkarzinom",
    "Akute myeloische Leukämie",
    "Kolorektales Karzinom",
    "Benigne Prostatahyperplasie",
    "Harnwegsinfektion",
    "Ambulant erworbene Pneumonie",
    "Pankreatitis",
    "Leberzirrhose Child-Pugh B",
]

DEPARTMENTS_D = [
    "Innere Medizin", "Kardiologie", "Pneumologie", "Neurologie",
    "Onkologie", "Nephrologie", "Gastroenterologie", "Endokrinologie",
    "Rheumatologie", "Psychiatrie", "Orthopädie", "Allgemeinchirurgie",
    "Notaufnahme", "Intensivstation", "Radiologie", "Neurochirurgie",
]

PHYSICIANS_D = [
    {"name": "Prof. Dr. med. Hans Mueller", "title": "Chefarzt", "dept": "Innere Medizin"},
    {"name": "PD Dr. med. Sabine Schmidt", "title": "Oberärztin", "dept": "Kardiologie"},
    {"name": "Dr. med. Karl Fischer", "title": "Facharzt", "dept": "Pneumologie"},
    {"name": "Prof. Dr. med. Monika Weber", "title": "Chefärztin", "dept": "Neurologie"},
    {"name": "Dr. med. Stefan Meyer", "title": "Assistenzarzt", "dept": "Onkologie"},
    {"name": "Dr. med. Claudia Wagner", "title": "Fachärztin", "dept": "Nephrologie"},
    {"name": "PD Dr. med. Andreas Becker", "title": "Oberarzt", "dept": "Gastroenterologie"},
    {"name": "Dr. med. Petra Hoffmann", "title": "Fachärztin", "dept": "Endokrinologie"},
    {"name": "Prof. Dr. med. Wolfgang Richter", "title": "Chefarzt", "dept": "Neurochirurgie"},
    {"name": "Dr. med. Martina Klein", "title": "Fachärztin", "dept": "Radiologie"},
]

RADIOLOGY_TYPES = [
    "Röntgen Thorax p.a.", "CT Schädel nativ", "CT Thorax mit KM",
    "CT Abdomen mit KM", "MRT Schädel mit KM", "MRT Wirbelsäule",
    "MRT Knie links", "Sonographie Abdomen", "Echokardiographie",
    "Doppler-Sonographie Halsgefäße", "PET-CT Ganzkörper",
    "Mammographie beidseits", "Angiographie",
]

RADIOLOGY_FINDINGS = [
    "Kein pathologischer Befund. Regelrechte Darstellung.",
    "Verdichtung im rechten Unterlappen, vereinbar mit pneumonischem Infiltrat.",
    "Raumforderung im linken Frontallappen, ca. 3,5 cm, ring-enhancend. DD: Glioblastom.",
    "Leichte Kardiomegalie. Kein Pleuraerguss.",
    "Degenerative Veränderungen der LWS. Bandscheibenprotrusion L4/L5.",
    "Hepatomegalie mit multiplen hypodensen Läsionen. DD: Metastasen.",
    "Unauffälliger Befund. Keine pathologischen Auffälligkeiten.",
    "Thrombus in der linken V. femoralis superficialis.",
    "Bilaterale Lungenembolie. Saddle-Embolus der Pulmonalarterien.",
    "Normale Ejektionsfraktion (EF 60%). Keine Wandbewegungsstörungen.",
]

PROGRESS_NOTE_TEMPLATES = [
    "Pat. klinisch stabil. {vitals}. Therapie wird fortgesetzt. Nächste Visite morgen.",
    "Zustand gebessert unter laufender Therapie. {finding}. Laborwerte rückläufig.",
    "Fieber seit gestern Abend ({temp}°C). Blutkulturen abgenommen. Empirische ABx gestartet.",
    "Aufnahme wegen {reason}. Diagnostik eingeleitet. {plan}.",
    "Postoperativer Tag {day}. Wundheilung regelrecht. Drainagen entfernt.",
    "Entlassfähig. Medikation angepasst. Wiedervorstellung in {weeks} Wochen.",
    "Verschlechterung des Allgemeinzustandes. {finding}. Intensivüberwachung eingeleitet.",
    "Palliative Situation besprochen. Patientenverfügung vorliegend. Comfort care eingeleitet.",
]

PHARMACY_ORDERS = [
    {"wirkstoff": "Metformin", "staerke": "500 mg", "darreichung": "Filmtablette", "dosierung": "1-0-1", "verabreichung": "p.o."},
    {"wirkstoff": "Ramipril", "staerke": "5 mg", "darreichung": "Tablette", "dosierung": "1-0-0", "verabreichung": "p.o."},
    {"wirkstoff": "Atorvastatin", "staerke": "40 mg", "darreichung": "Filmtablette", "dosierung": "0-0-1", "verabreichung": "p.o."},
    {"wirkstoff": "Amlodipin", "staerke": "5 mg", "darreichung": "Tablette", "dosierung": "1-0-0", "verabreichung": "p.o."},
    {"wirkstoff": "Pantoprazol", "staerke": "40 mg", "darreichung": "Tablette", "dosierung": "1-0-0", "verabreichung": "p.o."},
    {"wirkstoff": "Bisoprolol", "staerke": "5 mg", "darreichung": "Tablette", "dosierung": "1-0-0", "verabreichung": "p.o."},
    {"wirkstoff": "Torasemid", "staerke": "10 mg", "darreichung": "Tablette", "dosierung": "1-0-0", "verabreichung": "p.o."},
    {"wirkstoff": "Prednisolon", "staerke": "20 mg", "darreichung": "Tablette", "dosierung": "1-0-0", "verabreichung": "p.o."},
    {"wirkstoff": "Enoxaparin", "staerke": "40 mg", "darreichung": "Fertigspritze", "dosierung": "0-0-1", "verabreichung": "s.c."},
    {"wirkstoff": "Morphin", "staerke": "10 mg", "darreichung": "Retardtablette", "dosierung": "1-0-1", "verabreichung": "p.o."},
    {"wirkstoff": "Insulin glargin", "staerke": "100 E/ml", "darreichung": "Injektionslösung", "dosierung": "0-0-20 IE", "verabreichung": "s.c."},
    {"wirkstoff": "L-Thyroxin", "staerke": "75 mcg", "darreichung": "Tablette", "dosierung": "1-0-0", "verabreichung": "p.o."},
    {"wirkstoff": "Rivaroxaban", "staerke": "20 mg", "darreichung": "Filmtablette", "dosierung": "1-0-0", "verabreichung": "p.o."},
    {"wirkstoff": "Duloxetin", "staerke": "60 mg", "darreichung": "Kapsel", "dosierung": "1-0-0", "verabreichung": "p.o."},
    {"wirkstoff": "Temozolomid", "staerke": "250 mg", "darreichung": "Kapsel", "dosierung": "nach Schema", "verabreichung": "p.o."},
    {"wirkstoff": "Dexamethason", "staerke": "4 mg", "darreichung": "Tablette", "dosierung": "1-1-1-1", "verabreichung": "p.o."},
    {"wirkstoff": "Levetiracetam", "staerke": "500 mg", "darreichung": "Filmtablette", "dosierung": "1-0-1", "verabreichung": "p.o."},
    {"wirkstoff": "Heparin", "staerke": "5000 IE", "darreichung": "Injektionslösung", "dosierung": "alle 8h", "verabreichung": "i.v."},
]

ALLERGIES_D = [
    "Penicillin-Allergie (Exanthem)", "Sulfonamid-Unverträglichkeit",
    "Kontrastmittel-Allergie (Jod)", "ASS-Intoleranz",
    "Latex-Allergie", "Keine bekannten Allergien (NKA)",
    "Codein-Unverträglichkeit", "NSAR-Unverträglichkeit",
    "Metamizol-Allergie", "Cephalosporin-Kreuzallergie",
]


def _random_date_d(start_year: int = 2023, end_year: int = 2025) -> str:
    """Generate date in DD.MM.YYYY format (Hospital D's format)."""
    start = datetime(start_year, 1, 1)
    end = datetime(end_year, 12, 31)
    delta = (end - start).days
    d = start + timedelta(days=random.randint(0, delta))
    return d.strftime("%d.%m.%Y")


def _random_dob_d(min_age: int = 20, max_age: int = 92) -> str:
    """Generate DOB in DD.MM.YYYY."""
    age = random.randint(min_age, max_age)
    year = datetime.now().year - age
    month = random.randint(1, 12)
    day = random.randint(1, 28)
    return f"{day:02d}.{month:02d}.{year}"


def _generate_progress_note(diagnosis: str) -> str:
    """Generate a German-style clinical progress note."""
    template = random.choice(PROGRESS_NOTE_TEMPLATES)
    return template.format(
        vitals=f"RR {random.randint(100,180)}/{random.randint(60,100)}, HF {random.randint(55,120)}, Temp {random.uniform(36.0,39.5):.1f}°C",
        finding=random.choice(RADIOLOGY_FINDINGS[:4]),
        temp=f"{random.uniform(37.5, 39.5):.1f}",
        reason=diagnosis,
        plan=random.choice(["Bildgebung angeordnet", "Konsil angefordert", "Medikation angepasst", "Chirurgische Versorgung geplant"]),
        day=random.randint(1, 10),
        weeks=random.randint(2, 8),
    )


def generate_hospital_d_patient(index: int) -> Dict[str, Any]:
    """Generate a single Hospital D patient record (highly nested)."""
    geschlecht = random.choice(["maennlich", "weiblich", "divers"])
    if geschlecht == "maennlich":
        first = random.choice(FIRST_NAMES_M)
    elif geschlecht == "weiblich":
        first = random.choice(FIRST_NAMES_F)
    else:
        first = random.choice(FIRST_NAMES_M + FIRST_NAMES_F)
    last = random.choice(LAST_NAMES)
    dob = _random_dob_d()

    # Diagnoses
    primary_dx = random.choice(DIAGNOSES_D)
    diagnosen = [{"diagnose": primary_dx, "typ": "Hauptdiagnose", "icd_code": f"G{random.randint(10,99)}.{random.randint(0,9)}"}]
    if random.random() > 0.3:
        secondary = random.choice([d for d in DIAGNOSES_D if d != primary_dx])
        diagnosen.append({"diagnose": secondary, "typ": "Nebendiagnose", "icd_code": f"I{random.randint(10,99)}.{random.randint(0,9)}"})
    if random.random() > 0.6:
        tertiary = random.choice([d for d in DIAGNOSES_D if d not in [dx["diagnose"] for dx in diagnosen]])
        diagnosen.append({"diagnose": tertiary, "typ": "Nebendiagnose", "icd_code": f"E{random.randint(10,99)}.{random.randint(0,9)}"})

    physician = random.choice(PHYSICIANS_D)
    dept = random.choice(DEPARTMENTS_D)

    # Patient demographics
    patient_demographics = {
        "patienten_id": f"UTH-{40000 + index:06d}",
        "nachname": last,
        "vorname": first,
        "geburtsdatum": dob,
        "geschlecht": geschlecht,
        "blutgruppe": random.choice(["A+", "A-", "B+", "B-", "AB+", "AB-", "0+", "0-"]),
        "versicherungsnummer": f"VN-{random.randint(100000000, 999999999)}",
        "kontakt": {
            "telefon": f"+49-{random.randint(100, 999)}-{random.randint(1000000, 9999999)}",
            "email": f"{first.lower()}.{last.lower()}@uni-klinik.de" if random.random() > 0.3 else None,
        },
        "anschrift": {
            "strasse": f"{random.choice(['Hauptstr.', 'Bahnhofstr.', 'Gartenstr.', 'Berliner Str.', 'Schillerstr.'])} {random.randint(1, 200)}",
            "plz": f"{random.randint(10000, 99999)}",
            "ort": random.choice(["Berlin", "München", "Hamburg", "Frankfurt", "Köln", "Dresden", "Leipzig", "Stuttgart", "Heidelberg"]),
        },
    }

    # Allergies
    if random.random() > 0.15:
        patient_demographics["allergien"] = random.sample(ALLERGIES_D, random.randint(1, 3))

    # Admission
    admission = {
        "aufnahme_id": f"UTH-ADM-{index:04d}",
        "aufnahmedatum": _random_date_d(2024, 2025),
        "aufnahmeart": random.choice(["Notfall", "Elektiv", "Verlegung"]),
        "station": f"Station {random.choice(['A', 'B', 'C', 'D', 'E'])}{random.randint(1, 5)}",
        "ward": dept,
        "aufnahmediagnose": primary_dx,
        "einweisender_arzt": f"Dr. med. {random.choice(FIRST_NAMES_M)} {random.choice(LAST_NAMES)}",
        "diagnosen": diagnosen,
    }

    # Discharge (sometimes missing — patient still admitted)
    discharge: Optional[Dict] = None
    if random.random() > 0.2:
        discharge = {
            "entlassungsdatum": _random_date_d(2025, 2025),
            "entlassungsart": random.choice(["Regulär", "Gegen ärztlichen Rat", "Verlegung", "Tod"]),
            "entlassungsdiagnose": primary_dx,
            "entlassungsmedikation": random.sample(
                PHARMACY_ORDERS, random.randint(2, 5)
            ),
            "entlassungsbrief": f"Sehr geehrte Kollegin, sehr geehrter Kollege,\n\n"
                               f"wir berichten über den o.g. Patienten, der sich vom "
                               f"{admission['aufnahmedatum']} bis zum Entlassungstag "
                               f"in unserer stationären Behandlung befand.\n\n"
                               f"Diagnosen:\n- {primary_dx}\n\n"
                               f"Therapie und Verlauf:\n"
                               f"Der Patient wurde mit {random.choice(PHARMACY_ORDERS)['wirkstoff']} behandelt. "
                               f"{'Der Verlauf war komplikationslos.' if random.random() > 0.3 else 'Es traten Komplikationen auf, die konservativ beherrscht werden konnten.'}\n\n"
                               f"Empfehlung:\n"
                               f"- Medikation laut Entlassungsmedikation fortführen\n"
                               f"- Wiedervorstellung in {random.randint(2, 8)} Wochen\n"
                               f"- Laborkontrollen nach {random.randint(1, 4)} Wochen\n\n"
                               f"Mit freundlichen Grüßen,\n{physician['name']}\n{physician['title']}, {physician['dept']}",
            "nachsorge": {
                "termin": _random_date_d(2025, 2026),
                "art": random.choice(["Ambulante Kontrolle", "Stationäre Wiederaufnahme", "Reha"]),
            },
        }

    # Radiology reports
    radiology = {"berichte": []}
    num_radiology = random.randint(0, 3)
    for rad_i in range(num_radiology):
        radiology["berichte"].append({
            "untersuchungs_id": f"RAD-{index:04d}-{rad_i + 1:02d}",
            "datum": _random_date_d(2024, 2025),
            "untersuchung": random.choice(RADIOLOGY_TYPES),
            "befund": random.choice(RADIOLOGY_FINDINGS),
            "befunder": random.choice(PHYSICIANS_D)["name"],
            "beurteilung": random.choice([
                "Kein akut interventionsbedürftiger Befund.",
                "Weitere Abklärung empfohlen.",
                "Befund vereinbar mit Verdachtsdiagnose.",
                "Kontrolluntersuchung in 3 Monaten empfohlen.",
                "Notfallmäßige Intervention indiziert.",
            ]),
        })

    # Physician notes (progress notes)
    progress_notes = []
    num_notes = random.randint(1, 5)
    for note_i in range(num_notes):
        progress_notes.append({
            "datum": _random_date_d(2024, 2025),
            "autor": physician["name"],
            "typ": random.choice(["Aufnahme", "Verlauf", "Konsil", "Entlassung", "OP-Bericht"]),
            "text": _generate_progress_note(primary_dx),
        })

    # Pharmacy (active medication orders)
    num_pharma = random.randint(2, 6)
    pharmacy_orders = random.sample(PHARMACY_ORDERS, min(num_pharma, len(PHARMACY_ORDERS)))
    pharmacy = {
        "aktive_verordnungen": [
            {**order, "verordnungsdatum": _random_date_d(2024, 2025), "verordner": physician["name"]}
            for order in pharmacy_orders
        ],
    }

    # Lab (Laborwerte)
    laborwerte = []
    if random.random() > 0.2:
        lab_tests = [
            ("Hb", f"{random.uniform(7.0, 17.0):.1f} g/dl", "m: 13.5-17.5, w: 12.0-16.0 g/dl"),
            ("Leukozyten", f"{random.uniform(3.0, 18.0):.1f} Tsd/µl", "4.0-10.0 Tsd/µl"),
            ("Thrombozyten", f"{random.randint(100, 500)} Tsd/µl", "150-400 Tsd/µl"),
            ("Kreatinin", f"{random.uniform(0.5, 5.0):.2f} mg/dl", "0.7-1.3 mg/dl"),
            ("Harnstoff", f"{random.randint(10, 80)} mg/dl", "10-50 mg/dl"),
            ("Kalium", f"{random.uniform(3.0, 6.0):.1f} mmol/l", "3.5-5.0 mmol/l"),
            ("Natrium", f"{random.randint(130, 150)} mmol/l", "135-145 mmol/l"),
            ("CRP", f"{random.uniform(0.1, 20.0):.1f} mg/l", "<5.0 mg/l"),
            ("GOT", f"{random.randint(5, 80)} U/l", "<35 U/l"),
            ("GPT", f"{random.randint(5, 80)} U/l", "<45 U/l"),
            ("GGT", f"{random.randint(5, 120)} U/l", "m: <60, w: <40 U/l"),
            ("HbA1c", f"{random.uniform(4.5, 12.0):.1f}%", "4.0-6.0%"),
            ("TSH", f"{random.uniform(0.3, 8.0):.2f} mU/l", "0.27-4.20 mU/l"),
            ("INR", f"{random.uniform(0.9, 4.0):.1f}", "0.9-1.15"),
            ("BNP", f"{random.randint(10, 2000)} pg/ml", "<100 pg/ml"),
            ("Troponin I", f"{random.uniform(0.01, 5.0):.3f} ng/ml", "<0.04 ng/ml"),
        ]
        num_labs = random.randint(3, 8)
        selected = random.sample(lab_tests, min(num_labs, len(lab_tests)))
        for name, wert, referenz in selected:
            laborwerte.append({
                "parameter": name,
                "wert": wert,
                "referenzbereich": referenz,
                "datum": _random_date_d(2024, 2025),
                "auffaellig": random.choice([True, False]),
            })

    # Build the record
    record: Dict[str, Any] = {
        "patient_demographics": patient_demographics,
        "admission": admission,
        "physician_notes": {"verlaufsberichte": progress_notes},
        "pharmacy": pharmacy,
        "radiology": radiology,
    }

    if discharge:
        record["discharge"] = discharge

    if laborwerte:
        record["labor"] = {"laborwerte": laborwerte}

    return record


def generate_hospital_d_dataset(count: int = 55) -> Dict[str, Any]:
    """Generate the complete Hospital D dataset."""
    records = [generate_hospital_d_patient(i + 1) for i in range(count)]
    return {
        "klinik": "Universitätsklinikum — University Teaching Hospital",
        "klinik_id": "HOSP_D",
        "export_datum": datetime.now().strftime("%d.%m.%Y"),
        "anzahl_patienten": len(records),
        "patienten": records,
    }


def save_hospital_d_dataset(output_dir: str, count: int = 55) -> str:
    """Generate and save Hospital D dataset."""
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    data = generate_hospital_d_dataset(count)
    file_path = output_path / "universitaetsklinikum_export.json"
    with open(file_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    return str(file_path)


if __name__ == "__main__":
    result = save_hospital_d_dataset("ingestion/datasets/output/hospital_d")
    print(f"Generated Hospital D dataset: {result}")
