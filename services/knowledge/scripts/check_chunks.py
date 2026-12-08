
import json
from pathlib import Path
from collections import Counter


KNOWLEDGE_DIR = Path(__file__).resolve().parents[1]

CHUNKS_FILE = (
    KNOWLEDGE_DIR
    / "storage"
    / "parsed"
    / "chunks.json"
)

MAX_CHUNK_SIZE = 1500

with CHUNKS_FILE.open(
    "r",
    encoding="utf-8"
) as file:
    chunks = json.load(file)


print("Total chunks:", len(chunks))

assert len(chunks) > 0, "No chunks generated!"


# 1. Count chunks by document
counts = Counter(
    chunk["document_id"]
    for chunk in chunks
)

print("\nChunks per document:")

for document_id, count in counts.items():
    print(document_id, ":", count)


# 2. Check required metadata
required_fields = [
    "document_id",
    "chunk_id",
    "document_type",
    "version",
    "status",
    "section_path",
    "page_numbers",
    "text",
    "content_hash"
]

invalid_chunks = []

for chunk in chunks:

    missing = [
        field
        for field in required_fields
        if field not in chunk or chunk[field] is None
    ]

    if missing:
        invalid_chunks.append({
            "chunk_id": chunk.get("chunk_id"),
            "missing": missing
        })

print("\nChunks with missing fields:", len(invalid_chunks))


# 3. Check duplicate chunk IDs
chunk_ids = [
    chunk["chunk_id"]
    for chunk in chunks
]

duplicate_ids = len(chunk_ids) - len(set(chunk_ids))

print("Duplicate chunk IDs:", duplicate_ids)


# 4. Check chunk sizes
oversized = [
    chunk
    for chunk in chunks
    if len(chunk["text"]) > MAX_CHUNK_SIZE
]

print("Chunks exceeding maximum size:", len(oversized))


# 5. Check page metadata
invalid_pages = [
    chunk
    for chunk in chunks
    if (
        not chunk["page_numbers"]
        or any(page < 1 for page in chunk["page_numbers"])
    )
]

print("Chunks with invalid page metadata:", len(invalid_pages))


# 6. Check SOP-02 versions
print("\nSOP-02 version summary:")

for chunk in chunks:

    if "SOP-02" in chunk["document_id"]:
        print(
            chunk["document_id"],
            "| Version:", chunk["version"],
            "| Status:", chunk["status"],
            "| Pages:", chunk["page_numbers"]
        )


# 7. Basic assertions
assert not invalid_chunks, "Missing chunk metadata!"
assert duplicate_ids == 0, "Duplicate chunk IDs found!"
assert not oversized, "Oversized chunks found!"
assert not invalid_pages, "Invalid page numbers found!"

print("\nAll basic chunk validation checks passed.")
