"""Unit & API tests for optional Groq answer generation (CC-10 T4b)."""

import json

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.contracts.models import Contract, ContractVersion
from app.core.enums import DocumentSourceKind
from app.knowledge.embed import get_embedder
from app.knowledge.generate import GroqAnswerGenerator, get_answer_generator
from app.knowledge.ingest import ingest_version
from app.main import app
from tests.fakes import FakeEmbedder


async def test_ac_20_groq_valid_generated_answer_and_bad_citation_rejection(
    client: httpx.AsyncClient,
    db_session: AsyncSession,
    auth_headers,
) -> None:
    fake = FakeEmbedder()
    c1 = await db_session.scalar(select(Contract).where(Contract.contract_ref == "NS-2026-0001"))
    assert c1 is not None
    v3 = await db_session.scalar(
        select(ContractVersion).where(ContractVersion.contract_id == c1.id, ContractVersion.version_no == 3)
    )
    assert v3 is not None
    await ingest_version(
        db_session,
        source_kind=DocumentSourceKind.CONTRACT_VERSION,
        version_id=v3.id,
        embedder=fake,
    )
    app.dependency_overrides[get_embedder] = lambda: fake

    # 1. Valid generated answer citing [1]
    def _ok_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "Notice period is 90 days [1]."}}]},
        )

    app.dependency_overrides[get_answer_generator] = lambda: GroqAnswerGenerator(
        api_key="test-key",
        model="openai/gpt-oss-120b",
        transport=httpx.MockTransport(_ok_handler),
    )
    res_ok = await client.post(
        "/api/v1/rag/query",
        json={"question": "What is the notice period?", "contract_id": str(c1.id)},
        headers=auth_headers("meera.iyer@northstar.test"),
    )
    assert res_ok.status_code == 200
    assert res_ok.json()["answer_kind"] == "generated"
    assert res_ok.json()["answer"] == "Notice period is 90 days [1]."

    # 2. Out-of-range citation [99] -> rejected, falls back to extractive
    def _bad_cite_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "Notice period is 90 days [99]."}}]},
        )

    app.dependency_overrides[get_answer_generator] = lambda: GroqAnswerGenerator(
        api_key="test-key",
        model="openai/gpt-oss-120b",
        transport=httpx.MockTransport(_bad_cite_handler),
    )
    res_bad = await client.post(
        "/api/v1/rag/query",
        json={"question": "What is the notice period?", "contract_id": str(c1.id)},
        headers=auth_headers("meera.iyer@northstar.test"),
    )
    assert res_bad.status_code == 200
    assert res_bad.json()["answer_kind"] == "extractive"


async def test_ac_20_groq_never_called_for_confidential_source(
    client: httpx.AsyncClient,
    db_session: AsyncSession,
    auth_headers,
) -> None:
    fake = FakeEmbedder()
    c7 = await db_session.scalar(select(Contract).where(Contract.contract_ref == "NS-2026-0007"))
    assert c7 is not None
    c7_v1 = await db_session.scalar(
        select(ContractVersion).where(ContractVersion.contract_id == c7.id)
    )
    assert c7_v1 is not None
    await ingest_version(
        db_session,
        source_kind=DocumentSourceKind.CONTRACT_VERSION,
        version_id=c7_v1.id,
        embedder=fake,
    )
    app.dependency_overrides[get_embedder] = lambda: fake

    calls = 0

    def _fail_if_called(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(200, json={"choices": [{"message": {"content": "leaked [1]"}}]})

    app.dependency_overrides[get_answer_generator] = lambda: GroqAnswerGenerator(
        api_key="test-key",
        model="openai/gpt-oss-120b",
        transport=httpx.MockTransport(_fail_if_called),
    )
    res = await client.post(
        "/api/v1/rag/query",
        json={"question": "Lexis Legal Retainer notice period", "contract_id": str(c7.id)},
        headers=auth_headers("admin@northstar.test"),
    )
    assert res.status_code == 200
    body = res.json()
    assert calls == 0
    assert body["answer_kind"] == "extractive"
    assert body["reason"] == "confidential_source"


async def test_ac_20_groq_429_falls_back_to_extractive(
    client: httpx.AsyncClient,
    db_session: AsyncSession,
    auth_headers,
) -> None:
    fake = FakeEmbedder()
    c1 = await db_session.scalar(select(Contract).where(Contract.contract_ref == "NS-2026-0001"))
    assert c1 is not None
    v3 = await db_session.scalar(
        select(ContractVersion).where(ContractVersion.contract_id == c1.id, ContractVersion.version_no == 3)
    )
    assert v3 is not None
    await ingest_version(
        db_session,
        source_kind=DocumentSourceKind.CONTRACT_VERSION,
        version_id=v3.id,
        embedder=fake,
    )
    app.dependency_overrides[get_embedder] = lambda: fake

    def _rate_limited(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, content=json.dumps({"error": "rate limit"}))

    app.dependency_overrides[get_answer_generator] = lambda: GroqAnswerGenerator(
        api_key="test-key",
        model="openai/gpt-oss-120b",
        transport=httpx.MockTransport(_rate_limited),
    )
    res = await client.post(
        "/api/v1/rag/query",
        json={"question": "What is the notice period?", "contract_id": str(c1.id)},
        headers=auth_headers("meera.iyer@northstar.test"),
    )
    assert res.status_code == 200
    assert res.json()["answer_kind"] == "extractive"
