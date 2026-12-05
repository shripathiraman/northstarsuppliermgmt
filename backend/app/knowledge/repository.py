"""SQL retrieval repository for hybrid (pgvector + pg_trgm) and keyword RAG (CC-10)."""

import logging
import re
import uuid
from dataclasses import dataclass, replace

from sqlalchemy import and_, case, func, literal, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.auth.config import get_auth_settings
from app.contracts.models import Contract, ContractVersion
from app.contracts.repository import visibility_predicate
from app.core.audit import record_permission_denied
from app.core.database import escape_like
from app.core.enums import (
    DocumentOwnerType,
    DocumentSourceKind,
    DocumentStatus,
    VersionStatus,
)
from app.core.exceptions import AppError
from app.documents.models import Document, DocumentVersion
from app.documents.repository import document_visibility_predicate
from app.knowledge.models import DocumentChunk
from app.suppliers.models import Supplier
from app.users.models import User

logger = logging.getLogger(__name__)
_QUERY_TOKEN_RE = re.compile(r"[a-z0-9]{3,}")
_STOPWORDS = frozenset(
    {
        "the",
        "and",
        "for",
        "are",
        "with",
        "that",
        "this",
        "from",
        "what",
        "when",
        "where",
        "which",
        "who",
        "how",
        "does",
        "can",
        "you",
        "about",
        "into",
        "any",
        "our",
        "all",
    }
)


@dataclass(frozen=True, slots=True)
class RetrievedChunk:
    """Chunk row with resolved source metadata and retrieval scores."""

    chunk_id: uuid.UUID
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
    text: str
    is_confidential: bool
    vec_sim: float = 0.0
    kw_score: float = 0.0
    rrf_score: float = 0.0


async def validate_scope(
    db: AsyncSession,
    *,
    user: User,
    contract_id: uuid.UUID | None,
    supplier_id: uuid.UUID | None,
    path: str,
    method: str,
) -> None:
    """Verify optional contract_id / supplier_id scope is visible (else 404 + audit)."""
    if contract_id is not None:
        visible = await db.scalar(
            select(Contract.id).where(Contract.id == contract_id, visibility_predicate(user))
        )
        if visible is None:
            exists_at_all = await db.scalar(select(Contract.id).where(Contract.id == contract_id))
            if exists_at_all is not None:
                await record_permission_denied(
                    db,
                    actor=user,
                    method=method,
                    path=path,
                    status_code=404,
                    error_code="CONTRACT_NOT_FOUND",
                    reason="Contract is not visible to the current user",
                    entity_type="CONTRACT",
                    entity_id=contract_id,
                    contract_id=contract_id,
                )
            raise AppError(404, "CONTRACT_NOT_FOUND", "Contract not found.")

    if supplier_id is not None:
        sup_exists = await db.scalar(select(Supplier.id).where(Supplier.id == supplier_id))
        if sup_exists is None:
            raise AppError(404, "SUPPLIER_NOT_FOUND", "Supplier not found.")


async def set_rls_context(db: AsyncSession, user: User) -> None:
    """Bind transaction-local app.user_id and app.visibility_mode for PostgreSQL RLS."""
    vis_mode = get_auth_settings().visibility_mode
    await db.execute(
        text(
            "SELECT set_config('app.user_id', :uid, true), "
            "set_config('app.visibility_mode', :vmode, true)"
        ),
        {"uid": str(user.id), "vmode": vis_mode},
    )


async def has_vector_column(db: AsyncSession) -> bool:
    """Return True if document_chunks.embedding column exists in PostgreSQL."""
    res = await db.scalar(
        text(
            "SELECT 1 FROM information_schema.columns "
            "WHERE table_schema = 'northstar' AND table_name = 'document_chunks' "
            "AND column_name = 'embedding'"
        )
    )
    return bool(res)


