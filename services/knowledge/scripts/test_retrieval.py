
from app.services.hybrid_retrieval import (
    load_search_resources,
    search_documents
)


def print_results(query, results):

    print("\n" + "=" * 75)
    print("QUESTION:", query)
    print("=" * 75)

    if not results:
        print("No relevant chunks found.")
        return

    for rank, result in enumerate(results, start=1):

        chunk = result["chunk"]

        print("\nRank:", rank)

        print("Document:", chunk["document_id"])
        print("Version:", chunk["version"])
        print("Status:", chunk["status"])

        print("Section:", chunk["section_path"])
        print("Pages:", chunk["page_numbers"])

        print("RRF score:", round(result["rrf_score"], 5))
        print("Dense score:", result["dense_score"])
        print("BM25 score:", result["bm25_score"])

        print("\nText:")
        print(chunk["text"][:800])

        print("-" * 75)


if __name__ == "__main__":

    print("Loading GridSense retrieval resources...")

    faiss_index, chunks, model, bm25 = (
        load_search_resources()
    )

    print("Retrieval resources loaded.")
    print("Searchable chunks:", len(chunks))

    test_questions = [

        "What should I do when a transformer is overloaded?",

        "What is the threshold for transformer loading?",

        "What should the control room do when a feeder trips?",

        "What should happen if a safety hazard is reported?",

        "How quickly should a safety crew be dispatched?",

        "How long should customers be notified before planned maintenance?",

        "What should an engineer check during transformer maintenance?",

        "What is the process for suspected meter tampering?"

    ]

    for question in test_questions:

        results = search_documents(
            query=question,
            faiss_index=faiss_index,
            chunks=chunks,
            model=model,
            bm25=bm25,
            top_k=5
        )

        print_results(
            question,
            results
        )
