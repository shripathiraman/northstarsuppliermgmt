"""Orchestration service for POST /api/v1/assistant/turn (CC-11 T3)."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.assistant.router_groq import AssistantRouter
from app.assistant.schemas import (
    AssistantToolCall,
    AssistantTurnRequest,
    AssistantTurnResponse,
)
from app.assistant.tools import execute_tool
from app.contracts.repository import require_visible_contract
from app.core.audit import record_audit_event
from app.core.enums import AuditAction
from app.core.exceptions import AppError
from app.knowledge.embed import Embedder
from app.knowledge.generate import AnswerGenerator
from app.suppliers.models import Supplier
from app.users.models import User


async def handle_assistant_turn(
    db: AsyncSession,
    *,
    user: User,
    body: AssistantTurnRequest,
    assistant_router: AssistantRouter,
    embedder: Embedder | None,
    generator: AnswerGenerator,
    path: str,
    method: str,
) -> AssistantTurnResponse:
    """Validate optional scope, route the turn, execute read-only tool, and audit (C7)."""
    if body.scope is not None:
        if body.scope.type == "contract":
            await require_visible_contract(
                db, user, body.scope.id, path=path, method=method
            )
        else:
            sup_exists = await db.scalar(
                select(Supplier.id).where(Supplier.id == body.scope.id)
            )
            if sup_exists is None:
                raise AppError(404, "SUPPLIER_NOT_FOUND", "Supplier not found.")

    decision = await assistant_router.route(body.questions, body.scope)
    result = await execute_tool(
        db,
        user,
        name=decision.tool_name,
        raw_args=decision.args,
        scope=body.scope,
        embedder=embedder,
        generator=generator,
        path=path,
        method=method,
    )

    rewrite_used = decision.standalone_question.strip() != body.questions[-1].strip()
    record_audit_event(
        db,
        entity_type="ASSISTANT",
        entity_id=body.scope.id if body.scope else user.id,
        contract_id=(
            body.scope.id if body.scope and body.scope.type == "contract" else None
        ),
        action=AuditAction.ASSISTANT_TURN,
        actor_user_id=user.id,
        details={
            "route": result.route,
            "router": decision.router,
            "tool_name": result.tool_name,
            "arg_keys": sorted(result.args.keys()),
            "result_count": result.result_count,
            "rewrite_used": rewrite_used,
            "answer_kind": result.rag.answer_kind if result.rag else None,
        },
    )
    await db.commit()

    return AssistantTurnResponse(
        route=result.route,
        router="groq" if decision.router == "groq" else "rules",
        standalone_question=decision.standalone_question,
        tool=AssistantToolCall(name=result.tool_name, args=result.args),
        rag=result.rag,
        data=result.data,
        refusal=result.refusal,
    )
