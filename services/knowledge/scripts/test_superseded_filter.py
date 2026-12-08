
from app.services.hybrid_retrieval import (
    load_search_resources,
    search_documents
)


faiss_index, chunks, model, bm25 = load_search_resources()


questions = [
    "What should happen after a feeder trip?",
    "Can the control room automatically re-energise a feeder?",
    "What should happen if re-energisation fails?"
]


for question in questions:

    results = search_documents(
        query=question,
        faiss_index=faiss_index,
        chunks=chunks,
        model=model,
        bm25=bm25,
        top_k=5
    )

    print("\nQuestion:", question)

    for result in results:

        chunk = result["chunk"]

        print(
            chunk["document_id"],
            chunk["version"],
            chunk["status"]
        )

        assert chunk["status"] == "current"

        assert (
            "SOP-02_feeder_trip_response_v1.0_SUPERSEDED"
            not in chunk["document_id"]
        )

print("\nSuperseded-document filtering tests passed!")
