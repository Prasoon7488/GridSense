
from fastapi import FastAPI
from contextlib import asynccontextmanager
from app.api.v1.knowledge import router as knowledge_router


@asynccontextmanager
async def lifespan(app: FastAPI):

    print("Starting GridSense Knowledge Service")

    # Later we will load:
    # 1. Document metadata
    # 2. Embedding model
    # 3. Vector index
    # 4. Keyword index

    app.state.index_version = "v1"

    yield

    print("Shutting down Knowledge Service")


def create_app():

    app = FastAPI(
        title="GridSense Knowledge Service",
        description="RAG-based technical knowledge assistant",
        version="1.0.0",
        lifespan=lifespan
    )

    app.include_router(knowledge_router)

    @app.get("/health")
    def health():
        return {
            "status": "alive",
            "service": "knowledge"
        }

    @app.get("/ready")
    def ready():
        return {
            "status": "ready"
        }

    @app.get("/index-info")
    def index_info():
        return {
            "index_version": app.state.index_version,
            "service": "knowledge"
        }

    return app


app = create_app()

from services.access import protect
protect(app, "knowledge")
