"""Golden question evaluation tests across strategies and modes (CC-10 T4, AC-20.18)."""

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.contracts.models import ContractVersion
from app.core.enums import DocumentSourceKind
from app.documents.models import DocumentVersion
from app.knowledge.config import get_knowledge_settings
from app.knowledge.embed import Embedder, FastEmbedEmbedder, get_embedder
from app.knowledge.ingest import ingest_version
from app.main import app
from tests.fakes import FakeEmbedder

GOLDEN_SET: list[tuple[str, str, str]] = [
    ("meera.iyer@northstar.test", "What is the notice period for Apex Support Renewal?", "NS-2026-0001"),
    ("admin@northstar.test", "What is the notice period for Orbit Courier SLA?", "NS-2026-0002"),
    ("admin@northstar.test", "Vertex Licence Renewal notice period", "NS-2026-0003"),
    ("admin@northstar.test", "Northwind Hosting master agreement notice period", "NS-2026-0004"),
    ("admin@northstar.test", "Meridian Cleaning facilities agreement notice period", "NS-2026-0005"),
    ("meera.iyer@northstar.test", "Authority Thresholds EUR 100,000 Finance", "Delegation matrix 2026 (synthetic)"),
    ("meera.iyer@northstar.test", "Northstar Master Services Agreement Template Net 30", "Northstar Master Services Agreement template"),
    ("sofia.marques@northstar.test", "Vertex Software Audited Financials FY2025", "Vertex Software Audited Financials FY2025"),
]


async def _ingest_all_strategies(db_session: AsyncSession, embedder: Embedder) -> None:
    cv_ids = (await db_session.scalars(select(ContractVersion.id))).all()
    dv_ids = (await db_session.scalars(select(DocumentVersion.id))).all()
    for strategy in ("structure_recursive", "fixed"):
        for vid in cv_ids:
            await ingest_version(
                db_session,
                source_kind=DocumentSourceKind.CONTRACT_VERSION,
                version_id=vid,
                embedder=embedder,
                strategy=strategy,
            )
        for vid in dv_ids:
            await ingest_version(
                db_session,
                source_kind=DocumentSourceKind.DOCUMENT_VERSION,
                version_id=vid,
                embedder=embedder,
                strategy=strategy,
            )


def _citation_matches(cit: dict, expected: str) -> bool:
    return cit.get("contract_ref") == expected or cit.get("title") == expected


@pytest.mark.parametrize(
    ("strategy", "mode", "min_hit5"),
    [
        ("structure_recursive", "hybrid", 7),
        ("structure_recursive", "keyword", 6),
        ("fixed", "hybrid", 6),
        ("fixed", "keyword", 6),
    ],
)
async def test_ac_20_18_golden_eval(
    client: httpx.AsyncClient,
    db_session: AsyncSession,
    auth_headers,
    strategy: str,
    mode: str,
    min_hit5: int,
) -> None:
    fake = FakeEmbedder()
    await _ingest_all_strategies(db_session, fake)
    app.dependency_overrides[get_embedder] = lambda: fake

    hit1 = 0
    hit5 = 0
    for user_email, question, expected in GOLDEN_SET:
        res = await client.post(
            "/api/v1/rag/query",
            json={"question": question, "mode": mode, "strategy": strategy},
            headers=auth_headers(user_email),
        )
        assert res.status_code == 200
        cits = res.json()["citations"]
        if cits and _citation_matches(cits[0], expected):
            hit1 += 1
        if any(_citation_matches(c, expected) for c in cits[:5]):
            hit5 += 1

    assert hit5 >= min_hit5, f"{strategy}/{mode}: hit@1={hit1}/8, hit@5={hit5}/8 < {min_hit5}/8"


@pytest.mark.slow
@pytest.mark.parametrize(
    ("strategy", "mode", "min_hit5"),
    [
        ("structure_recursive", "hybrid", 7),
        ("structure_recursive", "keyword", 6),
        ("fixed", "hybrid", 6),
        ("fixed", "keyword", 6),
    ],
)
async def test_ac_20_18_golden_eval_real_fastembed(
    client: httpx.AsyncClient,
    db_session: AsyncSession,
    auth_headers,
    strategy: str,
    mode: str,
    min_hit5: int,
) -> None:
    settings = get_knowledge_settings()
    real_embedder = FastEmbedEmbedder(
        model_name=settings.embedding_model,
        cache_dir=settings.fastembed_cache_dir,
    )
    await _ingest_all_strategies(db_session, real_embedder)
    app.dependency_overrides[get_embedder] = lambda: real_embedder

    hit1 = 0
    hit5 = 0
    for user_email, question, expected in GOLDEN_SET:
        res = await client.post(
            "/api/v1/rag/query",
            json={"question": question, "mode": mode, "strategy": strategy},
            headers=auth_headers(user_email),
        )
        assert res.status_code == 200
        cits = res.json()["citations"]
        if cits and _citation_matches(cits[0], expected):
            hit1 += 1
        if any(_citation_matches(c, expected) for c in cits[:5]):
            hit5 += 1

    print(f"\n[REAL FastEmbed] {strategy}/{mode}: hit@1={hit1}/8, hit@5={hit5}/8")
    assert hit5 >= min_hit5, f"[REAL] {strategy}/{mode}: hit@1={hit1}/8, hit@5={hit5}/8 < {min_hit5}/8"
