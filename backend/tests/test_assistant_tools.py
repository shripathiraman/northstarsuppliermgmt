"""Unit & integration tests for Northstar Assistant read-only tools (CC-11 T1)."""

import pytest
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.assistant.tools import execute_tool
from app.users.models import User


async def _user(db_session: AsyncSession, email: str) -> User:
    u = await db_session.scalar(select(User).where(User.email == email))
    assert u is not None
    return u


async def test_ac_22_2_list_due_renewals_returns_meera_contracts(
    db_session: AsyncSession,
) -> None:
    meera = await _user(db_session, "meera.iyer@northstar.test")
    res = await execute_tool(
        db_session,
        meera,
        name="list_due_renewals",
        raw_args={"days": 60},
    )
    assert res.route == "tool"
    assert res.data is not None
    assert res.data.kind == "due_renewals"
    assert res.data.total >= 1
    assert any(i["contract_ref"] == "NS-2026-0008" for i in res.data.items)


async def test_ac_22_4_list_my_pending_reviews_returns_active_step_contracts(
    db_session: AsyncSession,
) -> None:
    daniel = await _user(db_session, "daniel.weber@northstar.test")
    res = await execute_tool(
        db_session,
        daniel,
        name="list_my_pending_reviews",
        raw_args={},
    )
    assert res.route == "tool"
    assert res.data is not None
    assert res.data.kind == "pending_reviews"
    assert [i["contract_ref"] for i in res.data.items] == ["NS-2026-0001"]


async def test_ac_22_14_get_supplier_candidates_and_exact_lookup(
    db_session: AsyncSession,
) -> None:
    meera = await _user(db_session, "meera.iyer@northstar.test")

    # Exact lookup by code
    exact = await execute_tool(
        db_session,
        meera,
        name="get_supplier",
        raw_args={"supplier_code": "SUP-0001"},
    )
    assert exact.data is not None
    assert exact.data.kind == "supplier"
    assert exact.data.link is not None and exact.data.link.startswith("/suppliers/")

    # Broad query matching multiple suppliers returns up to 5 candidates
    multi = await execute_tool(
        db_session,
        meera,
        name="get_supplier",
        raw_args={"name": "o"},
    )
    assert multi.data is not None
    assert multi.data.kind == "candidates"
    assert 2 <= len(multi.data.items) <= 5


async def test_ac_22_list_expiring_compliance_returns_northwind_iso(
    db_session: AsyncSession,
) -> None:
    meera = await _user(db_session, "meera.iyer@northstar.test")
    res = await execute_tool(
        db_session,
        meera,
        name="list_expiring_compliance",
        raw_args={"days": 60},
    )
    assert res.data is not None
    assert res.data.kind == "expiring_compliance"
    assert res.data.total >= 1


async def test_tool_rejects_unknown_tool_and_extra_args(db_session: AsyncSession) -> None:
    meera = await _user(db_session, "meera.iyer@northstar.test")
    with pytest.raises(ValueError, match="Unknown assistant tool"):
        await execute_tool(db_session, meera, name="delete_contract", raw_args={})
    with pytest.raises(ValidationError):
        await execute_tool(
            db_session, meera, name="list_due_renewals", raw_args={"days": 999}
        )
