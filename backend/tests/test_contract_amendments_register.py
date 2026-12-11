"""Tests for CC-07 T4: Read-only amendment register endpoint (AC-17.5)."""

import uuid
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import select

from app.contracts.models import Contract
from app.core.enums import (
    ApproverRole,
    ReviewCyclePurpose,
    ReviewCycleStatus,
    ReviewStepDecision,
    ReviewStepStatus,
)
from app.reviews.models import ReviewCycle, ReviewStep
from app.users.models import User


async def test_ac_17_5_amendment_register_lists_approved_amendments_and_empty_state(
    client, auth_headers, db_session
):
    """AC-17.5: GET /contracts/{id}/amendments returns approved AMENDMENT cycles; empty otherwise."""
    meera_hdr = auth_headers("meera.iyer@northstar.test")
    daniel_hdr = auth_headers("daniel.weber@northstar.test")
    meera = await db_session.scalar(select(User).where(User.email == "meera.iyer@northstar.test"))
    daniel = await db_session.scalar(select(User).where(User.email == "daniel.weber@northstar.test"))
    c5 = await db_session.scalar(select(Contract).where(Contract.contract_ref == "NS-2026-0005"))
    c7 = await db_session.scalar(select(Contract).where(Contract.contract_ref == "NS-2026-0007"))
    assert meera and daniel and c5 and c7

    # Empty state on C5 initially
    r_empty = await client.get(f"/api/v1/contracts/{c5.id}/amendments", headers=meera_hdr)
    assert r_empty.status_code == 200
    assert r_empty.json() == []

    # Add an approved AMENDMENT cycle on C5
    now = datetime(2026, 11, 25, 12, 0, tzinfo=UTC)
    cycle = ReviewCycle(
        contract_id=c5.id,
        round_no=2,
        current_round=1,
        purpose=ReviewCyclePurpose.AMENDMENT,
        status=ReviewCycleStatus.APPROVED,
        created_by=meera.id,
        closed_at=now,
        proposed_value=Decimal("62000.00"),
        proposed_uplift="CPI + 2%",
        change_summary="Annual rate adjustment",
    )
    db_session.add(cycle)
    await db_session.flush()
    db_session.add(
        ReviewStep(
            cycle_id=cycle.id,
            role=ApproverRole.LEGAL,
            sequence=1,
            status=ReviewStepStatus.APPROVED,
            reviewer_user_id=daniel.id,
            decision=ReviewStepDecision.APPROVE,
            decided_at=now,
        )
    )
    await db_session.flush()

    r_list = await client.get(f"/api/v1/contracts/{c5.id}/amendments", headers=meera_hdr)
    assert r_list.status_code == 200
    items = r_list.json()
    assert len(items) == 1
    assert items[0]["cycle_id"] == str(cycle.id)
    assert items[0]["change_summary"] == "Annual rate adjustment"
    fields = {f["field"]: f["to"] for f in items[0]["changed_fields"]}
    assert fields["value"] == "62000.00"
    assert fields["uplift"] == "CPI + 2%"
    assert items[0]["requested_by"]["full_name"] == "Meera Iyer"
    assert items[0]["approvers"][0]["user"]["full_name"] == "Daniel Weber"

    # Confidential C7 invisible to Daniel -> 404
    r_hidden = await client.get(f"/api/v1/contracts/{c7.id}/amendments", headers=daniel_hdr)
    assert r_hidden.status_code == 404

    # Unknown UUID -> 404
    r_unknown = await client.get(f"/api/v1/contracts/{uuid.uuid4()}/amendments", headers=meera_hdr)
    assert r_unknown.status_code == 404
