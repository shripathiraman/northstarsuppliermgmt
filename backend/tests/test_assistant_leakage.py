"""Security & leakage tests for Northstar Assistant tools (CC-11 T1, mandatory first)."""

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.assistant.router_rules import RulesRouter
from app.assistant.schemas import AssistantScope
from app.assistant.tools import execute_tool
from app.contracts.models import Contract
from app.core.audit import AuditEvent
from app.knowledge.embed import FakeEmbedder
from app.users.models import User


async def _user(db_session: AsyncSession, email: str) -> User:
    u = await db_session.scalar(select(User).where(User.email == email))
    assert u is not None
    return u


async def test_ac_22_3_due_renewals_and_pending_reviews_hide_c7_for_daniel(
    db_session: AsyncSession,
    client,
    auth_headers,
) -> None:
    daniel = await _user(db_session, "daniel.weber@northstar.test")

    due_tool = await execute_tool(
        db_session,
        daniel,
        name="list_due_renewals",
        raw_args={"days": 365},
    )
    assert due_tool.route == "tool"
    assert due_tool.data is not None
    tool_refs = [item["contract_ref"] for item in due_tool.data.items]
    assert "NS-2026-0007" not in tool_refs

    # Must match Daniel's own REST API list_due_reviews
    api_due = await client.get(
        "/api/v1/review-cycles/due?days=365",
        headers=auth_headers("daniel.weber@northstar.test"),
    )
    assert api_due.status_code == 200
    assert tool_refs == [item["contract_ref"] for item in api_due.json()]

    # Pending reviews: Daniel sees only contracts where he holds the active IN_REVIEW step
    pending_tool = await execute_tool(
        db_session,
        daniel,
        name="list_my_pending_reviews",
        raw_args={},
    )
    assert pending_tool.data is not None
    pending_refs = [item["contract_ref"] for item in pending_tool.data.items]
    assert "NS-2026-0007" not in pending_refs
    api_pending = await client.get(
        "/api/v1/contracts?bucket=AWAITING_ME",
        headers=auth_headers("daniel.weber@northstar.test"),
    )
    assert api_pending.status_code == 200
    assert pending_refs == [item["contract_ref"] for item in api_pending.json()["items"]]


async def test_ac_22_5_get_contract_invisible_c7_identical_to_nonexistent(
    db_session: AsyncSession,
) -> None:
    daniel = await _user(db_session, "daniel.weber@northstar.test")
    meera = await _user(db_session, "meera.iyer@northstar.test")
    admin = await _user(db_session, "admin@northstar.test")

    for actor in (daniel, meera):
        res_c7 = await execute_tool(
            db_session,
            actor,
            name="get_contract",
            raw_args={"contract_ref": "NS-2026-0007"},
        )
        res_missing = await execute_tool(
            db_session,
            actor,
            name="get_contract",
            raw_args={"contract_ref": "NS-9999-9999"},
        )
        assert res_c7.data is not None and res_missing.data is not None
        assert res_c7.data.kind == "not_found"
        assert res_c7.data.items == []
        assert res_c7.data.message == res_missing.data.message
        assert "Lexis" not in (res_c7.data.message or "")

    # Admin CAN see C7
    res_admin = await execute_tool(
        db_session,
        admin,
        name="get_contract",
        raw_args={"contract_ref": "NS-2026-0007"},
    )
    assert res_admin.data is not None
    assert res_admin.data.kind == "contract"
    assert res_admin.data.items[0]["contract_ref"] == "NS-2026-0007"


async def test_ac_22_9_refusal_never_writes_or_changes_state(
    db_session: AsyncSession,
) -> None:
    meera = await _user(db_session, "meera.iyer@northstar.test")
    c8 = await db_session.scalar(select(Contract).where(Contract.contract_ref == "NS-2026-0008"))
    assert c8 is not None

    before_audits = await db_session.scalar(select(func.count()).select_from(AuditEvent))
    router = RulesRouter()

    for prompt in (
        "Approve NS-2026-0008",
        "start the renewal for Apex",
        "block Meridian",
    ):
        decision = router.route([prompt], scope=AssistantScope(type="contract", id=c8.id))
        assert decision.tool_name == "refuse"
        result = await execute_tool(
            db_session,
            meera,
            name=decision.tool_name,
            raw_args=decision.args,
            scope=AssistantScope(type="contract", id=c8.id),
        )
        assert result.route == "refuse"
        assert result.refusal is not None
        assert result.refusal.link_path == f"/contracts/{c8.id}"

    after_audits = await db_session.scalar(select(func.count()).select_from(AuditEvent))
    assert after_audits == before_audits


async def test_ac_22_search_documents_tool_blocks_c7_for_daniel(
    db_session: AsyncSession,
) -> None:
    daniel = await _user(db_session, "daniel.weber@northstar.test")
    res = await execute_tool(
        db_session,
        daniel,
        name="search_documents",
        raw_args={"question": "Project Aurora 18,500"},
        embedder=FakeEmbedder(),
    )
    assert res.route == "rag"
    assert res.rag is not None
    assert res.rag.found is False
    assert res.rag.citations == []
