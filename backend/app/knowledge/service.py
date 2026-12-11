"""Knowledge retrieval and grounded extractive answer service (CC-10)."""

import re
from dataclasses import replace
from typing import Literal

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.enums import AuditAction
from app.knowledge import repository
from app.knowledge.config import get_knowledge_settings
from app.knowledge.embed import Embedder
from app.knowledge.generate import AnswerGenerator, ExtractiveOnlyGenerator
from app.knowledge.repository import RetrievedChunk
from app.knowledge.schemas import RagCitation, RagQueryRequest, RagQueryResponse
from app.users.models import User

NOT_FOUND_ANSWER = "This is not in the documents you can access."
_WHITESPACE_RE = re.compile(r"\s+")


def _make_snippet(text: str, limit: int = 240) -> str:
    cleaned = _WHITESPACE_RE.sub(" ", text).strip()
    if len(cleaned) <= limit:
        return cleaned
    return f"{cleaned[: limit - 1].rstrip()}…"


def build_extractive_answer(chunks: list[RetrievedChunk]) -> str:
    """Compose a concise verbatim answer citing [1]..[n] from retrieved chunks."""
    if not chunks:
        return NOT_FOUND_ANSWER
    primary = _make_snippet(chunks[0].text, limit=320)
    if len(chunks) > 1 and chunks[1].version_id != chunks[0].version_id:
        secondary = _make_snippet(chunks[1].text, limit=200)
        return f"{primary} [1]\n\n{secondary} [2]"
    return f"{primary} [1]"


def _passes_relevance_gate(
    hits: list[RetrievedChunk],
    *,
    mode: Literal["hybrid", "keyword"],
    min_kw_sim: float,
) -> bool:
    if not hits:
        return False
    top = hits[0]
    if mode == "keyword":
        return top.kw_score >= min_kw_sim
    return top.vec_sim >= 0.50 or top.kw_score >= min_kw_sim


async def query_knowledge(
    db: AsyncSession,
    *,
    user: User,
    body: RagQueryRequest,
    embedder: Embedder | None,
    generator: AnswerGenerator | None = None,
    path: str,
    method: str,
) -> RagQueryResponse:
    """Execute permission-filtered RAG retrieval and return grounded citations."""
    settings = get_knowledge_settings()
    strategy = body.strategy or settings.chunk_strategy
    requested_mode = body.mode or settings.rag_mode

    await repository.validate_scope(
        db,
        user=user,
        contract_id=body.contract_id,
        supplier_id=body.supplier_id,
        path=path,
        method=method,
    )

    await repository.set_rls_context(db, user)

    can_vector = (
        requested_mode == "hybrid"
        and embedder is not None
        and await repository.has_vector_column(db)
    )
    active_mode: Literal["hybrid", "keyword"] = "hybrid" if can_vector else "keyword"

    kw_hits = await repository.search_keyword_top_k(
        db,
        user=user,
        question=body.question,
        strategy=strategy,
        contract_id=body.contract_id,
        supplier_id=body.supplier_id,
        limit=20,
    )

    if active_mode == "hybrid" and embedder is not None:
        query_vec = embedder.query_embed(body.question)
        vec_hits = await repository.search_vector_top_k(
            db,
            user=user,
            query_vec=query_vec,
            strategy=strategy,
            contract_id=body.contract_id,
            supplier_id=body.supplier_id,
            limit=20,
        )
        top_hits = repository.merge_rrf(vec_hits, kw_hits, top_k=5)
    else:
        top_hits = [replace(c, rrf_score=c.kw_score) for c in kw_hits[:5]]

    if not _passes_relevance_gate(
        top_hits, mode=active_mode, min_kw_sim=settings.rag_keyword_min_sim
    ):
        record_audit_event(
            db,
            entity_type="KNOWLEDGE",
            entity_id=body.contract_id or body.supplier_id or user.id,
            contract_id=body.contract_id,
            action=AuditAction.RAG_QUERY,
            actor_user_id=user.id,
            details={
                "question_length": len(body.question),
                "result_count": 0,
                "chunk_ids": [],
                "mode": active_mode,
                "answer_kind": "extractive",
            },
        )
        await db.commit()
        return RagQueryResponse(
            found=False,
            mode=active_mode,
            answer=NOT_FOUND_ANSWER,
            answer_kind="extractive",
            citations=[],
        )

    citations = [
        RagCitation(
            n=idx,
            source_kind=hit.source_kind,
            contract_id=hit.contract_id,
            contract_ref=hit.contract_ref,
            document_id=hit.document_id,
            title=hit.title,
            owner_label=hit.owner_label,
            version_id=hit.version_id,
            version_no=hit.version_no,
            version_status=hit.version_status,
            page_no=hit.page_no,
            section=hit.section,
            snippet=_make_snippet(hit.text),
            score=round(hit.rrf_score, 4),
        )
        for idx, hit in enumerate(top_hits, start=1)
    ]

    extractive = build_extractive_answer(top_hits)
    active_gen = generator or ExtractiveOnlyGenerator()
    gen_result = await active_gen.generate(body.question, top_hits, extractive)

    record_audit_event(
        db,
        entity_type="KNOWLEDGE",
        entity_id=body.contract_id or body.supplier_id or user.id,
        contract_id=body.contract_id,
        action=AuditAction.RAG_QUERY,
        actor_user_id=user.id,
        details={
            "question_length": len(body.question),
            "result_count": len(citations),
            "chunk_ids": [str(h.chunk_id) for h in top_hits],
            "mode": active_mode,
            "answer_kind": gen_result.answer_kind,
        },
    )
    await db.commit()

    return RagQueryResponse(
        found=True,
        mode=active_mode,
        answer=gen_result.text,
        answer_kind=gen_result.answer_kind,
        reason=gen_result.reason,
        citations=citations,
    )
