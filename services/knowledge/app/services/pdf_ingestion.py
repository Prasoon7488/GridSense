
import re
import json
import hashlib
from pathlib import Path
from collections import Counter
from datetime import datetime, timezone
from typing import Any

import fitz


# ---------------------------------------------------------
# 1. Document metadata from filenames
# ---------------------------------------------------------

def get_document_metadata(pdf_path: Path) -> dict[str, Any]:
    """
    Derive basic metadata from the supplied GridSense filename.

    Effective dates are not guessed. They remain None until
    confirmed from the source document or project metadata.
    """

    filename = pdf_path.stem
    upper_name = filename.upper()

    if upper_name.startswith("SOP-"):
        document_type = "SOP"
    elif upper_name.startswith("STD-"):
        document_type = "STANDARD"
    elif upper_name.startswith("GUIDE-"):
        document_type = "GUIDE"
    else:
        document_type = "UNKNOWN"

    version_match = re.search(r"v(\d+\.\d+)", filename, re.IGNORECASE)
    version = version_match.group(1) if version_match else "unknown"

    status = (
        "superseded"
        if "SUPERSEDED" in upper_name
        else "current"
    )

    # Use the filename as a stable document identifier.
    document_id = filename

    return {
        "document_id": document_id,
        "title": filename.replace("_", " "),
        "document_type": document_type,
        "version": version,
        "status": status,
        "effective_date": None,
        "source_filename": pdf_path.name,
    }


# ---------------------------------------------------------
# 2. Extract text from every PDF page
# ---------------------------------------------------------

def extract_raw_pages(pdf_path: Path) -> list[dict[str, Any]]:
    """
    Extract page text and basic PDF metadata.

    Citation page numbers are 1-indexed.
    """

    pages = []

    with fitz.open(pdf_path) as pdf:
        pdf_metadata = pdf.metadata or {}

        for page_index, page in enumerate(pdf):
            page_text = page.get_text("text", sort=True)

            pages.append({
                "page_number": page_index + 1,
                "text": page_text,
                "pdf_page_width": page.rect.width,
                "pdf_page_height": page.rect.height,
            })

        print(
            f"Extracted {len(pages)} pages from {pdf_path.name}"
        )

    return pages


# ---------------------------------------------------------
# 3. Identify repeated header and footer lines
# ---------------------------------------------------------

def find_repeated_header_footer_lines(
    pages: list[dict[str, Any]]
) -> set[str]:
    """
    Find lines that repeatedly appear near the top or bottom
    of PDF pages.

    Only repeated lines are considered. This avoids removing
    ordinary content that happens to appear on one page.
    """

    if len(pages) < 2:
        return set()

    top_lines = []
    bottom_lines = []

    for page in pages:
        lines = [
            line.strip()
            for line in page["text"].splitlines()
            if line.strip()
        ]

        if not lines:
            continue

        top_lines.extend(lines[:2])
        bottom_lines.extend(lines[-2:])

    total_pages = len(pages)
    threshold = max(2, int(total_pages * 0.5))

    top_counts = Counter(top_lines)
    bottom_counts = Counter(bottom_lines)

    repeated = set()

    for line, count in top_counts.items():
        if count >= threshold:
            repeated.add(line)

    for line, count in bottom_counts.items():
        if count >= threshold:
            repeated.add(line)

    return repeated


# ---------------------------------------------------------
# 4. Clean extracted text
# ---------------------------------------------------------

def clean_page_text(
    text: str,
    repeated_lines: set[str]
) -> str:
    """
    Clean common PDF extraction artefacts.
    """

    cleaned_lines = []

    for line in text.splitlines():
        line = line.strip()

        if not line:
            continue

        # Remove detected repeated header/footer lines.
        if line in repeated_lines:
            continue

        cleaned_lines.append(line)

    text = "\n".join(cleaned_lines)

    # Repair words split by a hyphen at a line break.
    # Example: trans-
    #          former -> transformer
    text = re.sub(
        r"(\w+)-\s*\n\s*(\w+)",
        r"\1\2",
        text
    )

    # Remove excessive spaces.
    text = re.sub(r"[ \t]+", " ", text)

    # Limit excessive blank lines.
    text = re.sub(r"\n{3,}", "\n\n", text)

    return text.strip()


