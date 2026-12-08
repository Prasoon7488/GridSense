
import json
import numpy as np

from pathlib import Path


KNOWLEDGE_DIR = Path(__file__).resolve().parents[1]

VECTORS_FILE = (
    KNOWLEDGE_DIR
    / "storage"
    / "embeddings"
    / "vectors.npy"
)

MANIFEST_FILE = (
    KNOWLEDGE_DIR
    / "storage"
    / "embeddings"
    / "embedding_manifest.json"
)

CHUNKS_FILE = (
    KNOWLEDGE_DIR
    / "storage"
    / "parsed"
    / "chunks.json"
)


vectors = np.load(VECTORS_FILE)

with MANIFEST_FILE.open(
    "r",
    encoding="utf-8"
) as file:
    manifest = json.load(file)

with CHUNKS_FILE.open(
    "r",
    encoding="utf-8"
) as file:
    chunks = json.load(file)


print("Vector shape:", vectors.shape)
print("Manifest chunk count:", manifest["number_of_chunks"])
print("Original chunk count:", len(chunks))
print("Embedding model:", manifest["model_name"])


# 1. Check vector count
assert vectors.shape[0] == len(chunks)

# 2. Check embedding dimensions
assert vectors.shape[1] == 384

# 3. Check manifest count
assert len(manifest["chunks"]) == len(chunks)

# 4. Check for NaN or infinite values
assert np.isfinite(vectors).all()

# 5. Check normalization
norms = np.linalg.norm(vectors, axis=1)

assert np.allclose(
    norms,
    1.0,
    atol=1e-4
)

# 6. Check chunk ID alignment
for index, chunk in enumerate(chunks):

    assert (
        manifest["chunks"][index]["chunk_id"]
        == chunk["chunk_id"]
    )

print("\nAll embedding validation checks passed!")
