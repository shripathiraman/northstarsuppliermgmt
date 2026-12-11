"""FastAPI router for POST /api/v1/rag/query (CC-10)."""

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user
from app.core.database import get_db
from app.knowledge import service
from app.knowledge.embed import Embedder, get_embedder
from app.knowledge.generate import AnswerGenerator, get_answer_generator
from app.knowledge.quota import enforce_llm_quota
from app.knowledge.schemas import RagQueryRequest, RagQueryResponse
from app.users.models import User

router = APIRouter(prefix="/rag", tags=["Knowledge"])


@router.post(
    "/query",
    response_model=RagQueryResponse,
    dependencies=[Depends(enforce_llm_quota)],
    responses={429: {"description": "RATE_LIMITED: per-user question limit reached"}},
)
async def rag_query(
    body: RagQueryRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    embedder: Embedder | None = Depends(get_embedder),
    generator: AnswerGenerator = Depends(get_answer_generator),
) -> RagQueryResponse:
    """Query authorized contract and library documents with grounded citations."""
    return await service.query_knowledge(
        db,
        user=current_user,
        body=body,
        embedder=embedder,
        generator=generator,
        path=request.url.path,
        method=request.method,
    )
