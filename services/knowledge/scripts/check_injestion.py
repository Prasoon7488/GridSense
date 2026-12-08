
import json
from pathlib import Path
from collections import Counter


KNOWLEDGE_DIR = Path(__file__).resolve().parents[1]

OUTPUT_FILE = (
    KNOWLEDGE_DIR / "storage" / "parsed" / "pages.json"
)


with OUTPUT_FILE.open("r", encoding="utf-8") as file:
    records = json.load(file)


print("Total page records:", len(records))

# 1. Count pages per document
pages_per_document = Counter(
    record["document_id"]
    for record in records
)

print("\nPages per document:")

for document, count in pages_per_document.items():
    print(document, ":", count)


# 2. Check empty pages
empty_pages = [
    record
    for record in records
    if not record["text"].strip()
]

print("\nEmpty pages:", len(empty_pages))


# 3. Check missing metadata
required_fields = [
    "document_id",
    "document_type",
    "version",
    "status",
    "page_number",
    "text",
    "content_hash"
]

invalid_records = []

for record in records:
    missing = [
        field
        for field in required_fields
        if not record.get(field)
    ]

    if missing:
        invalid_records.append({
            "document_id": record.get("document_id"),
            "page_number": record.get("page_number"),
            "missing_fields": missing
        })


print("Records with missing required fields:",
      len(invalid_records))


# 4. Check superseded documents
superseded_records = [
    record
    for record in records
    if record["status"] == "superseded"
]

print("Superseded page records:",
      len(superseded_records))


# 5. Check the two SOP-02 versions
sop02_records = [
    record
    for record in records
    if "SOP-02" in record["document_id"]
]

print("\nSOP-02 versions found:")

for record in sop02_records:
    print(
        record["version"],
        record["status"],
        "page",
        record["page_number"]
    )


# 6. Basic success condition
assert len(records) > 0, "No pages were extracted!"

assert all(
    record["page_number"] >= 1
    for record in records
), "Invalid page number!"

assert all(
    record["status"] in ["current", "superseded"]
    for record in records
), "Unexpected document status!"

print("\nBasic ingestion checks passed.")
