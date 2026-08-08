"""
Master Dataset Generator.

Generates synthetic datasets for all four hospitals and writes them
to the respective output directories.

Usage:
    python -m ingestion.datasets.generate_all [--count 55]
"""

import argparse
import sys
import os
from pathlib import Path

# Ensure project root is on path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from ingestion.datasets.hospital_a_generator import save_hospital_a_dataset
from ingestion.datasets.hospital_b_generator import save_hospital_b_dataset
from ingestion.datasets.hospital_c_generator import save_hospital_c_dataset
from ingestion.datasets.hospital_d_generator import save_hospital_d_dataset
from ingestion.config.ingestion_config import HOSPITAL_DATA_DIR


def generate_all_datasets(count: int = 55) -> None:
    """Generate synthetic datasets for all four hospitals."""
    print("=" * 70)
    print("  MULTI-HOSPITAL SYNTHETIC DATASET GENERATOR")
    print("=" * 70)

    output_base = str(HOSPITAL_DATA_DIR)

    generators = [
        ("Hospital A — City General Hospital", save_hospital_a_dataset, "hospital_a"),
        ("Hospital B — Metropolitan Medical Center", save_hospital_b_dataset, "hospital_b"),
        ("Hospital C — Regional Health Network", save_hospital_c_dataset, "hospital_c"),
        ("Hospital D — University Teaching Hospital", save_hospital_d_dataset, "hospital_d"),
    ]

    for name, gen_func, folder in generators:
        output_dir = os.path.join(output_base, folder)
        print(f"\n  Generating: {name}")
        print(f"  Output:     {output_dir}")
        file_path = gen_func(output_dir, count)
        print(f"  File:       {file_path}")
        print(f"  Records:    {count}")

    total = count * len(generators)
    print("\n" + "=" * 70)
    print(f"  COMPLETE — {total} patient records across {len(generators)} hospitals")
    print("=" * 70)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate synthetic datasets for all hospitals."
    )
    parser.add_argument(
        "--count",
        type=int,
        default=55,
        help="Number of patients per hospital (default: 55).",
    )
    args = parser.parse_args()
    generate_all_datasets(count=args.count)


if __name__ == "__main__":
    main()
