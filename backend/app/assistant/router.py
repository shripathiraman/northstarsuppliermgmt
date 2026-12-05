"""FastAPI router for POST /api/v1/assistant/turn (CC-11)."""

from fastapi import APIRouter, Depends, Request

from app.assistant.schemas import AssistantTurnRequest, AssistantTurnResponse
from app.auth.dependencies import get_current_user
from app.core.exceptions import AppError
from app.users.models import User

router = APIRouter(prefix="/assistant", tags=["Assistant"])


@router.post("/turn", response_model=AssistantTurnResponse)
async def assistant_turn(
    body: AssistantTurnRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
) -> AssistantTurnResponse:
    """Handle one conversational assistant turn (stub until CC-11 T3)."""
    raise AppError(501, "NOT_IMPLEMENTED", "Assistant turn endpoint not wired yet.")
