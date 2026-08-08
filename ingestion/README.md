# Multi-Hospital Data Ingestion & Normalization Pipeline

## Overview

This module extends the existing **Patient Health Record Assistant** with a completely independent data ingestion layer. It transforms patient health records from multiple hospital systems — each with its own unique schema — into a single canonical patient schema, then feeds them into the existing ChromaDB → RAG pipeline.

**Zero existing files are modified.** The entire module lives under `ingestion/`.

---

## Architecture

```
              Multiple Hospital Sources
     ┌────────────┬────────────┬────────────┬────────────┐
     │            │            │            │            │
Hospital A   Hospital B   Hospital C   Hospital D
(Flat JSON)  (Nested)     (Mixed Arrays)(Highly Nested)
     │            │            │            │
     └────────────┴────────────┴────────────┘
                  │
                  ▼
           NiFi ETL Layer (Simulator)
           ├── Folder Watcher
           ├── JSON Validator
           ├── Hospital Detector
           └── Record Router (with deduplication)
                  │
                  ▼
         Rule-Based Normalization Engine
         ├── Abbreviation Expansion (150+ rules)
         ├── Field Name Mapping (per-hospital)
         ├── Gender Normalization
         └── Date Normalization (multi-format)
                  │
                  ▼
            Decision Engine
           ┌────────┴────────┐
           │                 │
    Fully Normalized    Needs LLM?
           │                 │
           │            Yes ─┘
           ▼                 ▼
    Embedding Queue    LLM Workers (×3)
           │            (Qwen2.5-3B via LM Studio)
           │                 │
           │                 ▼
           │          Embedding Queue
           │                 │
           └────────┬────────┘
                    ▼
           Embedding Workers (×2)
           (SentenceTransformer all-MiniLM-L6-v2)
                    │
                    ▼
            Existing ChromaDB
                    │
                    ▼
              Existing RAG
```

---

## Quick Start

### 1. Generate Synthetic Datasets (220 patients)

```bash
python -m ingestion.datasets.generate_all
```

This generates 55 patients × 4 hospitals = 220 records in `ingestion/datasets/output/`.

### 2. Run the Full Pipeline

```bash
# With data generation
python -m ingestion.run_pipeline --generate-data

# Without data generation (assumes data already exists)
python -m ingestion.run_pipeline

# Custom worker/batch configuration
python -m ingestion.run_pipeline --generate-data --llm-workers 3 --embedding-workers 2 --batch-size 16
```

### 3. Verify ChromaDB Integration

```python
from vector_embedding.embedding_utils import load_vector_db
collection = load_vector_db()
print(f"Total vectors in ChromaDB: {collection.count()}")
```

---

## Hospital Schemas

| Hospital | Name | Schema Type | Date Format | Gender | Key Fields |
|----------|------|-------------|-------------|--------|------------|
| A | City General Hospital | Flat JSON | MM/DD/YYYY | M/F | `mrn`, `diagnosis`, `medications` (semicolon-separated) |
| B | Metropolitan Medical Center | Nested JSON | DD-Mon-YYYY | Male/Female/Non-binary | `patient_info.full_name`, `clinical.disease`, `clinical.prescription[]` |
| C | Regional Health Network | Mixed Arrays | YYYY/MM/DD HH:MM | male/female/other | `demographics`, `encounters[]`, `laboratory[]`, LOINC codes |
| D | University Teaching Hospital | Highly Nested | DD.MM.YYYY | maennlich/weiblich/divers | `patient_demographics`, `admission`, `discharge`, `radiology`, German terms |

---

## Canonical Patient Schema

Every hospital record is transformed into this unified schema:

```json
{
    "hospital_id": "HOSP_A",
    "hospital_name": "City General Hospital",
    "patient_id": "CG-010001",
    "patient_name": "John Smith",
    "age": 45,
    "gender": "Male",
    "date_of_birth": "1981-03-15",
    "diagnosis": ["Hypertension", "Type 2 Diabetes Mellitus"],
    "symptoms": ["Chest pain", "Shortness of Breath"],
    "medications": [
        {"name": "Metformin", "dosage": "500mg", "frequency": "Twice Daily", "route": "Oral"}
    ],
    "allergies": ["Penicillin"],
    "laboratory_results": [
        {"test_name": "HbA1c", "value": "7.1%", "unit": "%", "date": "2025-05-15", "status": "abnormal"}
    ],
    "vital_signs": [...],
    "physician_notes": [...],
    "clinical_summary": "Patient with controlled HTN and DM2...",
    "treatment_plan": "Continue current medications...",
    "admission_date": "2025-01-10",
    "discharge_date": "2025-01-15",
    "department": "Internal Medicine",
    "encounter_history": [...],
    "metadata": {
        "source_hospital_id": "HOSP_A",
        "source_file": "city_general_hospital_export.json",
        "ingested_at": "2025-07-05T09:30:00Z",
        "record_hash": "a1b2c3d4e5f6g7h8",
        "normalization_method": "rule_based",
        "pipeline_version": "1.0.0"
    }
}
```

---

## Adding a New Hospital (Hospital E, F, G...)

Adding a new hospital requires **configuration changes only** — no modifications to core pipeline logic.

### Step 1: Create a Dataset Generator

Create `ingestion/datasets/hospital_e_generator.py` following the pattern of existing generators. Define:
- Field names specific to the new hospital
- Date format
- Gender representation
- Clinical terminology

### Step 2: Register the Hospital

In `ingestion/config/ingestion_config.py`, add to `HOSPITAL_REGISTRY`:

```python
"hospital_e": {
    "id": "HOSP_E",
    "name": "New Hospital Name",
    "schema_type": "custom_format",
},
```

