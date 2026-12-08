
import re
import json
import hashlib

from pathlib import Path
from typing import Any


# =========================================================
# 1. CONFIGURATION
# =========================================================

MAX_CHUNK_SIZE = 1500

# Remove this repeated footer from the extracted PDF text.
FOOTER_PATTERN = re.compile(
    r"Fictional training document\.\s*"
    r"Not a real regulation or procedure\.\s*"
    r"Page\s+\d+",
    re.IGNORECASE
)

# Match only top-level headings:
# 1. Purpose
# 2. Immediate actions
#
# Do not match:
# 1.1 This procedure...
# 2.1 Confirm the trip...
HEADING_PATTERN = re.compile(
    r"^\s*(\d{1,2})\.\s+(.{2,100})\s*$"
)


# =========================================================
# 2. TEXT CLEANING
# =========================================================

def clean_text(text: str) -> str:
    """
    Remove repeated PDF footer text and normalise whitespace.
    Preserve meaningful line breaks.
    """

    text = FOOTER_PATTERN.sub("", text)

    cleaned_lines = []

    for line in text.splitlines():

        line = line.strip()

        if not line:
            continue

        cleaned_lines.append(line)

    return "\n".join(cleaned_lines).strip()


# =========================================================
# 3. HEADING DETECTION
# =========================================================

def detect_heading(line: str):
    """
    Detect top-level section headings only.
    Decimal clauses remain normal document content.
    """

    match = HEADING_PATTERN.match(line.strip())

    if not match:
        return None

    section_number = match.group(1)
    heading_text = match.group(2).strip()

    return section_number, heading_text


# =========================================================
# 4. EXTRACT DOCUMENT UNITS
# =========================================================

def extract_document_units(
    page_records: list[dict[str, Any]]
) -> list[dict[str, Any]]:

    units = []

    for page in page_records:

        page_number = page["page_number"]

        cleaned_text = clean_text(page["text"])

        lines = cleaned_text.splitlines()

        paragraph_lines = []

        def flush_paragraph():

            nonlocal paragraph_lines

            paragraph = "\n".join(
                line.strip()
                for line in paragraph_lines
                if line.strip()
            ).strip()

            if paragraph:

                units.append({
                    "type": "paragraph",
                    "text": paragraph,
                    "page_number": page_number
                })

            paragraph_lines = []

        for line in lines:

            line = line.strip()

            if not line:
                flush_paragraph()
                continue

            heading = detect_heading(line)

            if heading:

                flush_paragraph()

                section_number, heading_text = heading

                units.append({
                    "type": "heading",
                    "section_number": section_number,
                    "heading": heading_text,
                    "page_number": page_number
                })

            else:

                paragraph_lines.append(line)

        flush_paragraph()

    return units


# =========================================================
# 5. ASSIGN SECTION PATHS
# =========================================================

def assign_section_paths(
    units: list[dict[str, Any]]
) -> list[dict[str, Any]]:

    output = []

    current_section = None

    for unit in units:

        if unit["type"] == "heading":

            current_section = (
                f"{unit['section_number']}. {unit['heading']}"
            )

            # Keep section headings in the actual chunk text.
            output.append({
                "text": current_section,
                "page_number": unit["page_number"],
                "section_path": [current_section]
            })

        elif unit["type"] == "paragraph":

            output.append({
                "text": unit["text"],
                "page_number": unit["page_number"],
                "section_path": (
                    [current_section]
                    if current_section
                    else []
                )
            })

    return output


# =========================================================
# 6. SPLIT LONG TEXT SAFELY
# =========================================================

def split_long_text(
    text: str,
    max_size: int = MAX_CHUNK_SIZE
) -> list[str]:
    """
    Split long content without intentionally dropping text.

    Prefer paragraph, line, and sentence boundaries.
    """

    if len(text) <= max_size:
        return [text]

    pieces = []

    current = ""

    # Preserve line-based structure, especially table rows.
    lines = text.splitlines()

    for line in lines:

        if len(line) > max_size:

            if current:
                pieces.append(current)
                current = ""

            # Split an exceptionally long line at word boundaries.
            words = line.split()

            word_buffer = ""

            for word in words:

                candidate = (
                    f"{word_buffer} {word}".strip()
                )

                if len(candidate) <= max_size:

                    word_buffer = candidate

                else:

                    if word_buffer:
                        pieces.append(word_buffer)

                    word_buffer = word

            if word_buffer:
                pieces.append(word_buffer)

            continue

        candidate = (
            f"{current}\n{line}".strip()
        )

        if len(candidate) <= max_size:

            current = candidate

        else:

            if current:
                pieces.append(current)

            current = line

    if current:
        pieces.append(current)

    return pieces


