"""Version-selection (K5) tests for RAG retrieval (CC-10 T4)."""

import httpx
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.contracts.models import Contract, ContractVersion
from app.core.enums import DocumentSourceKind
from app.documents.models import DocumentText
from app.knowledge.embed import get_embedder
from app.knowledge.ingest import ingest_version
from app.main import app
from tests.fakes import FakeEmbedder


async def test_ac_20_k5_excludes_superseded_v2_and_cites_v3(
    client: httpx.AsyncClient,
    db_session: AsyncSession,
    auth_headers,
) -> None:
    fake = FakeEmbedder()
    app.dependency_overrides[get_embedder] = lambda: fake

    c1 = await db_session.scalar(select(Contract).where(Contract.contract_ref == "NS-2026-0001"))
    assert c1 is not None
    v2 = await db_session.scalar(
        select(ContractVersion).where(
            ContractVersion.contract_id == c1.id, ContractVersion.version_no == 2
        )
    )
    v3 = await db_session.scalar(
        select(ContractVersion).where(
            ContractVersion.contract_id == c1.id, ContractVersion.version_no == 3
        )
    )
    assert v2 is not None and v3 is not None

    for ver, days in ((v2, 60), (v3, 90)):
        await db_session.execute(
            delete(DocumentText).where(
                DocumentText.source_kind == DocumentSourceKind.CONTRACT_VERSION,
                DocumentText.contract_version_id == ver.id,
            )
        )
        db_session.add(
            DocumentText(
                source_kind=DocumentSourceKind.CONTRACT_VERSION,
                contract_version_id=ver.id,
                page_no=1,
                section="§Notice",
                text=f"Apex IT Services Support Renewal Notice Period: {days} days before expiry.",
            )
        )
        await db_session.flush()
        await ingest_version(
            db_session,
            source_kind=DocumentSourceKind.CONTRACT_VERSION,
            version_id=ver.id,
            embedder=fake,
        )

    res = await client.post(
        "/api/v1/rag/query",
        json={"question": "What is the notice period for Apex Support Renewal?", "contract_id": str(c1.id)},
        headers=auth_headers("meera.iyer@northstar.test"),
    )
    assert res.status_code == 200
    body = res.json()
    assert body["found"] is True
    assert "90 days" in body["answer"]
    assert "60 days" not in body["answer"]
    contract_cits = [c for c in body["citations"] if c["source_kind"] == "CONTRACT_VERSION"]
    assert contract_cits
    assert all(c["version_no"] == 3 for c in contract_cits)


async def test_ac_20_k5_prefers_signed_and_approved_over_draft(
    client: httpx.AsyncClient,
    db_session: AsyncSession,
    auth_headers,
) -> None:
    fake = FakeEmbedder()
    app.dependency_overrides[get_embedder] = lambda: fake

    # C5 has v1 APPROVED + is_signed=True
    c5 = await db_session.scalar(select(Contract).where(Contract.contract_ref == "NS-2026-0005"))
    assert c5 is not None
    c5_v1 = await db_session.scalar(
        select(ContractVersion).where(ContractVersion.contract_id == c5.id)
    )
    assert c5_v1 is not None
    await ingest_version(
        db_session,
        source_kind=DocumentSourceKind.CONTRACT_VERSION,
        version_id=c5_v1.id,
        embedder=fake,
    )

    res = await client.post(
        "/api/v1/rag/query",
        json={"question": "Meridian Cleaning agreement notice period", "contract_id": str(c5.id)},
        headers=auth_headers("admin@northstar.test"),
    )
    assert res.status_code == 200
    body = res.json()
    assert body["found"] is True
    assert body["citations"][0]["version_status"] == "SIGNED"

    # C2 has v1 APPROVED and v2 DRAFT -> K5 selects v1 APPROVED
    c2 = await db_session.scalar(select(Contract).where(Contract.contract_ref == "NS-2026-0002"))
    assert c2 is not None
    for v in (
        await db_session.scalars(select(ContractVersion).where(ContractVersion.contract_id == c2.id))
    ).all():
        await ingest_version(
            db_session,
            source_kind=DocumentSourceKind.CONTRACT_VERSION,
            version_id=v.id,
            embedder=fake,
        )
    res_c2 = await client.post(
        "/api/v1/rag/query",
        json={"question": "Orbit Courier SLA notice period", "contract_id": str(c2.id)},
        headers=auth_headers("admin@northstar.test"),
    )
    assert res_c2.status_code == 200
    body_c2 = res_c2.json()
    assert body_c2["found"] is True
    assert all(c["version_no"] == 1 and c["version_status"] == "APPROVED" for c in body_c2["citations"])