Add the folder to `HOSPITAL_FOLDERS`:

```python
"hospital_e": HOSPITAL_DATA_DIR / "hospital_e",
```

### Step 3: Add Schema Fingerprint

In `ingestion/config/hospital_schemas.py`, add to `HOSPITAL_FINGERPRINTS`:

```python
"hospital_e": {"unique_field_1", "unique_field_2", ...},
```

### Step 4: Add Field Mappings

In `ingestion/rules/field_mapping_rules.json`, add:

```json
"hospital_e": {
    "source_field": "canonical_field",
    ...
}
```

### Step 5: Add an Extractor

In `ingestion/rules/rule_engine.py`, add a `_extract_hospital_e` function and register it in `HOSPITAL_EXTRACTORS`.

### Step 6: Update Generators

Add the new hospital to `ingestion/datasets/generate_all.py`.

That's it — the rest of the pipeline (decision engine, LLM workers, embedding, ChromaDB) works automatically.

---

## Configuration Reference

All settings can be overridden via environment variables:

| Variable | Default | Description |
|----------|---------|-------------|
| `INGESTION_LM_STUDIO_URL` | `http://127.0.0.1:1234/v1` | LM Studio endpoint |
| `INGESTION_LM_STUDIO_MODEL` | `Qwen2.5-3B-Instruct-GGUF` | Model name |
| `INGESTION_LLM_WORKERS` | `3` | Number of LLM worker threads |
| `INGESTION_EMBEDDING_WORKERS` | `2` | Number of embedding workers |
| `INGESTION_BATCH_SIZE` | `16` | Processing batch size |
| `INGESTION_EMBEDDING_BATCH_SIZE` | `32` | Embedding batch size |
| `INGESTION_MAX_RETRIES` | `3` | Max retry attempts |
| `INGESTION_MIN_FIELD_COMPLETION` | `0.6` | Decision engine threshold |
| `INGESTION_LOG_LEVEL` | `INFO` | Logging level |

---

## Error Handling

- **Invalid JSON**: Rejected at validation, logged to error directory
- **Unknown Hospital**: Falls back to folder-based detection
- **Rule Engine Failure**: Record sent to retry queue
- **LLM Timeout/Error**: Record retried with exponential backoff
- **Max Retries Exceeded**: Record moved to dead-letter queue (`ingestion/datasets/dead_letter/`)
- **Embedding Failure**: Record retried

### Dead Letter Queue

Failed records are persisted to `ingestion/datasets/dead_letter/` as JSON files:
```
dlq_20250705_093000_CG-010042_0001.json
```

To replay dead-lettered records:
```python
from ingestion.queue.dead_letter_queue import DeadLetterQueue
dlq = DeadLetterQueue()
entries = dlq.list_entries()
record = dlq.replay_entry(entries[0])
```

---

## Logging

Structured JSON logs are written to `ingestion/logs/ingestion_pipeline.log`. Each log line is a JSON object:

```json
{
    "timestamp": "2025-07-05T09:30:00.123Z",
    "level": "INFO",
    "logger": "ingestion.rules",
    "message": "Record normalized via rules: CG-010001",
    "event": "rule_normalization_success",
    "hospital": "hospital_a",
    "patient_id": "CG-010001",
    "stage": "rule_engine"
}
```

Events tracked: `record_received`, `validation_success`, `validation_failure`, `hospital_detected`, `rule_normalization_success`, `decision_routing`, `llm_normalization_success`, `embedding_batch_complete`, `dead_letter_persisted`, `retry_enqueued`.

---

## Module Structure

```
ingestion/
├── __init__.py
├── config/
│   ├── ingestion_config.py      # Central configuration
│   └── hospital_schemas.py      # Hospital fingerprints
├── datasets/
│   ├── generate_all.py          # Master generator
│   ├── hospital_a_generator.py  # 55 patients — flat JSON
│   ├── hospital_b_generator.py  # 55 patients — nested JSON
│   ├── hospital_c_generator.py  # 55 patients — mixed arrays
│   ├── hospital_d_generator.py  # 55 patients — highly nested
│   └── output/                  # Generated datasets
├── nifi/
│   ├── nifi_simulator.py        # NiFi ETL simulator
│   ├── nifi_flow_template.json  # Production NiFi template
│   └── processors/
│       ├── folder_watcher.py    # File discovery
│       ├── json_validator.py    # JSON validation
│       ├── hospital_detector.py # Source detection
│       └── record_router.py    # Dedup & routing
├── rules/
│   ├── rule_engine.py           # Deterministic normalization
│   ├── abbreviation_rules.json  # 150+ medical abbreviations
│   ├── field_mapping_rules.json # Per-hospital field maps
│   ├── gender_rules.json        # Gender normalization
│   └── date_rules.py           # Multi-format date parser
├── decision_engine/
│   └── decision_engine.py       # Route: rules → embed or → LLM
├── semantic_normalizer/
│   └── llm_normalizer.py        # LM Studio integration
├── schema/
│   └── canonical_schema.py      # Unified patient schema
├── queue/
│   ├── batch_queue.py           # Thread-safe batch queue
│   ├── retry_queue.py           # Exponential backoff retries
│   └── dead_letter_queue.py     # Persistent failure storage
├── workers/
│   ├── llm_worker.py            # LLM normalization workers
│   ├── embedding_worker.py      # Embedding + ChromaDB workers
│   └── worker_pool.py           # Pool manager
├── logging/
│   └── pipeline_logger.py       # Structured JSON logging
├── run_pipeline.py              # Main entry point
└── README.md                    # This file
```
