"""Security & leakage tests for RAG retrieval (CC-10 T4)."""

import httpx
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.contracts.models import Contract, ContractVersion
from app.core.enums import DocumentSourceKind, DocumentStatus, DocumentType
from app.documents.models import Document, DocumentText, DocumentVersion
from app.knowledge.embed import get_embedder
from app.knowledge.ingest import ingest_version
from app.main import app
from tests.fakes import FakeEmbedder


async def _ingest_all_with_fake(db_session: AsyncSession) -> FakeEmbedder:
    fake = FakeEmbedder()
    for vid in (await db_session.scalars(select(ContractVersion.id))).all():
        await ingest_version(
            db_session,
            source_kind=DocumentSourceKind.CONTRACT_VERSION,
            version_id=vid,
            embedder=fake,
        )
    for vid in (await db_session.scalars(select(DocumentVersion.id))).all():
        await ingest_version(
            db_session,
            source_kind=DocumentSourceKind.DOCUMENT_VERSION,
            version_id=vid,
            embedder=fake,
        )
    return fake


async def test_ac_20_confidential_c7_attachment_does_not_leak_to_daniel(
    client: httpx.AsyncClient,
    db_session: AsyncSession,
    auth_headers,
) -> None:
    fake = await _ingest_all_with_fake(db_session)
    app.dependency_overrides[get_embedder] = lambda: fake

    c7 = await db_session.scalar(select(Contract).where(Contract.contract_ref == "NS-2026-0007"))
    assert c7 is not None
    c7_doc = await db_session.scalar(select(Document).where(Document.contract_id == c7.id))
    assert c7_doc is not None
    c7_dv = await db_session.scalar(
        select(DocumentVersion).where(DocumentVersion.document_id == c7_doc.id)
    )
    assert c7_dv is not None

    # Ensure distinctive retainer fee phrase is present in C7 attachment text
    await db_session.execute(
        delete(DocumentText).where(
            DocumentText.source_kind == DocumentSourceKind.DOCUMENT_VERSION,
            DocumentText.document_version_id == c7_dv.id,
        )
    )
    db_session.add(
        DocumentText(
            source_kind=DocumentSourceKind.DOCUMENT_VERSION,
            document_version_id=c7_dv.id,
            page_no=1,
            section="§Fees",
            text="Project Aurora confidential scope includes a retainer fee of EUR 18,500 per month.",
        )
    )
    await db_session.flush()
    await ingest_version(
        db_session,
        source_kind=DocumentSourceKind.DOCUMENT_VERSION,
        version_id=c7_dv.id,
        embedder=fake,
    )

    res_leak = await client.post(
        "/api/v1/rag/query",
        json={"question": "Project Aurora 18,500"},
        headers=auth_headers("daniel.weber@northstar.test"),
    )
    res_nonsense = await client.post(
        "/api/v1/rag/query",
        json={"question": "xyzzy flubber quantum banana"},
        headers=auth_headers("daniel.weber@northstar.test"),
    )
    assert res_leak.status_code == 200
    assert res_leak.json() == res_nonsense.json()
    assert "NS-2026-0007" not in res_leak.text
    assert "18,500" not in res_leak.text

    # Admin CAN see C7
    res_admin = await client.post(
        "/api/v1/rag/query",
        json={"question": "Project Aurora 18,500"},
        headers=auth_headers("admin@northstar.test"),
    )
    assert res_admin.status_code == 200
    assert res_admin.json()["found"] is True
    assert any(c["contract_ref"] == "NS-2026-0007" for c in res_admin.json()["citations"])


async def test_ac_20_financial_statement_hidden_from_legal_visible_to_finance(
    client: httpx.AsyncClient,
    db_session: AsyncSession,
    auth_headers,
) -> None:
    fake = await _ingest_all_with_fake(db_session)
    app.dependency_overrides[get_embedder] = lambda: fake

    res_legal = await client.post(
        "/api/v1/rag/query",
        json={"question": "42.5M debt covenant"},
        headers=auth_headers("daniel.weber@northstar.test"),
    )
    assert res_legal.status_code == 200
    assert res_legal.json()["found"] is False

    res_finance = await client.post(
        "/api/v1/rag/query",
        json={"question": "42.5M debt covenant"},
        headers=auth_headers("sofia.marques@northstar.test"),
    )
    assert res_finance.status_code == 200
    assert res_finance.json()["found"] is True


async def test_ac_20_archived_document_never_returned(
    client: httpx.AsyncClient,
    db_session: AsyncSession,
    auth_headers,
) -> None:
    fake = await _ingest_all_with_fake(db_session)
    app.dependency_overrides[get_embedder] = lambda: fake

    fin_doc = await db_session.scalar(
        select(Document).where(Document.doc_type == DocumentType.FINANCIAL_STATEMENT)
    )
    assert fin_doc is not None
    fin_doc.status = DocumentStatus.ARCHIVED
    await db_session.flush()

    res = await client.post(
        "/api/v1/rag/query",
        json={"question": "Vertex Software Audited Financials FY2025"},
        headers=auth_headers("admin@northstar.test"),
    )
    assert res.status_code == 200
    assert not any(c["document_id"] == str(fin_doc.id) for c in res.json()["citations"])
