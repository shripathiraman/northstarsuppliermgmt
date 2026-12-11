"""Pydantic request/response contracts for Northstar Assistant (CC-11)."""

import uuid
from typing import Any, Literal

from pydantic import Field, field_validator

from app.core.schemas import StrictSchema
from app.knowledge.schemas import RagQueryResponse


class AssistantScope(StrictSchema):
    """Optional entity scope passed from the active contract or supplier page."""

    type: Literal["contract", "supplier"]
    id: uuid.UUID


class AssistantTurnRequest(StrictSchema):
    """Request payload for POST /api/v1/assistant/turn (user questions only, never assistant replies)."""

    questions: list[str] = Field(min_length=1, max_length=6)
    scope: AssistantScope | None = None

    @field_validator("questions")
    @classmethod
    def validate_questions(cls, v: list[str]) -> list[str]:
        cleaned: list[str] = []
        for q in v:
            s = q.strip()
            if not (1 <= len(s) <= 500):
                raise ValueError("Each question must be between 1 and 500 characters.")
            cleaned.append(s)
        return cleaned


class AssistantToolCall(StrictSchema):
    """Chosen read-only tool (or refuse pseudo-tool) and its validated arguments."""

    name: str
    args: dict[str, Any]


class AssistantDataResult(StrictSchema):
    """Structured read-only tool payload rendered by the UI (never sent to Groq)."""

    kind: str
    items: list[dict[str, Any]]
    total: int
    link: str | None = None
    message: str | None = None


class AssistantRefusal(StrictSchema):
    """Polite refusal with deep link when user asks to modify data or goes out of scope."""

    reason_code: Literal["WRITE_REQUEST", "OUT_OF_SCOPE"]
    message: str
    link_label: str
    link_path: str


class AssistantTurnResponse(StrictSchema):
    """Response payload for POST /api/v1/assistant/turn."""

    route: Literal["rag", "tool", "refuse"]
    router: Literal["groq", "rules"]
    standalone_question: str
    tool: AssistantToolCall | None = None
    rag: RagQueryResponse | None = None
    data: AssistantDataResult | None = None
    refusal: AssistantRefusal | None = None
