
import json
import re
import numpy as np
import faiss

from pathlib import Path
from rank_bm25 import BM25Okapi
from sentence_transformers import SentenceTransformer


# =========================================================
# 1. CONFIGURATION
# =========================================================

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
    INDEX_DIR
    / "retrieval_manifest.json"
)


# =========================================================
# 2. TEXT TOKENIZATION
# =========================================================

def tokenize(text: str) -> list[str]:
    """
    Convert text into lowercase tokens.

    Preserve technical terms such as:
    SOP-02, 95%, 5 minutes, transformer.
    """

    return re.findall(
        r"[a-zA-Z0-9]+(?:[-./][a-zA-Z0-9]+)*",
        text.lower()
    )


# =========================================================
# 3. CREATE COMPLETE SEARCHABLE TEXT
# =========================================================

def get_searchable_text(chunk: dict) -> str:
    """
    Combine metadata and actual chunk content.

    This is important because headings and their content
    may have been separated during PDF chunking.
    """

    section_path = " ".join(
        chunk.get("section_path", [])
    )

    page_numbers = " ".join(
        str(page)
        for page in chunk.get("page_numbers", [])
    )

    searchable_text = " ".join([
        chunk.get("document_id", ""),
        chunk.get("title", ""),
        chunk.get("document_type", ""),
        chunk.get("version", ""),
        chunk.get("status", ""),
        section_path,
        chunk.get("section_heading") or "",
        chunk.get("text", ""),
        page_numbers
    ])

    return re.sub(
        r"\s+",
        " ",
        searchable_text
    ).strip()


# =========================================================
# 4. LOAD ORIGINAL CHUNKS
# =========================================================

def load_chunks():

    if not CHUNKS_FILE.exists():
        raise FileNotFoundError(
            f"Chunks file not found: {CHUNKS_FILE}"
        )

    with CHUNKS_FILE.open(
        "r",
        encoding="utf-8"
    ) as file:

        chunks = json.load(file)

    if not isinstance(chunks, list):
        raise ValueError(
            "chunks.json must contain a JSON list."
        )

    chunk_ids = [
        chunk["chunk_id"]
        for chunk in chunks
    ]

    if len(chunk_ids) != len(set(chunk_ids)):
        raise ValueError(
            "Duplicate chunk IDs found."
        )

    return chunks


# =========================================================
# 5. BUILD EMBEDDINGS AND FAISS INDEX
# =========================================================

def build_search_index():

    print("\nLoading original chunks...")

    all_chunks = load_chunks()

    # Only current documents are searchable.
    current_chunks = [
        chunk
        for chunk in all_chunks
        if chunk.get("status") == "current"
    ]

    if not current_chunks:
        raise ValueError(
            "No current chunks available."
        )

    print("Total chunks:", len(all_chunks))
    print("Current chunks:", len(current_chunks))
    print(
        "Excluded superseded chunks:",
        len(all_chunks) - len(current_chunks)
    )

    # Create complete text for every chunk.
    searchable_texts = [
        get_searchable_text(chunk)
        for chunk in current_chunks
    ]

    if any(not text.strip() for text in searchable_texts):
        raise ValueError(
            "Some chunks have empty searchable text."
        )

    # Load embedding model.
    print("\nLoading embedding model...")

    model = SentenceTransformer(MODEL_NAME)

    # Generate embeddings from complete searchable text.
    print("\nGenerating embeddings...")

    vectors = model.encode(
        searchable_texts,
        convert_to_numpy=True,
        normalize_embeddings=True,
        show_progress_bar=True
    )

    vectors = np.asarray(
        vectors,
        dtype=np.float32
    )

    if not np.isfinite(vectors).all():
        raise ValueError(
            "Embeddings contain NaN or infinity."
        )

    # Create storage directories.
    VECTORS_FILE.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    INDEX_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    # Save vectors.
    np.save(
        VECTORS_FILE,
        vectors
    )

    # Create embedding manifest.
    embedding_manifest = {
        "model_name": MODEL_NAME,
        "embedding_dimension": int(vectors.shape[1]),
        "number_of_vectors": len(vectors),
        "text_source": "complete_searchable_text",
        "chunks": [
            {
                "chunk_id": chunk["chunk_id"],
                "vector_index": index,
                "status": chunk["status"]
            }
            for index, chunk in enumerate(current_chunks)
        ]
    }

    with EMBEDDING_MANIFEST_FILE.open(
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            embedding_manifest,
            file,
            indent=4,
            ensure_ascii=False
        )

    # Build FAISS index.
    dimension = vectors.shape[1]

    faiss_index = faiss.IndexFlatIP(
        dimension
    )

    faiss_index.add(vectors)

    faiss.write_index(
        faiss_index,
        str(FAISS_FILE)
    )

    # Save retrieval manifest.
    retrieval_manifest = {
        "model_name": MODEL_NAME,
        "embedding_dimension": int(dimension),
        "index_type": "IndexFlatIP",
        "similarity": "cosine_similarity_for_normalized_vectors",
        "document_filter": "current_only",
        "text_source": "complete_searchable_text",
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

    print("\n===================================")
    print("GRID SENSE SEARCH INDEX CREATED")
    print("===================================")

    print("Original chunks:", len(all_chunks))
    print("Current chunks:", len(current_chunks))
    print("Vector dimensions:", dimension)
    print("FAISS vectors:", faiss_index.ntotal)

    print("Vectors saved:", VECTORS_FILE)
    print("Embedding manifest:", EMBEDDING_MANIFEST_FILE)
    print("FAISS index:", FAISS_FILE)
    print("Retrieval manifest:", RETRIEVAL_MANIFEST_FILE)

    return faiss_index, current_chunks


# =========================================================
# 6. LOAD SEARCH RESOURCES
# =========================================================

def load_search_resources():

    if not FAISS_FILE.exists():
        raise FileNotFoundError(
            "FAISS index missing. Build the index first."
        )

    if not RETRIEVAL_MANIFEST_FILE.exists():
        raise FileNotFoundError(
            "Retrieval manifest missing."
        )

    print("Loading FAISS index...")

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
            "Embedding model mismatch."
        )

    chunks = manifest["chunks"]

    if faiss_index.ntotal != len(chunks):
        raise ValueError(
            "FAISS vector count does not match chunks."
        )

    print("Loading embedding model...")

    model = SentenceTransformer(MODEL_NAME)

    # BM25 uses exactly the same searchable text as FAISS.
    tokenized_corpus = [
        tokenize(get_searchable_text(chunk))
        for chunk in chunks
    ]

    if any(not tokens for tokens in tokenized_corpus):
        raise ValueError(
            "Empty searchable text found in BM25 corpus."
        )

    bm25 = BM25Okapi(tokenized_corpus)

    print("Search resources loaded successfully.")

    return (
        faiss_index,
        chunks,
        model,
        bm25
    )