# ---------------------------------------------------------
# 5. Generate a content hash
# ---------------------------------------------------------

def generate_content_hash(text: str) -> str:
    """
    Create a SHA-256 hash to help identify unchanged content.
    """

    return hashlib.sha256(
        text.encode("utf-8")
    ).hexdigest()


# ---------------------------------------------------------
# 6. Extract a simple section heading
# ---------------------------------------------------------

def find_possible_heading(text: str) -> str | None:
    """
    A basic heading heuristic.

    This is not a full document structure parser.
    Stage 3 will improve section-aware chunking.
    """

    lines = [
        line.strip()
        for line in text.splitlines()
        if line.strip()
    ]

    for line in lines[:8]:
        if len(line) <= 120:
            # Numbered headings such as 1., 1.1, 2.3.1
            if re.match(r"^\d+(\.\d+)*\.?\s+\S+", line):
                return line

    return None


# ---------------------------------------------------------
# 7. Process one PDF
# ---------------------------------------------------------

def process_pdf(pdf_path: Path) -> list[dict[str, Any]]:
    """
    Complete ingestion for a single PDF.
    """

    metadata = get_document_metadata(pdf_path)

    raw_pages = extract_raw_pages(pdf_path)

    repeated_lines = find_repeated_header_footer_lines(
        raw_pages
    )

    processed_pages = []

    for page in raw_pages:
        cleaned_text = clean_page_text(
            page["text"],
            repeated_lines
        )

        if not cleaned_text:
            print(
                f"WARNING: Empty extracted text: "
                f"{pdf_path.name}, page {page['page_number']}"
            )

        record = {
            **metadata,
            "page_number": page["page_number"],
            "section_heading": find_possible_heading(cleaned_text),
            "text": cleaned_text,
            "content_hash": generate_content_hash(cleaned_text),
            "pdf_page_width": page["pdf_page_width"],
            "pdf_page_height": page["pdf_page_height"],
            "ingested_at": datetime.now(
                timezone.utc
            ).isoformat(),
        }

        processed_pages.append(record)

    return processed_pages


# ---------------------------------------------------------
# 8. Process all PDFs in a directory
# ---------------------------------------------------------

def ingest_pdf_directory(
    input_directory: Path,
    output_file: Path
) -> list[dict[str, Any]]:
    """
    Process all PDFs in the input directory and save
    the resulting page records to one JSON file.
    """

    input_directory = Path(input_directory)
    output_file = Path(output_file)

    if not input_directory.exists():
        raise FileNotFoundError(
            f"PDF directory not found: {input_directory}"
        )

    pdf_files = sorted(
        input_directory.glob("*.pdf")
    )

    if not pdf_files:
        raise FileNotFoundError(
            f"No PDF files found in {input_directory}"
        )

    all_records = []

    for pdf_path in pdf_files:
        print(f"\nProcessing: {pdf_path.name}")

        try:
            records = process_pdf(pdf_path)
            all_records.extend(records)

        except Exception as error:
            print(
                f"ERROR processing {pdf_path.name}: {error}"
            )

    output_file.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    with output_file.open(
        "w",
        encoding="utf-8"
    ) as file:
        json.dump(
            all_records,
            file,
            indent=4,
            ensure_ascii=False
        )

    print("\n--------------------------------")
    print("PDF INGESTION COMPLETED")
    print("--------------------------------")
    print("PDF files found:", len(pdf_files))
    print("Page records extracted:", len(all_records))
    print("Output file:", output_file)

    return all_records
