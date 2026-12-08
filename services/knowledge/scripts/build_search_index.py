
from app.services.hybrid_retrieval import build_search_index


if __name__ == "__main__":
    print("Building GridSense hybrid search index...")

    build_search_index()

    print("\nIndex building finished.")
