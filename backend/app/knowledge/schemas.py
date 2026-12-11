"""Pydantic schemas for RAG knowledge queries and citations (CC-10)."""

import uuid
from typing import Literal

from pydantic import Field

from app.core.enums import DocumentSourceKind
from app.core.schemas import StrictSchema


class RagQueryRequest(StrictSchema):
    """Request payload for POST /api/v1/rag/query."""

    question: str = Field(min_length=3, max_length=500)
    contract_id: uuid.UUID | None = None
    supplier_id: uuid.UUID | None = None
    mode: Literal["hybrid", "keyword"] | None = None
    strategy: Literal["structure_recursive", "fixed"] | None = None


class RagCitation(StrictSchema):
    """Single numbered source citation backing a RAG answer."""

    n: int
    source_kind: DocumentSourceKind
    contract_id: uuid.UUID | None
    contract_ref: str | None
    document_id: uuid.UUID | None
    title: str
    owner_label: str
    version_id: uuid.UUID
    version_no: int
    version_status: str
    page_no: int | None
    section: str | None
    snippet: str
    score: float


class RagQueryResponse(StrictSchema):
    """Grounded RAG answer response with numbered citations or explicit not-found."""

    found: bool
    mode: Literal["hybrid", "keyword"]
    answer: str
    answer_kind: Literal["extractive", "generated"]
    reason: str | None = None
    citations: list[RagCitation]