# =========================================================
# 7. DENSE SEARCH
# =========================================================

def dense_search(
    query_vector,
    faiss_index,
    chunks,
    top_k
):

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


# =========================================================
# 8. KEYWORD SEARCH
# =========================================================

def keyword_search(
    query,
    bm25,
    chunks,
    top_k
):

    query_tokens = tokenize(query)

    if not query_tokens:
        return []

    scores = bm25.get_scores(query_tokens)

    ranked_indices = np.argsort(scores)[::-1]

    results = []

    for index in ranked_indices:

        score = float(scores[index])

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


# =========================================================
# 9. RECIPROCAL RANK FUSION
# =========================================================

def reciprocal_rank_fusion(
    dense_results,
    keyword_results,
    k=RRF_K
):

    combined = {}

    # Dense results.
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

    # Keyword results.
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


# =========================================================
# 10. COMPLETE HYBRID SEARCH
# =========================================================

def search_documents(
    query,
    faiss_index,
    chunks,
    model,
    bm25,
    top_k=DEFAULT_TOP_K
):

    if not query or not query.strip():
        raise ValueError(
            "Query cannot be empty."
        )

    # Create query embedding.
    query_vector = model.encode(
        query,
        convert_to_numpy=True,
        normalize_embeddings=True
    )

    # FAISS retrieval.
    dense_results = dense_search(
        query_vector,
        faiss_index,
        chunks,
        top_k=top_k
    )

    # BM25 retrieval.
    keyword_results = keyword_search(
        query,
        bm25,
        chunks,
        top_k=top_k
    )

    # Combine both retrieval methods.
    final_results = reciprocal_rank_fusion(
        dense_results,
        keyword_results
    )

    return final_results[:top_k]


# =========================================================
# 11. OPTIONAL RETRIEVAL TEST
# =========================================================

if __name__ == "__main__":

    faiss_index, chunks, model, bm25 = (
        load_search_resources()
    )

    question = (
        "What steps must be followed before and after "
        "re-energising a feeder following a trip?"
    )

    results = search_documents(
        query=question,
        faiss_index=faiss_index,
        chunks=chunks,
        model=model,
        bm25=bm25,
        top_k=10
    )

    print("\n========== RETRIEVAL RESULTS ==========\n")

    for rank, result in enumerate(
        results,
        start=1
    ):

        chunk = result["chunk"]

        print(f"\n---------- RESULT {rank} ----------")
        print("Document:", chunk["document_id"])
        print("Version:", chunk["version"])
        print("Status:", chunk["status"])
        print("Section:", chunk.get("section_heading"))
        print("Page:", chunk["page_numbers"])
        print("RRF score:", result["rrf_score"])
        print("Dense rank:", result["dense_rank"])
        print("BM25 rank:", result["bm25_rank"])
        print("Text:", chunk["text"])

    print("\n======================================\n")
