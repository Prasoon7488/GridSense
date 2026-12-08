
import re
import json
import hashlib

from pathlib import Path
from typing import Any


# ---------------------------------------------------------
# 1. Chunking configuration
# ---------------------------------------------------------

TARGET_CHUNK_SIZE = 1200
MAX_CHUNK_SIZE = 1500
CHUNK_OVERLAP = 200


# ---------------------------------------------------------
# 2. Detect numbered headings
# ---------------------------------------------------------

HEADING_PATTERN = re.compile(
    r"^\s*(\d+(?:\.\d+){0,5})\.?\s+(.{2,120})\s*$"
)


def detect_heading(line: str):
    """
    Detect numbered section headings.

    Examples:
        1. PURPOSE
        2. INITIAL SAFETY CHECKS
        2.1 Inspection
        2.1.1 Equipment checks

    Returns:
        (section_number, heading_text), or None
    """

    match = HEADING_PATTERN.match(line.strip())

    if not match:
        return None

    section_number = match.group(1)
    heading_text = match.group(2).strip()

    return section_number, heading_text


# ---------------------------------------------------------
# 3. Split a page into paragraphs and headings
# ---------------------------------------------------------

def extract_document_units(
    page_records: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """
    Convert page text into ordered heading and paragraph units.

    Each paragraph remembers its original page number.
    """

    units = []

    for page in page_records:
        page_number = page["page_number"]

        lines = page["text"].splitlines()

        paragraph_lines = []

        def flush_paragraph():
            nonlocal paragraph_lines

            paragraph = " ".join(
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


# ---------------------------------------------------------
# 4. Maintain the section hierarchy
# ---------------------------------------------------------

def assign_section_paths(
    units: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """
    Attach the current section path to each paragraph.

    Example:
        ["2 INITIAL SAFETY CHECKS",
         "2.1 Inspection",
         "2.1.1 Equipment checks"]
    """

    section_stack = []

    output = []

    for unit in units:

        if unit["type"] == "heading":

            number = unit["section_number"]

            depth = number.count(".") + 1

            # Remove old sections at the same or deeper level.
            section_stack = section_stack[:depth - 1]

            section_label = f"{number} {unit['heading']}"

            section_stack.append(section_label)

        elif unit["type"] == "paragraph":

            paragraph_record = {
                **unit,
                "section_path": section_stack.copy()
            }

            output.append(paragraph_record)

    return output


# ---------------------------------------------------------
# 5. Split exceptionally long paragraphs
# ---------------------------------------------------------

def split_long_paragraph(
    paragraph: str,
    max_size: int = MAX_CHUNK_SIZE
) -> list[str]:
    """
    Split a very long paragraph without exceeding max_size.

    First tries sentence boundaries, then falls back to
    a hard character split.
    """

    if len(paragraph) <= max_size:
        return [paragraph]

    sentences = re.split(
        r"(?<=[.!?])\s+",
        paragraph
    )

    pieces = []
    current = ""

    for sentence in sentences:

        if len(sentence) > max_size:
            if current:
                pieces.append(current)
                current = ""

            for start in range(0, len(sentence), max_size):
                pieces.append(
                    sentence[start:start + max_size]
                )

            continue

        candidate = (
            f"{current} {sentence}".strip()
        )

        if len(candidate) <= max_size:
            current = candidate

        else:
            if current:
                pieces.append(current)

            current = sentence

    if current:
        pieces.append(current)

    return pieces


# ---------------------------------------------------------
# 6. Create chunks from section paragraphs
# ---------------------------------------------------------

def create_section_chunks(
    paragraphs: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """
    Build size-limited chunks from paragraphs in one section.

    Overlap is carried over using complete paragraphs where
    possible, and page metadata follows the actual text.
    """

    chunks = []
    current = []

    def current_length(items):
        return sum(len(x["text"]) for x in items) + max(
            0, len(items) - 1
        ) * 2

    def save_and_overlap():
        nonlocal current

        if not current:
            return

        text = "\n\n".join(
            item["text"] for item in current
        )

        pages = sorted({
            item["page_number"] for item in current
        })

        chunks.append({
            "text": text,
            "page_numbers": pages,
            "section_path": current[-1]["section_path"].copy()
        })

        # Keep complete trailing paragraphs within overlap budget.
        overlap = []
        overlap_size = 0

        for item in reversed(current):
            item_size = len(item["text"]) + 2

            if overlap_size + item_size > CHUNK_OVERLAP:
                break

            overlap.insert(0, item.copy())
            overlap_size += item_size

        current = overlap

    for item in paragraphs:

        pieces = split_long_paragraph(
            item["text"],
            MAX_CHUNK_SIZE
        )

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
                save_and_overlap()
                candidate = current + [new_item]

            # A defensive fallback for a very long overlap.
            if current_length(candidate) > MAX_CHUNK_SIZE:
                current = []
                candidate = [new_item]

            current = candidate

    if current:
        chunks.append({
            "text": "\n\n".join(
                item["text"] for item in current
            ),
            "page_numbers": sorted({
                item["page_number"] for item in current
            }),
            "section_path": current[-1]["section_path"].copy()
        })

    return chunks



# ---------------------------------------------------------
# 7. Process one document
# ---------------------------------------------------------

def chunk_document(
    page_records: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """
    Process all pages belonging to one PDF.
    """

    if not page_records:
        return []

    # Ensure pages are in correct order.
    page_records = sorted(
        page_records,
        key=lambda item: item["page_number"]
    )

    units = extract_document_units(page_records)

    paragraphs = assign_section_paths(units)

    # Group consecutive paragraphs by section path.
    sections = []

    current_section = []
    previous_path = None

    for paragraph in paragraphs:

        path = paragraph["section_path"]

        if previous_path is not None and path != previous_path:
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

    # Attach source metadata to every chunk.
    first_page = page_records[0]

    final_chunks = []

    for index, chunk in enumerate(document_chunks, start=1):

        text = chunk["text"]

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


# ---------------------------------------------------------
# 8. Process all documents from pages.json
# ---------------------------------------------------------

def create_all_chunks(
    input_file: Path,
    output_file: Path
) -> list[dict[str, Any]]:
    """
    Read Stage 2 output, group pages by document,
    create chunks, and save the result.
    """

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

    # Group pages by document ID.
    documents = {}

    for record in page_records:
        document_id = record["document_id"]

        documents.setdefault(
            document_id, []
        ).append(record)

    all_chunks = []

    for document_id, pages in documents.items():

        print(f"Chunking: {document_id}")

        chunks = chunk_document(pages)

        all_chunks.extend(chunks)

        print("Chunks created:", len(chunks))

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

    print("\n-------------------------------")
    print("CHUNKING COMPLETED")
    print("-------------------------------")
    print("Documents:", len(documents))
    print("Total chunks:", len(all_chunks))
    print("Output:", output_file)

    return all_chunks
