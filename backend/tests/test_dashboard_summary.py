"""CC-12 / US-23: GET /api/v1/dashboard/summary (Portfolio overview).

Leakage tests (AC-23.4, AC-23.5) were written first. Every test creates its own
contracts and compares deltas, so it does not rely on seed counts.
"""

import uuid
from datetime import date, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import func, select

from app.auth.config import get_auth_settings
from app.auth.security import create_access_token
from app.contracts.models import Contract
from app.core.audit import AuditEvent
from app.core.enums import (
    ApproverRole,
    ContractStatus,
    ContractType,
    ReviewCyclePurpose,
    ReviewCycleStatus,
    ReviewStepStatus,
    UserRole,
)
from app.reviews.models import ReviewCycle, ReviewStep
from app.suppliers.models import Supplier
from app.users.models import User

TODAY = date(2026, 11, 28)  # conftest freezes the business clock to this date
URL = "/api/v1/dashboard/summary"
KPI_COUNTS = ("active_contracts", "notice_90_days", "at_risk", "awaiting_me", "open_review_cycles")

_ref_seq = iter(range(1, 1000))


async def _user(db, email: str) -> User:
    user = await db.scalar(select(User).where(User.email == email))
    assert user is not None, email
    return user


def _hdr(user: User) -> dict[str, str]:
    token, _ = create_access_token(user.id, user.role.value)
    return {"Authorization": f"Bearer {token}"}


async def _new_user(db, role: UserRole) -> User:
    user = User(
        email=f"dash-{uuid.uuid4().hex[:8]}@northstar.test",
        full_name="Dashboard Tester",
        role=role,
        password_hash="not-used",
    )
    db.add(user)
    await db.flush()
    return user


async def _contract(
    db,
    *,
    owner: User,
    days_to_notice: int,
    status: ContractStatus = ContractStatus.ACTIVE,
    value: str | None = None,
    currency: str | None = None,
    confidential: bool = False,
    expired: bool = False,
    title: str | None = None,
) -> Contract:
    """Insert a contract whose notice deadline is `days_to_notice` from TODAY."""
    supplier = await db.scalar(select(Supplier).where(Supplier.supplier_code == "SUP-0001"))
    assert supplier is not None
    notice_deadline = TODAY + timedelta(days=days_to_notice)
    if expired:
        expiry = TODAY - timedelta(days=1)
        notice_deadline = min(notice_deadline, expiry)
    else:
        expiry = max(notice_deadline + timedelta(days=30), TODAY + timedelta(days=1))
    seq = next(_ref_seq)
    c = Contract(
        contract_ref=f"NS-2099-{seq:04d}",
        title=title or f"Dashboard test {seq}",
        supplier_id=supplier.id,
        owner_user_id=owner.id,
        contract_type=ContractType.SERVICES,
        status=status,
        start_date=date(2020, 1, 1),
        expiry_date=expiry,
        notice_period_days=(expiry - notice_deadline).days,
        value=Decimal(value) if value is not None else None,
        currency=currency,
        confidential=confidential,
    )
    db.add(c)
    await db.flush()
    return c


async def _cycle(
    db,
    contract: Contract,
    *,
    status: ReviewCycleStatus,
    reviewer: User,
    step_status: ReviewStepStatus = ReviewStepStatus.IN_REVIEW,
) -> ReviewCycle:
    cycle = ReviewCycle(
        contract_id=contract.id,
        purpose=ReviewCyclePurpose.INITIAL_APPROVAL,
        status=status,
        created_by=reviewer.id,
    )
    db.add(cycle)
    await db.flush()
    db.add(
        ReviewStep(
            cycle_id=cycle.id,
            role=ApproverRole.LEGAL,
            sequence=1,
            status=step_status,
            reviewer_user_id=reviewer.id,
        )
    )
    await db.flush()
    return cycle


async def _summary(client, user: User) -> dict:
    resp = await client.get(URL, headers=_hdr(user))
    assert resp.status_code == 200, resp.text
    return resp.json()


def _live(body: dict, currency: str) -> dict | None:
    return next((e for e in body["kpis"]["live_value"] if e["currency"] == currency), None)


def _ids(body: dict) -> set[str]:
    return {item["contract_id"] for item in body["needs_action"]}