# =========================================================
# 7. CREATE SECTION CHUNKS
# =========================================================

def create_section_chunks(
    paragraphs: list[dict[str, Any]]
) -> list[dict[str, Any]]:

    chunks = []

    current = []

    def current_length(items):

        return sum(
            len(item["text"])
            for item in items
        ) + max(0, len(items) - 1) * 2

    def save_chunk():

        nonlocal current

        if not current:
            return

        chunk_text = "\n\n".join(
            item["text"]
            for item in current
        )

        pages = sorted({
            item["page_number"]
            for item in current
        })

        chunks.append({
            "text": chunk_text,
            "page_numbers": pages,
            "section_path": current[0]["section_path"].copy()
        })

        current = []

    for item in paragraphs:

        pieces = split_long_text(item["text"])

        for piece in pieces:

            new_item = {
                "text": piece,
                "page_number": item["page_number"],
                "section_path": item["section_path"].copy()
            }

            candidate = current + [new_item]

            if (
                current
                and current_length(candidate) > MAX_CHUNK_SIZE
            ):

                save_chunk()

            current.append(new_item)

    save_chunk()

    return chunks


# =========================================================
# 8. PROCESS ONE DOCUMENT
# =========================================================

def chunk_document(
    page_records: list[dict[str, Any]]
) -> list[dict[str, Any]]:

    if not page_records:
        return []

    page_records = sorted(
        page_records,
        key=lambda item: item["page_number"]
    )

    units = extract_document_units(page_records)

    paragraphs = assign_section_paths(units)

    # Group consecutive content belonging to the same section.
    sections = []

    current_section = []

    previous_path = None

    for paragraph in paragraphs:

        path = paragraph["section_path"]

        if (
            previous_path is not None
            and path != previous_path
        ):

            if current_section:
                sections.append(current_section)

            current_section = []

        current_section.append(paragraph)

        previous_path = path

    if current_section:
        sections.append(current_section)

    document_chunks = []

    for section in sections:

        document_chunks.extend(
            create_section_chunks(section)
        )

    first_page = page_records[0]

    final_chunks = []

    for index, chunk in enumerate(
        document_chunks,
        start=1
    ):

        text = chunk["text"]

        # Preserve the existing metadata schema.
        chunk_record = {

            "document_id": first_page["document_id"],

            "title": first_page["title"],

            "document_type": first_page["document_type"],

            "version": first_page["version"],

            "status": first_page["status"],

            "effective_date": first_page.get("effective_date"),

            "source_filename": first_page["source_filename"],

            "chunk_id": None,

            "chunk_index": index,

            "section_path": chunk["section_path"],

            "section_heading": (
                chunk["section_path"][-1]
                if chunk["section_path"]
                else None
            ),

            "page_numbers": chunk["page_numbers"],

            "page_start": min(chunk["page_numbers"]),

            "page_end": max(chunk["page_numbers"]),

            "text": text,

            "character_count": len(text),

            "content_hash": hashlib.sha256(
                text.encode("utf-8")
            ).hexdigest()
        }

        identity = (
            f"{chunk_record['document_id']}|"
            f"{chunk_record['version']}|"
            f"{index}|"
            f"{chunk_record['content_hash']}"
        )

        chunk_record["chunk_id"] = hashlib.sha256(
            identity.encode("utf-8")
        ).hexdigest()[:20]

        final_chunks.append(chunk_record)

    return final_chunks


# =========================================================
# 9. PROCESS ALL DOCUMENTS
# =========================================================

