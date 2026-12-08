
import json
import re
import numpy as np
import faiss

from pathlib import Path
from rank_bm25 import BM25Okapi
from sentence_transformers import SentenceTransformer


# ---------------------------------------------------------
# 1. Configuration
# ---------------------------------------------------------

MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"

RRF_K = 60

DEFAULT_TOP_K = 5

KNOWLEDGE_DIR = Path(__file__).resolve().parents[2]

CHUNKS_FILE = (
    KNOWLEDGE_DIR
    / "storage"
    / "parsed"
    / "chunks.json"
)

VECTORS_FILE = (
    KNOWLEDGE_DIR
    / "storage"
    / "embeddings"
    / "vectors.npy"
)

EMBEDDING_MANIFEST_FILE = (
    KNOWLEDGE_DIR
    / "storage"
    / "embeddings"
    / "embedding_manifest.json"
)

INDEX_DIR = (
    KNOWLEDGE_DIR
    / "storage"
    / "index"
)

FAISS_FILE = INDEX_DIR / "faiss.index"

RETRIEVAL_MANIFEST_FILE = (
    INDEX_DIR / "retrieval_manifest.json"
)


# ---------------------------------------------------------
# 2. Text tokenization for BM25
# ---------------------------------------------------------

def tokenize(text: str) -> list[str]:
    """
    Convert text into lowercase word tokens.

    Keeps technical terms and numbers such as:
    feeder, SOP-02, 95, 5, transformer.
    """

    return re.findall(
        r"[a-zA-Z0-9]+(?:[-./][a-zA-Z0-9]+)*",
        text.lower()
    )


# ---------------------------------------------------------
# 3. Load source data
# ---------------------------------------------------------

def load_source_data():
    """
    Load chunks, vectors and the embedding manifest.

    Vector positions are matched using chunk IDs rather
    than assuming independently loaded files are aligned.
    """

    with CHUNKS_FILE.open(
        "r",
        encoding="utf-8"
    ) as file:
        chunks = json.load(file)

    vectors = np.load(VECTORS_FILE)

    with EMBEDDING_MANIFEST_FILE.open(
        "r",
        encoding="utf-8"
    ) as file:
        embedding_manifest = json.load(file)

    if vectors.shape[0] != len(
        embedding_manifest["chunks"]
    ):
        raise ValueError(
            "Vector count does not match embedding manifest!"
        )

    chunk_by_id = {
        chunk["chunk_id"]: chunk
        for chunk in chunks
    }

    if len(chunk_by_id) != len(chunks):
        raise ValueError("Duplicate chunk IDs found!")

    ordered_records = []

    for item in sorted(
        embedding_manifest["chunks"],
        key=lambda x: x["vector_index"]
    ):
        chunk_id = item["chunk_id"]

        if chunk_id not in chunk_by_id:
            raise ValueError(
                f"Chunk missing from chunks.json: {chunk_id}"
            )

        chunk = chunk_by_id[chunk_id]

        if chunk["status"] != item["status"]:
            raise ValueError(
                f"Status mismatch for chunk: {chunk_id}"
            )

        ordered_records.append(chunk)

    if len(ordered_records) != len(chunks):
        raise ValueError(
            "Embedding manifest and chunks.json differ!"
        )

    return ordered_records, vectors


# ---------------------------------------------------------
# 4. Build the current-document search index
# ---------------------------------------------------------

def build_search_index():
    """
    Create:
        1. FAISS vector index
        2. Retrieval manifest containing current chunks

    Superseded documents are excluded from the default
    operational search index.
    """

    chunks, vectors = load_source_data()

    current_positions = [
        index
        for index, chunk in enumerate(chunks)
        if chunk["status"] == "current"
    ]

    current_chunks = [
        chunks[index]
        for index in current_positions
    ]

    current_vectors = vectors[current_positions]

    if len(current_chunks) == 0:
        raise ValueError("No current documents found!")

    # Check vectors before indexing.
    if not np.isfinite(current_vectors).all():
        raise ValueError("Vectors contain NaN or infinity!")

    # FAISS inner-product index.
    dimension = current_vectors.shape[1]

    faiss_index = faiss.IndexFlatIP(dimension)

    faiss_index.add(
        current_vectors.astype(np.float32)
    )

    # Create BM25 corpus from the same current chunks.
    tokenized_corpus = [
        tokenize(chunk["text"])
        for chunk in current_chunks
    ]

    if any(not tokens for tokens in tokenized_corpus):
        raise ValueError(
            "At least one current chunk has no searchable tokens!"
        )

    # Save index and metadata.
    INDEX_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    faiss.write_index(
        faiss_index,
        str(FAISS_FILE)
    )

    retrieval_manifest = {
        "model_name": MODEL_NAME,
        "embedding_dimension": dimension,
        "index_type": "IndexFlatIP",
        "similarity": "cosine_similarity_for_normalized_vectors",
        "document_filter": "current_only",
        "number_of_chunks": len(current_chunks),
        "chunks": current_chunks
    }

    with RETRIEVAL_MANIFEST_FILE.open(
        "w",
        encoding="utf-8"
    ) as file:
        json.dump(
            retrieval_manifest,
            file,
            indent=4,
            ensure_ascii=False
        )

    print("\n-------------------------------")
    print("SEARCH INDEX CREATED")
    print("-------------------------------")

    print("Original chunks:", len(chunks))
    print("Current chunks:", len(current_chunks))
    print(
        "Excluded superseded chunks:",
        len(chunks) - len(current_chunks)
    )
    print("Vector dimensions:", dimension)
    print("FAISS index:", FAISS_FILE)
    print("Retrieval manifest:", RETRIEVAL_MANIFEST_FILE)

    return faiss_index, current_chunks