# ---------------------------------------------------------------------------
# Leakage (security-and-hardening) - written first
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("mode", ["ALL", "SCOPED"])
async def test_ac_23_4_confidential_contract_not_counted_for_unassigned_procurement(
    client, db_session, monkeypatch, mode
):
    """AC-23.4: unassigned Procurement never sees a confidential contract in any figure; Admin does."""
    monkeypatch.setattr(get_auth_settings(), "visibility_mode", mode)
    meera = await _user(db_session, "meera.iyer@northstar.test")
    admin = await _user(db_session, "admin@northstar.test")
    tom = await _user(db_session, "tom.becker@northstar.test")
    nina = await _user(db_session, "nina.patel@northstar.test")

    meera_before = await _summary(client, meera)
    admin_before = await _summary(client, admin)

    secret = await _contract(
        db_session,
        owner=tom,
        days_to_notice=-400,  # notice passed long ago -> AT_RISK, first in Admin's list
        value="777777.77",
        currency="XTS",
        confidential=True,
    )
    await _cycle(db_session, secret, status=ReviewCycleStatus.OPEN, reviewer=nina)

    meera_after = await _summary(client, meera)
    assert meera_after["kpis"] == meera_before["kpis"]
    assert meera_after["needs_action_total"] == meera_before["needs_action_total"]
    assert str(secret.id) not in _ids(meera_after)
    assert _live(meera_after, "XTS") is None

    admin_after = await _summary(client, admin)
    for key in ("active_contracts", "notice_90_days", "at_risk", "open_review_cycles"):
        assert admin_after["kpis"][key] == admin_before["kpis"][key] + 1, key
    assert _live(admin_after, "XTS") == {"currency": "XTS", "amount": "777777.77", "contracts": 1}
    assert admin_after["needs_action_total"] == admin_before["needs_action_total"] + 1
    assert str(secret.id) in _ids(admin_after)


async def test_ac_23_5_business_owner_scoped_sees_only_own_contracts(
    client, db_session, monkeypatch
):
    """AC-23.5: under SCOPED a Business Owner's figures include only contracts visible to them."""
    monkeypatch.setattr(get_auth_settings(), "visibility_mode", "SCOPED")
    kavya = await _user(db_session, "kavya.rao@northstar.test")
    tom = await _user(db_session, "tom.becker@northstar.test")

    kavya_before = await _summary(client, kavya)
    tom_before = await _summary(client, tom)

    toms = await _contract(
        db_session, owner=tom, days_to_notice=10, value="1000.00", currency="XTS"
    )
    kavyas = await _contract(
        db_session, owner=kavya, days_to_notice=45, value="250.00", currency="XTS"
    )

    kavya_after = await _summary(client, kavya)
    tom_after = await _summary(client, tom)

    assert kavya_after["kpis"]["active_contracts"] == kavya_before["kpis"]["active_contracts"] + 1
    assert kavya_after["kpis"]["notice_90_days"] == kavya_before["kpis"]["notice_90_days"] + 1
    assert kavya_after["kpis"]["at_risk"] == kavya_before["kpis"]["at_risk"]
    assert _live(kavya_after, "XTS") == {"currency": "XTS", "amount": "250.00", "contracts": 1}
    assert str(toms.id) not in _ids(kavya_after)
    assert str(kavyas.id) in _ids(kavya_after)

    assert tom_after["kpis"]["at_risk"] == tom_before["kpis"]["at_risk"] + 1
    assert _live(tom_after, "XTS") == {"currency": "XTS", "amount": "1000.00", "contracts": 1}
    assert str(kavyas.id) not in _ids(tom_after)


# ---------------------------------------------------------------------------
# Parity with the Workspace tiles
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("mode", ["ALL", "SCOPED"])
@pytest.mark.parametrize(
    "email",
    [
        "meera.iyer@northstar.test",
        "daniel.weber@northstar.test",
        "kavya.rao@northstar.test",
        "nina.patel@northstar.test",
        "admin@northstar.test",
    ],
)
async def test_ac_23_3_at_risk_and_awaiting_me_equal_workspace_summary(
    client, db_session, monkeypatch, mode, email
):
    """AC-23.3 / AC-23.8: tile counts equal GET /workspace/summary for the same user and day."""
    monkeypatch.setattr(get_auth_settings(), "visibility_mode", mode)
    user = await _user(db_session, email)
    owner = await _user(db_session, "kavya.rao@northstar.test")
    # Ensure each bucket is non-trivially populated, including a confidential one.
    await _contract(db_session, owner=owner, days_to_notice=5, confidential=True)
    awaiting = await _contract(db_session, owner=owner, days_to_notice=60)
    await _cycle(db_session, awaiting, status=ReviewCycleStatus.IN_REVIEW, reviewer=user)

    ws = (await client.get("/api/v1/workspace/summary", headers=_hdr(user))).json()
    body = await _summary(client, user)

    assert body["as_of"] == ws["as_of"] == TODAY.isoformat()
    assert body["kpis"]["at_risk"] == ws["at_risk"]
    assert body["kpis"]["awaiting_me"] == ws["awaiting_me"]
    assert body["kpis"]["notice_90_days"] == ws["at_risk"] + ws["due_soon"]


