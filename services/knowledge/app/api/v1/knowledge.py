
from fastapi import APIRouter, HTTPException

from groq import (
    APIError,
    APIConnectionError,
    APITimeoutError
)

from app.schemas.knowledge import (
    AskRequest,
    AskResponse
)

from app.core.groq_client import MissingGroqKey
from app.services.rag_service import ask_knowledge


router = APIRouter(
    prefix="/api/v1",
    tags=["Knowledge"]
)


@router.post(
    "/ask",
    response_model=AskResponse
)
def ask(request: AskRequest):

    # This first implementation supports an empty
    # filters object. Do not silently ignore filters.
    if request.filters:
        raise HTTPException(
            status_code=400,
            detail={
                "code": "UNSUPPORTED_FILTERS",
                "message": (
                    "Document filters are not implemented yet. "
                    "Please send an empty filters object."
                )
            }
        )

    try:

        result = ask_knowledge(
            request.question
        )

        return AskResponse(**result)

    except MissingGroqKey as error:
        raise HTTPException(status_code=503, detail={
            "code": "MISSING_GROQ_KEY", "message": str(error)
        }) from error

    except ValueError as error:

        raise HTTPException(
            status_code=502,
            detail={
                "code": "INVALID_RAG_RESPONSE",
                "message": str(error)
            }
        )

    except (
        APIConnectionError,
        APITimeoutError,
        APIError
    ):

        raise HTTPException(
            status_code=502,
            detail={
                "code": "LLM_PROVIDER_ERROR",
                "message": (
                    "The Groq answer-generation service "
                    "is currently unavailable."
                )
            }
        )

    except Exception:

        # Avoid exposing internal implementation details.
        raise HTTPException(
            status_code=500,
            detail={
                "code": "KNOWLEDGE_SERVICE_ERROR",
                "message": (
                    "The Knowledge service could not "
                    "process the question."
                )
            }
        )
