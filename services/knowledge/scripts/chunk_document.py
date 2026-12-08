
from pathlib import Path

from app.services.chunking import create_all_chunks


# Knowledge service directory
KNOWLEDGE_DIR = Path(__file__).resolve().parents[1]

# Input and output paths
INPUT_FILE = (
    KNOWLEDGE_DIR
    / "storage"
    / "parsed"
    / "pages.json"
)

OUTPUT_FILE = (
    KNOWLEDGE_DIR
    / "storage"
    / "parsed"
    / "chunks.json"
)


if __name__ == "__main__":

    print("Starting GridSense document chunking...")

    create_all_chunks(
        input_file=INPUT_FILE,
        output_file=OUTPUT_FILE
    )

    print("Chunking completed successfully!")