# ---------------------------------------------------------
# 5. Load search index for retrieval
# ---------------------------------------------------------

def load_search_resources():
    """
    Load the saved FAISS index, metadata, embedding model
    and BM25 index.
    """

    if not FAISS_FILE.exists():
        raise FileNotFoundError(
            "FAISS index missing. Run build_search_index.py first."
        )

    if not RETRIEVAL_MANIFEST_FILE.exists():
        raise FileNotFoundError(
            "Retrieval manifest missing."
        )

    faiss_index = faiss.read_index(
        str(FAISS_FILE)
    )

    with RETRIEVAL_MANIFEST_FILE.open(
        "r",
        encoding="utf-8"
    ) as file:
        manifest = json.load(file)

    if manifest["model_name"] != MODEL_NAME:
        raise ValueError(
            "Embedding model mismatch between index and query model!"
        )

    chunks = manifest["chunks"]

    if faiss_index.ntotal != len(chunks):
        raise ValueError(
            "FAISS vector count does not match manifest!"
        )

    model = SentenceTransformer(MODEL_NAME)

    tokenized_corpus = [
        tokenize(chunk["text"])
        for chunk in chunks
    ]

    bm25 = BM25Okapi(tokenized_corpus)

    return faiss_index, chunks, model, bm25


# ---------------------------------------------------------
# 6. Dense retrieval using FAISS
# ---------------------------------------------------------

def dense_search(
    query_vector,
    faiss_index,
    chunks,
    top_k
):
    """
    Find semantically similar chunks.
    """

    query_vector = np.asarray(
        query_vector,
        dtype=np.float32
    ).reshape(1, -1)

    scores, indices = faiss_index.search(
        query_vector,
        min(top_k, len(chunks))
    )

    results = []

    for rank, (score, index) in enumerate(
        zip(scores[0], indices[0]),
        start=1
    ):
        if index < 0:
            continue

        results.append({
            "chunk": chunks[int(index)],
            "dense_score": float(score),
            "dense_rank": rank
        })

    return results


# ---------------------------------------------------------
# 7. Keyword retrieval using BM25
# ---------------------------------------------------------

def keyword_search(
    query,
    bm25,
    chunks,
    top_k
):
    """
    Find chunks using keyword relevance.
    """

    query_tokens = tokenize(query)

    if not query_tokens:
        return []

    scores = bm25.get_scores(query_tokens)

    ranked_indices = np.argsort(scores)[::-1]

    results = []

    for index in ranked_indices:

        score = float(scores[index])

        # Skip chunks with no keyword relevance.
        if score <= 0:
            continue

        results.append({
            "chunk": chunks[int(index)],
            "bm25_score": score,
            "bm25_rank": len(results) + 1
        })

        if len(results) >= top_k:
            break

    return results


# ---------------------------------------------------------
# 8. Reciprocal Rank Fusion
# ---------------------------------------------------------

def reciprocal_rank_fusion(
    dense_results,
    keyword_results,
    k=RRF_K
):
    """
    Combine dense and keyword rankings.

    A chunk appearing in both lists gets contributions
    from both retrieval methods.
    """

    combined = {}

    for result in dense_results:

        chunk = result["chunk"]

        chunk_id = chunk["chunk_id"]

        combined.setdefault(
            chunk_id,
            {
                "chunk": chunk,
                "rrf_score": 0.0,
                "dense_score": None,
                "bm25_score": None,
                "dense_rank": None,
                "bm25_rank": None
            }
        )

        combined[chunk_id]["rrf_score"] += (
            1.0 / (k + result["dense_rank"])
        )

        combined[chunk_id]["dense_score"] = (
            result["dense_score"]
        )

        combined[chunk_id]["dense_rank"] = (
            result["dense_rank"]
        )

    for result in keyword_results:

        chunk = result["chunk"]

        chunk_id = chunk["chunk_id"]

        combined.setdefault(
            chunk_id,
            {
                "chunk": chunk,
                "rrf_score": 0.0,
                "dense_score": None,
                "bm25_score": None,
                "dense_rank": None,
                "bm25_rank": None
            }
        )

        combined[chunk_id]["rrf_score"] += (
            1.0 / (k + result["bm25_rank"])
        )

        combined[chunk_id]["bm25_score"] = (
            result["bm25_score"]
        )

        combined[chunk_id]["bm25_rank"] = (
            result["bm25_rank"]
        )

    return sorted(
        combined.values(),
        key=lambda item: item["rrf_score"],
        reverse=True
    )


# ---------------------------------------------------------
# 9. Complete hybrid search
# ---------------------------------------------------------

def search_documents(
    query,
    faiss_index,
    chunks,
    model,
    bm25,
    top_k=5
):
    """
    Run dense retrieval, keyword retrieval and RRF.
    """

    if not query or not query.strip():
        raise ValueError("Query cannot be empty!")

    # Embed engineer's question.
    query_vector = model.encode(
        query,
        convert_to_numpy=True,
        normalize_embeddings=True
    )

    # Retrieve from both systems.
    dense_results = dense_search(
        query_vector,
        faiss_index,
        chunks,
        top_k=top_k
    )

    keyword_results = keyword_search(
        query,
        bm25,
        chunks,
        top_k=top_k
    )

    # Combine rankings.
    final_results = reciprocal_rank_fusion(
        dense_results,
        keyword_results
    )

    return final_results[:top_k]