# ---------------------------------------------------------------------------
# Auth, figures, ordering, audit
# ---------------------------------------------------------------------------


async def test_ac_23_2_requires_session(client):
    """AC-23.2: no session -> 401."""
    resp = await client.get(URL)
    assert resp.status_code == 401


async def test_ac_23_6_live_value_per_currency_signed_active_not_expired(client, db_session):
    """AC-23.6: only SIGNED/ACTIVE non-expired values are summed, one entry per currency."""
    admin = await _user(db_session, "admin@northstar.test")
    owner = await _user(db_session, "kavya.rao@northstar.test")
    before = await _summary(client, admin)

    await _contract(
        db_session,
        owner=owner,
        days_to_notice=200,
        status=ContractStatus.SIGNED,
        value="100.10",
        currency="XTS",
    )
    await _contract(db_session, owner=owner, days_to_notice=200, value="200.20", currency="XTS")
    await _contract(db_session, owner=owner, days_to_notice=200, value="5000.00", currency="XXX")
    # Excluded from sums:
    await _contract(
        db_session, owner=owner, days_to_notice=-10, value="400.00", currency="XTS", expired=True
    )
    await _contract(
        db_session,
        owner=owner,
        days_to_notice=200,
        status=ContractStatus.DRAFT,
        value="800.00",
        currency="XTS",
    )
    await _contract(
        db_session,
        owner=owner,
        days_to_notice=200,
        status=ContractStatus.TERMINATED,
        value="1600.00",
        currency="XTS",
    )
    # Counted as "without value": no value, and value without currency (PO, 5 Dec).
    await _contract(db_session, owner=owner, days_to_notice=200)
    await _contract(
        db_session,
        owner=owner,
        days_to_notice=200,
        status=ContractStatus.SIGNED,
        value="999.00",
        currency=None,
    )
    # Not live -> not counted anywhere in live figures.
    await _contract(db_session, owner=owner, days_to_notice=200, status=ContractStatus.DRAFT)

    after = await _summary(client, admin)
    assert _live(after, "XTS") == {"currency": "XTS", "amount": "300.30", "contracts": 2}
    assert _live(after, "XXX") == {"currency": "XXX", "amount": "5000.00", "contracts": 1}
    assert after["kpis"]["live_without_value"] == before["kpis"]["live_without_value"] + 2
    amounts = [Decimal(e["amount"]) for e in after["kpis"]["live_value"]]
    assert amounts == sorted(amounts, reverse=True)
    assert all(e["currency"] for e in after["kpis"]["live_value"])


async def test_ac_23_7_active_contracts_excludes_expired_and_terminated(client, db_session):
    """AC-23.7: active_contracts counts only ACTIVE, non-expired contracts."""
    admin = await _user(db_session, "admin@northstar.test")
    owner = await _user(db_session, "kavya.rao@northstar.test")
    before = await _summary(client, admin)

    await _contract(db_session, owner=owner, days_to_notice=200)
    await _contract(db_session, owner=owner, days_to_notice=-5, expired=True)
    await _contract(db_session, owner=owner, days_to_notice=200, status=ContractStatus.TERMINATED)
    await _contract(db_session, owner=owner, days_to_notice=200, status=ContractStatus.SIGNED)

    after = await _summary(client, admin)
    assert after["kpis"]["active_contracts"] == before["kpis"]["active_contracts"] + 1


async def test_ac_23_8_notice_90_days_is_due_soon_plus_at_risk(client, db_session):
    """AC-23.8: notice_90_days counts DUE_SOON + AT_RISK, excluding expired and > 90 days."""
    admin = await _user(db_session, "admin@northstar.test")
    owner = await _user(db_session, "kavya.rao@northstar.test")
    before = await _summary(client, admin)

    for days in (-3, 0, 30, 31, 90):
        await _contract(db_session, owner=owner, days_to_notice=days)
    await _contract(db_session, owner=owner, days_to_notice=91)
    await _contract(db_session, owner=owner, days_to_notice=-3, expired=True)

    after = await _summary(client, admin)
    assert after["kpis"]["notice_90_days"] == before["kpis"]["notice_90_days"] + 5
    assert after["kpis"]["at_risk"] == before["kpis"]["at_risk"] + 3


async def test_ac_23_9_open_review_cycles_counts_contracts_with_open_or_in_review_cycle(
    client, db_session
):
    """AC-23.9: contracts with an OPEN or IN_REVIEW cycle are counted; closed cycles are not."""
    admin = await _user(db_session, "admin@northstar.test")
    owner = await _user(db_session, "kavya.rao@northstar.test")
    nina = await _user(db_session, "nina.patel@northstar.test")
    before = await _summary(client, admin)

    for status in (
        ReviewCycleStatus.OPEN,
        ReviewCycleStatus.IN_REVIEW,
        ReviewCycleStatus.APPROVED,
        ReviewCycleStatus.REJECTED,
    ):
        c = await _contract(
            db_session, owner=owner, days_to_notice=200, status=ContractStatus.IN_REVIEW
        )
        await _cycle(
            db_session, c, status=status, reviewer=nina, step_status=ReviewStepStatus.PENDING
        )

    after = await _summary(client, admin)
    assert after["kpis"]["open_review_cycles"] == before["kpis"]["open_review_cycles"] + 2


