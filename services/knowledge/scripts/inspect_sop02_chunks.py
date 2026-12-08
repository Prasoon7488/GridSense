
from app.services.hybrid_retrieval import load_search_resources

print("\nLoading GridSense chunks...\n")

faiss_index, chunks, model, bm25 = load_search_resources()

print("Total searchable chunks:", len(chunks))

print("\n========== ALL SOP-02 CHUNKS ==========\n")

found = 0

for chunk in chunks:

    document_id = chunk.get("document_id", "")

    if "SOP-02" not in document_id.upper():
        continue

    found += 1

    print("\n----------------------------------------")

    print("Chunk ID:", chunk.get("chunk_id"))
    print("Document:", document_id)
    print("Version:", chunk.get("version"))
    print("Status:", chunk.get("status"))

    print("Section path:", chunk.get("section_path"))

    print("Section heading:", chunk.get("section_heading"))

    print("Page:", chunk.get("page_numbers"))

    print("Actual text:", chunk.get("text"))

    print("----------------------------------------")

print("\nTotal SOP-02 chunks found:", found)
print("\n========================================")
