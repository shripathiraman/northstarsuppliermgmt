"""API tests for POST /api/v1/assistant/turn (CC-11 T3)."""

import json
import uuid

import httpx
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.assistant.router_groq import GroqRouter, get_assistant_router
from app.contracts.models import Contract
from app.core.audit import AuditEvent
from app.core.enums import AuditAction
from app.knowledge.embed import get_embedder
from app.main import app
from tests.fakes import FakeEmbedder


async def test_ac_22_11_turn_audits_without_question_or_answer_text(
    client: httpx.AsyncClient,
    db_session: AsyncSession,
    auth_headers,
) -> None:
    app.dependency_overrides[get_embedder] = lambda: FakeEmbedder()
    secret_q = "What is due for renewal in the next 60 days?"

    res = await client.post(
        "/api/v1/assistant/turn",
        json={"questions": [secret_q]},
        headers=auth_headers("meera.iyer@northstar.test"),
    )
    assert res.status_code == 200
    body = res.json()
    assert body["route"] == "tool"
    assert body["router"] == "rules"
    assert body["tool"]["name"] == "list_due_renewals"
    assert body["data"]["kind"] == "due_renewals"

    audit = await db_session.scalar(
        select(AuditEvent)
        .where(AuditEvent.action == AuditAction.ASSISTANT_TURN)
        .order_by(desc(AuditEvent.occurred_at))
    )
    assert audit is not None
    assert audit.details["route"] == "tool"
    assert audit.details["router"] == "rules"
    assert audit.details["tool_name"] == "list_due_renewals"
    assert audit.details["arg_keys"] == ["days"]
    assert audit.details["rewrite_used"] is False
    assert secret_q.lower() not in json.dumps(audit.details).lower()
    assert "60" not in json.dumps(audit.details)


async def test_ac_22_12_invisible_contract_scope_returns_404_and_audits_denial(
    client: httpx.AsyncClient,
    db_session: AsyncSession,
    auth_headers,
) -> None:
    c7 = await db_session.scalar(select(Contract).where(Contract.contract_ref == "NS-2026-0007"))
    assert c7 is not None

    r_invis = await client.post(
        "/api/v1/assistant/turn",
        json={
            "questions": ["What is the notice period?"],
            "scope": {"type": "contract", "id": str(c7.id)},
        },
        headers=auth_headers("meera.iyer@northstar.test"),
    )
    r_unknown = await client.post(
        "/api/v1/assistant/turn",
        json={
            "questions": ["What is the notice period?"],
            "scope": {"type": "contract", "id": str(uuid.uuid4())},
        },
        headers=auth_headers("meera.iyer@northstar.test"),
    )
    assert r_invis.status_code == 404
    assert r_unknown.status_code == 404
    assert r_invis.json()["error"]["code"] == r_unknown.json()["error"]["code"] == "CONTRACT_NOT_FOUND"

    denial = await db_session.scalar(
        select(AuditEvent)
        .where(
            AuditEvent.action == AuditAction.PERMISSION_DENIED,
            AuditEvent.contract_id == c7.id,
        )
        .order_by(desc(AuditEvent.occurred_at))
    )
    assert denial is not None


async def test_ac_22_6_end_to_end_turn_with_groq_rewrite(
    client: httpx.AsyncClient,
    db_session: AsyncSession,
    auth_headers,
) -> None:
    app.dependency_overrides[get_embedder] = lambda: FakeEmbedder()
    app.dependency_overrides[get_assistant_router] = lambda: GroqRouter(
        api_key="test-key",
        model="openai/gpt-oss-120b",
        transport=httpx.MockTransport(
            lambda req: httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "message": {
                                "tool_calls": [
                                    {
                                        "type": "function",
                                        "function": {
                                            "name": "search_documents",
                                            "arguments": json.dumps(
                                                {
                                                    "question": "What is the notice period for Meridian Cleaning?",
                                                    "standalone_question": "What is the notice period for Meridian Cleaning?",
                                                }
                                            ),
                                        },
                                    }
                                ]
                            }
                        }
                    ]
                },
            )
        ),
    )

    res = await client.post(
        "/api/v1/assistant/turn",
        json={"questions": ["What is the notice period for Apex?", "and for Meridian?"]},
        headers=auth_headers("admin@northstar.test"),
    )
    assert res.status_code == 200
    body = res.json()
    assert body["route"] == "rag"
    assert body["router"] == "groq"
    assert "Meridian" in body["standalone_question"]
    assert body["rag"]["found"] is True

    audit = await db_session.scalar(
        select(AuditEvent)
        .where(AuditEvent.action == AuditAction.ASSISTANT_TURN)
        .order_by(desc(AuditEvent.occurred_at))
    )
    assert audit is not None
    assert audit.details["rewrite_used"] is True
