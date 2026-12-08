
from app.services import rag_service

# Load the existing FAISS, BM25 and embedding resources
rag_service.initialize_rag_resources()

question = (
    "What steps must be followed before and after "
    "re-energising a feeder following a trip?"
)

# Retrieve relevant chunks
results = rag_service.search_documents(
    query=question,
    faiss_index=rag_service.faiss_index,
    chunks=rag_service.chunks,
    model=rag_service.embedding_model,
    bm25=rag_service.bm25,
    top_k=10
)

print("\n========== RETRIEVED CHUNKS ==========\n")

if not results:
    print("No chunks retrieved.")

for i, result in enumerate(results, start=1):
    chunk = result["chunk"]

    print(f"\n---------- RESULT {i} ----------")
    print("Document:", chunk.get("document_id"))
    print("Version:", chunk.get("version"))
    print("Status:", chunk.get("status"))
    print("Page:", chunk.get("page_numbers"))
    print("Score:", result.get("rrf_score"))
    print("Text:", chunk.get("text"))

print("\n=====================================\n")