def _base_visibility_query(
    user: User,
    *,
    strategy: str,
    contract_id: uuid.UUID | None,
    supplier_id: uuid.UUID | None,
):
    cv2 = aliased(ContractVersion)
    doc_contract = aliased(Contract)
    contract_sup = aliased(Supplier)
    doc_sup = aliased(Supplier)

    active_cv_id = (
        select(cv2.id)
        .where(
            cv2.contract_id == Contract.id,
            cv2.version_status != VersionStatus.SUPERSEDED,
        )
        .order_by(
            case(
                (cv2.is_signed.is_(True), 1),
                (cv2.version_status == VersionStatus.APPROVED, 2),
                else_=3,
            ).asc(),
            cv2.version_no.desc(),
        )
        .limit(1)
        .correlate(Contract)
        .scalar_subquery()
    )

    source_ok = or_(
        and_(
            DocumentChunk.source_kind == DocumentSourceKind.CONTRACT_VERSION,
            ContractVersion.id == active_cv_id,
            visibility_predicate(user),
        ),
        and_(
            DocumentChunk.source_kind == DocumentSourceKind.DOCUMENT_VERSION,
            DocumentVersion.superseded_at.is_(None),
            Document.status == DocumentStatus.ACTIVE,
            document_visibility_predicate(user),
        ),
    )

    filters = [DocumentChunk.chunk_strategy == strategy, source_ok]
    if contract_id is not None:
        filters.append(or_(Contract.id == contract_id, Document.contract_id == contract_id))
    if supplier_id is not None:
        filters.append(
            or_(
                Contract.supplier_id == supplier_id,
                Document.supplier_id == supplier_id,
                doc_contract.supplier_id == supplier_id,
            )
        )

    title_expr = case(
        (
            DocumentChunk.source_kind == DocumentSourceKind.CONTRACT_VERSION,
            Contract.title + literal(" (Agreement)"),
        ),
        else_=Document.title,
    ).label("title")

    owner_label_expr = case(
        (
            DocumentChunk.source_kind == DocumentSourceKind.CONTRACT_VERSION,
            contract_sup.name,
        ),
        (
            Document.owner_type == DocumentOwnerType.CONTRACT,
            doc_contract.contract_ref,
        ),
        (
            Document.owner_type == DocumentOwnerType.SUPPLIER,
            doc_sup.name,
        ),
        else_=literal("Northstar Library"),
    ).label("owner_label")

    version_status_expr = case(
        (
            DocumentChunk.source_kind == DocumentSourceKind.CONTRACT_VERSION,
            case(
                (ContractVersion.is_signed.is_(True), literal("SIGNED")),
                (ContractVersion.version_status == VersionStatus.APPROVED, literal("APPROVED")),
                else_=literal("DRAFT"),
            ),
        ),
        else_=literal("ACTIVE"),
    ).label("version_status")

    is_conf_expr = case(
        (DocumentChunk.source_kind == DocumentSourceKind.CONTRACT_VERSION, Contract.confidential),
        (Document.owner_type == DocumentOwnerType.CONTRACT, doc_contract.confidential),
        else_=literal(False),
    ).label("is_confidential")

    stmt = (
        select(
            DocumentChunk.id.label("chunk_id"),
            DocumentChunk.source_kind,
            func.coalesce(Contract.id, Document.contract_id).label("contract_id"),
            func.coalesce(Contract.contract_ref, doc_contract.contract_ref).label("contract_ref"),
            Document.id.label("document_id"),
            title_expr,
            owner_label_expr,
            func.coalesce(ContractVersion.id, DocumentVersion.id).label("version_id"),
            func.coalesce(ContractVersion.version_no, DocumentVersion.version_no).label(
                "version_no"
            ),
            version_status_expr,
            DocumentChunk.page_no,
            DocumentChunk.section,
            DocumentChunk.text,
            is_conf_expr,
        )
        .select_from(DocumentChunk)
        .outerjoin(ContractVersion, DocumentChunk.contract_version_id == ContractVersion.id)
        .outerjoin(Contract, ContractVersion.contract_id == Contract.id)
        .outerjoin(contract_sup, Contract.supplier_id == contract_sup.id)
        .outerjoin(DocumentVersion, DocumentChunk.document_version_id == DocumentVersion.id)
        .outerjoin(Document, DocumentVersion.document_id == Document.id)
        .outerjoin(doc_contract, Document.contract_id == doc_contract.id)
        .outerjoin(doc_sup, Document.supplier_id == doc_sup.id)
        .where(*filters)
    )
    return stmt


def _row_to_chunk(row, *, vec_sim: float = 0.0, kw_score: float = 0.0) -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id=row["chunk_id"],
        source_kind=row["source_kind"],
        contract_id=row["contract_id"],
        contract_ref=row["contract_ref"],
        document_id=row["document_id"],
        title=row["title"],
        owner_label=row["owner_label"] or "Northstar",
        version_id=row["version_id"],
        version_no=int(row["version_no"]),
        version_status=row["version_status"],
        page_no=row["page_no"],
        section=row["section"],
        text=row["text"],
        is_confidential=bool(row["is_confidential"]),
        vec_sim=vec_sim,
        kw_score=kw_score,
    )


