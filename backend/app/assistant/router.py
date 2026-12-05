"""FastAPI router for POST /api/v1/assistant/turn (CC-11)."""

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.assistant import service
from app.assistant.router_groq import AssistantRouter, get_assistant_router
from app.assistant.schemas import AssistantTurnRequest, AssistantTurnResponse
from app.auth.dependencies import get_current_user
from app.core.database import get_db
from app.knowledge.embed import Embedder, get_embedder
from app.knowledge.generate import AnswerGenerator, get_answer_generator
from app.knowledge.quota import enforce_llm_quota
from app.users.models import User

router = APIRouter(prefix="/assistant", tags=["Assistant"])


@router.post(
    "/turn",
    response_model=AssistantTurnResponse,
    dependencies=[Depends(enforce_llm_quota)],
    responses={429: {"description": "RATE_LIMITED: per-user question limit reached"}},
)
async def assistant_turn(
    body: AssistantTurnRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    assistant_router: AssistantRouter = Depends(get_assistant_router),
    embedder: Embedder | None = Depends(get_embedder),
    generator: AnswerGenerator = Depends(get_answer_generator),
) -> AssistantTurnResponse:
    """Execute one conversational assistant turn with read-only tools and audit."""
    return await service.handle_assistant_turn(
        db,
        user=current_user,
        body=body,
        assistant_router=assistant_router,
        embedder=embedder,
        generator=generator,
        path=request.url.path,
        method=request.method,
    )
