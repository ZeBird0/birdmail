"""
CSV reader and validation for mail merge.
Reads a CSV file and validates required columns exist.
"""

import csv
import sys
from pathlib import Path


REQUIRED_COLUMNS = {"email", "first_name"}


def read_csv(filepath: str) -> list[dict]:
    """Read a CSV file and return a list of row dicts."""
    path = Path(filepath)
    if not path.exists():
        print(f"Error: CSV file not found: {filepath}")
        sys.exit(1)

    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        # Normalize column headers: strip whitespace, lowercase
        reader.fieldnames = [col.strip().lower().replace(" ", "_") for col in reader.fieldnames]
        rows = list(reader)

    if not rows:
        print("Error: CSV file is empty.")
        sys.exit(1)

    return rows


def validate_csv(rows: list[dict]) -> list[dict]:
    """Validate that required columns exist and emails are present."""
    columns = set(rows[0].keys())
    missing = REQUIRED_COLUMNS - columns
    if missing:
        print(f"Error: CSV is missing required columns: {', '.join(missing)}")
        print(f"Found columns: {', '.join(sorted(columns))}")
        print(f"Required columns: {', '.join(sorted(REQUIRED_COLUMNS))}")
        sys.exit(1)

    valid_rows = []
    skipped = 0
    for i, row in enumerate(rows, start=2):  # start=2 because row 1 is header
        email = row.get("email", "").strip()
        if not email or "@" not in email:
            print(f"  Warning: Skipping row {i} — invalid email: '{email}'")
            skipped += 1
            continue
        # Strip whitespace from all values
        cleaned = {k: v.strip() for k, v in row.items()}
        valid_rows.append(cleaned)

    print(f"  Loaded {len(valid_rows)} valid recipients ({skipped} skipped)")
    return valid_rows