async def test_ac_23_10_needs_action_order_reason_and_limit(client, db_session, monkeypatch):
    """AC-23.10: max 8 items, one reason per contract, AT_RISK -> AWAITING_ME -> DUE_SOON."""
    monkeypatch.setattr(get_auth_settings(), "visibility_mode", "SCOPED")
    owner = await _new_user(db_session, UserRole.BUSINESS_OWNER)
    other = await _user(db_session, "kavya.rao@northstar.test")

    async def mk(days: int, **kw) -> str:
        return str((await _contract(db_session, owner=owner, days_to_notice=days, **kw)).id)

    at_risk_mid = await mk(10)
    passed_recent = await mk(-5)
    due_60 = await mk(60)
    passed_old = await mk(-20)
    at_risk_25 = await mk(25)
    due_40 = await mk(40)
    due_70 = await mk(70)
    due_50 = await mk(50)
    await mk(200)  # no reason
    await mk(-3, expired=True)  # expired, not listed
    # AT_RISK and awaiting me -> appears once, as AT_RISK
    both_c = await _contract(db_session, owner=owner, days_to_notice=15)
    await _cycle(db_session, both_c, status=ReviewCycleStatus.IN_REVIEW, reviewer=owner)
    both = str(both_c.id)
    # Awaiting me only (notice far away)
    awaiting_c = await _contract(db_session, owner=owner, days_to_notice=300)
    await _cycle(db_session, awaiting_c, status=ReviewCycleStatus.IN_REVIEW, reviewer=owner)
    awaiting = str(awaiting_c.id)
    # Someone else's contract never appears
    await _contract(db_session, owner=other, days_to_notice=-50)

    body = await _summary(client, owner)
    got = [(i["contract_id"], i["reason"]) for i in body["needs_action"]]
    assert got == [
        (passed_old, "AT_RISK"),
        (passed_recent, "AT_RISK"),
        (at_risk_mid, "AT_RISK"),
        (both, "AT_RISK"),
        (at_risk_25, "AT_RISK"),
        (awaiting, "AWAITING_ME"),
        (due_40, "DUE_SOON"),
        (due_50, "DUE_SOON"),
    ]
    assert due_60 not in _ids(body) and due_70 not in _ids(body)
    assert body["needs_action_total"] == 10

    first = body["needs_action"][0]
    assert first["days_to_notice"] == -20
    assert first["notice_deadline"] == (TODAY - timedelta(days=20)).isoformat()
    assert first["owner_name"] == "Dashboard Tester"
    assert first["supplier_name"]
    assert first["status"] == "ACTIVE"
    assert first["contract_ref"].startswith("NS-2099-")

    assert body["kpis"]["at_risk"] == 5
    assert body["kpis"]["awaiting_me"] == 2
    assert body["kpis"]["notice_90_days"] == 9


async def test_ac_23_14_no_visible_contracts_returns_zeros(client, db_session, monkeypatch):
    """AC-23.14 (API side): a user with no visible contracts gets zeros and empty lists."""
    monkeypatch.setattr(get_auth_settings(), "visibility_mode", "SCOPED")
    lonely = await _new_user(db_session, UserRole.BUSINESS_OWNER)
    body = await _summary(client, lonely)
    assert body["kpis"] == {
        "live_value": [],
        "live_without_value": 0,
        "active_contracts": 0,
        "notice_90_days": 0,
        "at_risk": 0,
        "awaiting_me": 0,
        "open_review_cycles": 0,
    }
    assert body["needs_action"] == []
    assert body["needs_action_total"] == 0


async def test_ac_23_11_creates_no_audit_event_and_changes_no_data(client, db_session):
    """AC-23.11: the endpoint is read-only and records no audit event."""
    admin = await _user(db_session, "admin@northstar.test")
    audit_before = await db_session.scalar(select(func.count()).select_from(AuditEvent))
    versions_before = await db_session.scalar(select(func.sum(Contract.version)))

    await _summary(client, admin)
    await _summary(client, await _user(db_session, "meera.iyer@northstar.test"))

    assert await db_session.scalar(select(func.count()).select_from(AuditEvent)) == audit_before
    assert await db_session.scalar(select(func.sum(Contract.version))) == versions_before