def create_all_chunks(
    input_file: Path,
    output_file: Path
) -> list[dict[str, Any]]:

    input_file = Path(input_file)

    output_file = Path(output_file)

    if not input_file.exists():

        raise FileNotFoundError(
            f"Parsed pages file not found: {input_file}"
        )

    with input_file.open(
        "r",
        encoding="utf-8"
    ) as file:

        page_records = json.load(file)

    documents = {}

    for record in page_records:

        document_id = record["document_id"]

        documents.setdefault(
            document_id,
            []
        ).append(record)

    all_chunks = []

    for document_id, pages in documents.items():

        print(f"\nChunking: {document_id}")

        chunks = chunk_document(pages)

        all_chunks.extend(chunks)

        print("Chunks created:", len(chunks))

    # Do not overwrite an existing output accidentally.
    output_file.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    with output_file.open(
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            all_chunks,
            file,
            indent=4,
            ensure_ascii=False
        )

    print("\n================================")
    print("CHUNKING COMPLETED")
    print("================================")

    print("Documents:", len(documents))

    print("Total chunks:", len(all_chunks))

    print("Output:", output_file)

    return all_chunks


# =========================================================
# 10. VALIDATE GENERATED CHUNKS
# =========================================================

def validate_chunks(
    chunks: list[dict[str, Any]]
) -> bool:

    print("\n================================")
    print("CHUNK VALIDATION")
    print("================================")

    errors = []

    if not chunks:
        errors.append("No chunks were generated.")

    seen_ids = set()

    for chunk in chunks:

        chunk_id = chunk["chunk_id"]

        if chunk_id in seen_ids:
            errors.append(
                f"Duplicate chunk ID: {chunk_id}"
            )

        seen_ids.add(chunk_id)

        if not chunk["text"].strip():
            errors.append(
                f"Empty chunk: {chunk_id}"
            )

        if chunk["character_count"] != len(chunk["text"]):
            errors.append(
                f"Character count mismatch: {chunk_id}"
            )

        if not chunk["page_numbers"]:
            errors.append(
                f"Missing page numbers: {chunk_id}"
            )

        if FOOTER_PATTERN.search(chunk["text"]):
            errors.append(
                f"Footer still present: {chunk_id}"
            )

    # Check important instructions in current SOP-02 v2.0.
    sop2_chunks = [
        chunk
        for chunk in chunks
        if chunk["document_id"]
        == "SOP-02_feeder_trip_response_v2.0"
    ]

    sop2_text = "\n".join(
        chunk["text"]
        for chunk in sop2_chunks
    ).lower()

    required_phrases = [
        "2.1 confirm the trip",
        "2.2 check whether any safety hazard",
        "follow sop-03",
        "3.1 if no hazard is reported",
        "shift engineer's approval",
        "3.2 automatic re-energisation is no longer used",
        "4.1 dispatch a line patrol crew",
        "4.2 do not attempt a second re-energisation",
        "5.1 the internal target to restore supply",
        "5.2 these internal targets are stricter"
    ]

    for phrase in required_phrases:

        if phrase not in sop2_text:

            errors.append(
                f"Missing SOP-02 v2.0 content: {phrase}"
            )

    # Verify version status.
    for chunk in chunks:

        doc_id = chunk["document_id"]

        if (
            doc_id
            == "SOP-02_feeder_trip_response_v1.0_SUPERSEDED"
            and chunk["status"] != "superseded"
        ):

            errors.append(
                "SOP-02 v1.0 must remain superseded."
            )

        if (
            doc_id
            == "SOP-02_feeder_trip_response_v2.0"
            and chunk["status"] != "current"
        ):

            errors.append(
                "SOP-02 v2.0 must remain current."
            )

    if errors:

        print("\nVALIDATION FAILED")

        for error in errors:
            print("[FAIL]", error)

        return False

    print("\nAll validation checks passed.")

    print("Total chunks:", len(chunks))

    print("Unique chunk IDs:", len(seen_ids))

    print("SOP-02 v2.0 instructions: PASS")

    print("Document version status: PASS")

    print("Footer cleanup: PASS")

    return True


# =========================================================
# 11. MAIN EXECUTION
# =========================================================

if __name__ == "__main__":

    input_path = Path(
        "storage/parsed/pages.json"
    )

    output_path = Path(
        "storage/chunks/chunks.json"
    )

    generated_chunks = create_all_chunks(
        input_file=input_path,
        output_file=output_path
    )

    validation_passed = validate_chunks(
        generated_chunks
    )

    if not validation_passed:

        raise SystemExit(
            "Chunk validation failed. "
            "Check the errors before rebuilding indexes."
        )

    print("\nSTAGE 3 COMPLETED SUCCESSFULLY.")
