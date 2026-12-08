
from pydantic import BaseModel, Field
from typing import Optional


class AskRequest(BaseModel):

    question: str = Field(
        min_length=3,
        max_length=2000
    )

    filters: dict = Field(
        default_factory=dict
    )


class Citation(BaseModel):

    document: str
    version: Optional[str] = None

    section: str

    page: int

    score: float

    snippet: str


class AskResponse(BaseModel):

    answer: str

    refused: bool

    reason: Optional[str] = None

    citations: list[Citation] = Field(
        default_factory=list
    )

    index_version: str