def _extract_query_tokens(question: str) -> list[str]:
    tokens = [t for t in _QUERY_TOKEN_RE.findall(question.lower()) if t not in _STOPWORDS]
    # Deduplicate preserving order
    return list(dict.fromkeys(tokens))[:8]


async def search_vector_top_k(
    db: AsyncSession,
    *,
    user: User,
    query_vec: list[float],
    strategy: str,
    contract_id: uuid.UUID | None,
    supplier_id: uuid.UUID | None,
    limit: int = 20,
) -> list[RetrievedChunk]:
    """Run cosine-similarity vector retrieval inside SQL with visibility and K5 filters."""
    dist_expr = DocumentChunk.embedding.cosine_distance(query_vec)
    sim_expr = (literal(1.0) - dist_expr).label("vec_sim")
    stmt = (
        _base_visibility_query(
            user, strategy=strategy, contract_id=contract_id, supplier_id=supplier_id
        )
        .add_columns(sim_expr)
        .where(DocumentChunk.embedding.is_not(None))
        .order_by(dist_expr.asc())
        .limit(limit)
    )
    rows = (await db.execute(stmt)).mappings().all()
    return [_row_to_chunk(r, vec_sim=float(r["vec_sim"] or 0.0)) for r in rows]


async def search_keyword_top_k(
    db: AsyncSession,
    *,
    user: User,
    question: str,
    strategy: str,
    contract_id: uuid.UUID | None,
    supplier_id: uuid.UUID | None,
    limit: int = 20,
) -> list[RetrievedChunk]:
    """Run pg_trgm + token match keyword retrieval inside SQL with visibility and K5 filters."""
    trgm_expr = func.greatest(
        func.northstar.word_similarity(question, DocumentChunk.text),
        func.northstar.similarity(question, DocumentChunk.text),
    )
    tokens = _extract_query_tokens(question)
    if tokens:
        token_hits = sum(
            # Tokens are [a-z0-9] only; escaping is defence in depth (CC-14 D10).
            case((DocumentChunk.text.ilike(f"%{escape_like(tok)}%", escape="\\"), 1), else_=0)
            for tok in tokens
        )
        token_ratio = token_hits / literal(float(len(tokens)))
        score_expr = (trgm_expr * literal(0.6) + token_ratio * literal(0.4)).label("kw_score")
    else:
        score_expr = trgm_expr.label("kw_score")

    stmt = (
        _base_visibility_query(
            user, strategy=strategy, contract_id=contract_id, supplier_id=supplier_id
        )
        .add_columns(score_expr)
        .order_by(score_expr.desc())
        .limit(limit)
    )
    rows = (await db.execute(stmt)).mappings().all()
    return [_row_to_chunk(r, kw_score=float(r["kw_score"] or 0.0)) for r in rows]


def merge_rrf(
    vec_hits: list[RetrievedChunk],
    kw_hits: list[RetrievedChunk],
    *,
    top_k: int = 5,
    rrf_k: int = 60,
) -> list[RetrievedChunk]:
    """Merge vector and keyword ranked lists via Reciprocal Rank Fusion."""
    merged: dict[uuid.UUID, RetrievedChunk] = {}
    scores: dict[uuid.UUID, float] = {}

    for rank, item in enumerate(vec_hits, start=1):
        merged[item.chunk_id] = item
        scores[item.chunk_id] = scores.get(item.chunk_id, 0.0) + 1.0 / (rrf_k + rank)

    for rank, item in enumerate(kw_hits, start=1):
        existing = merged.get(item.chunk_id)
        if existing is None:
            merged[item.chunk_id] = item
        else:
            merged[item.chunk_id] = replace(existing, kw_score=item.kw_score)
        scores[item.chunk_id] = scores.get(item.chunk_id, 0.0) + 1.0 / (rrf_k + rank)

    ranked_ids = sorted(scores.keys(), key=lambda cid: scores[cid], reverse=True)[:top_k]
    return [replace(merged[cid], rrf_score=scores[cid]) for cid in ranked_ids]
