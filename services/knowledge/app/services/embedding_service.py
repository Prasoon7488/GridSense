
import json
import numpy as np

from pathlib import Path
from sentence_transformers import SentenceTransformer


# -------------------------------------------------
# 1. Configuration
# -------------------------------------------------

MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"

BATCH_SIZE = 16

KNOWLEDGE_DIR = Path(__file__).resolve().parents[2]

CHUNKS_FILE = (
    KNOWLEDGE_DIR
    / "storage"
    / "parsed"
    / "chunks.json"
)

OUTPUT_DIR = (
    KNOWLEDGE_DIR
    / "storage"
    / "embeddings"
)

VECTORS_FILE = OUTPUT_DIR / "vectors.npy"

MANIFEST_FILE = OUTPUT_DIR / "embedding_manifest.json"


# -------------------------------------------------
# 2. Load the embedding model
# -------------------------------------------------

def load_embedding_model():
    """
    Load the Sentence Transformer model.
    """

    print("Loading embedding model...")

    model = SentenceTransformer(MODEL_NAME)

    print("Embedding model loaded successfully.")

    return model


# -------------------------------------------------
# 3. Load document chunks
# -------------------------------------------------

def load_chunks():
    """
    Read the chunk records generated in Stage 3.
    """

    if not CHUNKS_FILE.exists():
        raise FileNotFoundError(
            f"Chunks file not found: {CHUNKS_FILE}"
        )

    with CHUNKS_FILE.open(
        "r",
        encoding="utf-8"
    ) as file:
        chunks = json.load(file)

    if not chunks:
        raise ValueError("No chunks found!")

    for chunk in chunks:
        if not chunk.get("text", "").strip():
            raise ValueError(
                f"Empty chunk found: {chunk.get('chunk_id')}"
            )

    return chunks


# -------------------------------------------------
# 4. Generate embeddings
# -------------------------------------------------

def generate_embeddings(
    model,
    chunks
):
    """
    Convert all chunk texts into normalized vectors.
    """

    texts = [
        chunk["text"]
        for chunk in chunks
    ]

    print(f"Generating embeddings for {len(texts)} chunks...")

    vectors = model.encode(
        texts,
        batch_size=BATCH_SIZE,
        show_progress_bar=True,
        convert_to_numpy=True,
        normalize_embeddings=True
    )

    print("Embedding generation completed.")

    return vectors


# -------------------------------------------------
# 5. Save vectors and metadata
# -------------------------------------------------

def save_embeddings(
    chunks,
    vectors
):
    """
    Save the numerical vectors and a manifest.

    The manifest preserves the order and identity of
    vectors so each vector maps back to its source chunk.
    """

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    np.save(
        VECTORS_FILE,
        vectors
    )

    manifest = {
        "model_name": MODEL_NAME,
        "embedding_dimension": int(vectors.shape[1]),
        "number_of_chunks": len(chunks),
        "normalized": True,
        "vectors_file": "vectors.npy",
        "chunks": [
            {
                "vector_index": index,
                "chunk_id": chunk["chunk_id"],
                "document_id": chunk["document_id"],
                "title": chunk["title"],
                "document_type": chunk["document_type"],
                "version": chunk["version"],
                "status": chunk["status"],
                "section_path": chunk["section_path"],
                "page_numbers": chunk["page_numbers"]
            }
            for index, chunk in enumerate(chunks)
        ]
    }

    with MANIFEST_FILE.open(
        "w",
        encoding="utf-8"
    ) as file:
        json.dump(
            manifest,
            file,
            indent=4,
            ensure_ascii=False
        )

    print("\nEmbeddings saved successfully.")

    print("Vectors:", VECTORS_FILE)
    print("Manifest:", MANIFEST_FILE)


# -------------------------------------------------
# 6. Complete embedding pipeline
# -------------------------------------------------

def run_embedding_pipeline():

    chunks = load_chunks()

    model = load_embedding_model()

    vectors = generate_embeddings(
        model,
        chunks
    )

    save_embeddings(
        chunks,
        vectors
    )

    print("\n-------------------------------")
    print("EMBEDDING PIPELINE COMPLETED")
    print("-------------------------------")

    print("Total chunks:", len(chunks))
    print("Vector shape:", vectors.shape)
    print("Embedding dimensions:", vectors.shape[1])


if __name__ == "__main__":
    run_embedding_pipeline()
