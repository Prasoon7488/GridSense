
from pathlib import Path

from app.services.pdf_ingestion import ingest_pdf_directory


# scripts/ is inside services/knowledge/
KNOWLEDGE_DIR = Path(__file__).resolve().parents[1]

# Project root is gridsense/
PROJECT_ROOT = KNOWLEDGE_DIR.parents[1]

INPUT_DIRECTORY = (
    PROJECT_ROOT / "data" / "raw" / "documents"
)

OUTPUT_FILE = (
    KNOWLEDGE_DIR / "storage" / "parsed" / "pages.json"
)


if __name__ == "__main__":
    ingest_pdf_directory(
        input_directory=INPUT_DIRECTORY,
        output_file=OUTPUT_FILE
    )
