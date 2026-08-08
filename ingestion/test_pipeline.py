"""Quick integration test for the ingestion pipeline components."""
import sys
sys.path.insert(0, ".")

from ingestion.nifi.nifi_simulator import NiFiSimulator
from ingestion.rules.rule_engine import RuleEngine
from ingestion.decision_engine.decision_engine import DecisionEngine

# Collect records from NiFi
records = []
def on_record(r, h, f):
    records.append((r, h, f))

# Test NiFi simulator
print("=" * 60)
print("  INTEGRATION TEST — NiFi + Rules + Decision Engine")
print("=" * 60)

nifi = NiFiSimulator(on_record=on_record)
stats = nifi.process_directory_sync()

print(f"\n  NiFi Results:")
print(f"    Files processed:  {stats['files_processed']}")
print(f"    Records routed:   {stats['total_records_routed']}")
print(f"    Records captured: {len(records)}")

# Test Rule Engine + Decision Engine on sample records
rule_engine = RuleEngine()
decision_engine = DecisionEngine()

embed_count = 0
llm_count = 0
errors = 0

print(f"\n  Processing all {len(records)} records through Rule + Decision Engine...")

for raw, hospital_id, source_file in records:
    try:
        canonical = rule_engine.normalize_record(raw, hospital_id, source_file)
        route, details = decision_engine.evaluate(canonical)
        if route == "embedding":
            embed_count += 1
        else:
            llm_count += 1
    except Exception as e:
        errors += 1
        print(f"    ERROR: {hospital_id} — {e}")

print(f"\n  Decision Engine Results:")
print(f"    Direct to Embedding: {embed_count}")
print(f"    Needs LLM:          {llm_count}")
print(f"    Errors:             {errors}")
print(f"    Total:              {embed_count + llm_count + errors}")

# Show a sample canonical record
if records:
    sample_raw, sample_hosp, sample_file = records[0]
    sample_canonical = rule_engine.normalize_record(sample_raw, sample_hosp, sample_file)
    print(f"\n  Sample Canonical Record ({sample_hosp}):")
    print(f"    Patient ID:   {sample_canonical.get('patient_id')}")
    print(f"    Patient Name: {sample_canonical.get('patient_name')}")
    print(f"    Age:          {sample_canonical.get('age')}")
    print(f"    Gender:       {sample_canonical.get('gender')}")
    print(f"    Diagnoses:    {sample_canonical.get('diagnosis')}")
    print(f"    Medications:  {len(sample_canonical.get('medications', []))} entries")
    print(f"    Lab Results:  {len(sample_canonical.get('laboratory_results', []))} entries")
    print(f"    Hospital:     {sample_canonical.get('hospital_name')}")

print("\n" + "=" * 60)
print("  TEST COMPLETE")
print("=" * 60)
