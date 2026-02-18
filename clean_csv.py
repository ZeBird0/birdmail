#!/usr/bin/env python3
"""
Clean and transform RestofList.csv into a format the mail merge script expects.
"""

import csv

SKIP_EMAILS = {
    "hl3484@columbia.edu",  # Huiyi Liang (cofounder)
}

input_file = "RestofList.csv"
output_file = "recipients_clean.csv"

with open(input_file, newline="", encoding="utf-8-sig") as f:
    reader = csv.DictReader(f)
    rows = list(reader)

clean_rows = []
skipped = []

for row in rows:
    name = (row.get("Name") or "").strip()
    email = (row.get("Main Email") or "").strip()
    company = (row.get("Company") or "").strip()

    # Skip if no email
    if not email or "@" not in email:
        skipped.append(f"No email: {name}")
        continue

    # Skip specific people
    if email.lower() in {e.lower() for e in SKIP_EMAILS}:
        skipped.append(f"Excluded: {name} ({email})")
        continue

    # Extract first name
    first_name = name.split()[0] if name else ""

    clean_rows.append({
        "email": email,
        "first_name": first_name,
        "full_name": name,
        "company": company,
    })

# Write clean CSV
with open(output_file, "w", newline="", encoding="utf-8") as f:
    writer = csv.DictWriter(f, fieldnames=["email", "first_name", "full_name", "company"])
    writer.writeheader()
    writer.writerows(clean_rows)

print(f"Clean CSV written: {output_file}")
print(f"  Valid recipients: {len(clean_rows)}")
print(f"  Skipped: {len(skipped)}")
for s in skipped:
    print(f"    - {s}")
