"""API tests for POST /api/v1/rag/query (CC-10 T2)."""

import uuid

import httpx
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.contracts.models import Contract, ContractVersion
from app.core.audit import AuditEvent
from app.core.enums import AuditAction, DocumentSourceKind
from app.documents.models import Document, DocumentVersion
from app.knowledge.embed import get_embedder
from app.knowledge.ingest import ingest_version
from app.main import app
from tests.fakes import FakeEmbedder


async def _ingest_c1_and_matrix(db_session: AsyncSession, embedder: FakeEmbedder | None) -> Contract:
    c1 = await db_session.scalar(select(Contract).where(Contract.contract_ref == "NS-2026-0001"))
    assert c1 is not None
    versions = (
        await db_session.scalars(
            select(ContractVersion).where(ContractVersion.contract_id == c1.id)
        )
    ).all()
    for v in versions:
        await ingest_version(
            db_session,
            source_kind=DocumentSourceKind.CONTRACT_VERSION,
            version_id=v.id,
            embedder=embedder,
        )
    doc = await db_session.scalar(
        select(Document).where(Document.title == "Delegation matrix 2026 (synthetic)")
    )
    if doc is not None:
        dv = await db_session.scalar(
            select(DocumentVersion).where(DocumentVersion.document_id == doc.id)
        )
        if dv is not None:
            await ingest_version(
                db_session,
                source_kind=DocumentSourceKind.DOCUMENT_VERSION,
                version_id=dv.id,
                embedder=embedder,
            )
    return c1


async def test_ac_20_1_rag_query_hybrid_returns_citations_and_audits(
    client: httpx.AsyncClient,
    db_session: AsyncSession,
    auth_headers,
) -> None:
    fake = FakeEmbedder()
    c1 = await _ingest_c1_and_matrix(db_session, fake)
    app.dependency_overrides[get_embedder] = lambda: fake

    res = await client.post(
        "/api/v1/rag/query",
        json={"question": "What is the notice period for Apex Support Renewal?", "contract_id": str(c1.id)},
        headers=auth_headers("meera.iyer@northstar.test"),
    )
    assert res.status_code == 200
    body = res.json()
    assert body["found"] is True
    assert body["mode"] == "hybrid"
    assert body["answer_kind"] == "extractive"
    assert "[1]" in body["answer"]
    assert len(body["citations"]) >= 1
    cit = body["citations"][0]
    assert cit["contract_ref"] == "NS-2026-0001"
    assert cit["owner_label"]
    assert cit["version_no"] == 3
    assert cit["version_status"] in {"SIGNED", "APPROVED", "DRAFT"}
    assert cit["snippet"]

    # Audit event records length/count/chunk_ids and NEVER the question text
    audit = await db_session.scalar(
        select(AuditEvent)
        .where(AuditEvent.action == AuditAction.RAG_QUERY)
        .order_by(desc(AuditEvent.occurred_at))
    )
    assert audit is not None
    assert audit.details["question_length"] == len("What is the notice period for Apex Support Renewal?")
    assert audit.details["result_count"] == len(body["citations"])
    assert len(audit.details["chunk_ids"]) == len(body["citations"])
    assert "notice period" not in str(audit.details).lower()


async def test_ac_20_keyword_mode_fallback_works_without_embedder(
    client: httpx.AsyncClient,
    db_session: AsyncSession,
    auth_headers,
) -> None:
    await _ingest_c1_and_matrix(db_session, None)
    app.dependency_overrides[get_embedder] = lambda: None

    res = await client.post(
        "/api/v1/rag/query",
        json={"question": "Authority Thresholds EUR 100,000"},
        headers=auth_headers("meera.iyer@northstar.test"),
    )
    assert res.status_code == 200
    body = res.json()
    assert body["found"] is True
    assert body["mode"] == "keyword"
    assert len(body["citations"]) >= 1


async def test_ac_20_not_found_nonsense_question(
    client: httpx.AsyncClient,
    db_session: AsyncSession,
    auth_headers,
) -> None:
    fake = FakeEmbedder()
    await _ingest_c1_and_matrix(db_session, fake)
    app.dependency_overrides[get_embedder] = lambda: fake

    res = await client.post(
        "/api/v1/rag/query",
        json={"question": "xyzzy flubber quantum banana"},
        headers=auth_headers("meera.iyer@northstar.test"),
    )
    assert res.status_code == 200
    assert res.json() == {
        "found": False,
        "mode": "hybrid",
        "answer": "This is not in the documents you can access.",
        "answer_kind": "extractive",
        "reason": None,
        "citations": [],
    }


async def test_ac_20_invisible_contract_scope_returns_404_and_audits_denial(
    client: httpx.AsyncClient,
    db_session: AsyncSession,
    auth_headers,
) -> None:
    c7 = await db_session.scalar(select(Contract).where(Contract.contract_ref == "NS-2026-0007"))
    assert c7 is not None
    app.dependency_overrides[get_embedder] = lambda: FakeEmbedder()

    res_invis = await client.post(
        "/api/v1/rag/query",
        json={"question": "What is the retainer fee?", "contract_id": str(c7.id)},
        headers=auth_headers("meera.iyer@northstar.test"),
    )
    res_unknown = await client.post(
        "/api/v1/rag/query",
        json={"question": "What is the retainer fee?", "contract_id": str(uuid.uuid4())},
        headers=auth_headers("meera.iyer@northstar.test"),
    )
    assert res_invis.status_code == 404
    assert res_unknown.status_code == 404
    assert res_invis.json()["error"]["code"] == res_unknown.json()["error"]["code"] == "CONTRACT_NOT_FOUND"

    denial = await db_session.scalar(
        select(AuditEvent)
        .where(
            AuditEvent.action == AuditAction.PERMISSION_DENIED,
            AuditEvent.contract_id == c7.id,
        )
        .order_by(desc(AuditEvent.occurred_at))
    )
    assert denial is not None
