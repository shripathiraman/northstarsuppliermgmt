"""CC-01 T1: contract edit rules (decisions A and B, BR-11 on owner change)."""

import uuid

from sqlalchemy import select

from app.contracts.models import Contract
from app.core.audit import AuditEvent
from app.core.enums import AuditAction, ContractStatus, ReviewStepStatus
from app.reviews.models import ReviewCycle, ReviewStep
from app.suppliers.models import Supplier
from app.users.models import User


async def _contract(db_session, ref: str) -> Contract:
    contract = await db_session.scalar(select(Contract).where(Contract.contract_ref == ref))
    assert contract is not None
    return contract


async def _user(db_session, email: str) -> User:
    user = await db_session.scalar(select(User).where(User.email == email))
    assert user is not None
    return user


async def _approval_status(db_session, contract_id, user_id) -> ReviewStepStatus:
    row = await db_session.scalar(
        select(ReviewStep)
        .join(ReviewCycle, ReviewCycle.id == ReviewStep.cycle_id)
        .where(
            ReviewCycle.contract_id == contract_id,
            ReviewStep.reviewer_user_id == user_id,
        )
    )
    assert row is not None
    await db_session.refresh(row)
    return row.status


def _if_match(version: int) -> dict[str, str]:
    return {"If-Match": f'"{version}"'}


async def test_ac_8_35_title_change_in_review_keeps_completed_reviews(
    client, db_session, auth_headers
):
    meera_hdr = auth_headers("meera.iyer@northstar.test")
    c1 = await _contract(db_session, "NS-2026-0001")
    meera = await _user(db_session, "meera.iyer@northstar.test")
    assert await _approval_status(db_session, c1.id, meera.id) == ReviewStepStatus.APPROVED

    r = await client.patch(
        f"/api/v1/contracts/{c1.id}",
        json={"title": "Apex IT Services – Support Renewal 2027"},
        headers={**meera_hdr, **_if_match(c1.version)},
    )
    assert r.status_code == 200
    assert r.json()["title"] == "Apex IT Services – Support Renewal 2027"
    assert await _approval_status(db_session, c1.id, meera.id) == ReviewStepStatus.APPROVED


async def test_ac_8_36_expiry_change_in_review_resets_completed_reviews(
    client, db_session, auth_headers
):
    """Date/notice change on IN_REVIEW C1 resets LEGAL/FINANCE (selective matrix) and keeps unaffected Procurement step."""
    meera_hdr = auth_headers("meera.iyer@northstar.test")
    c1 = await _contract(db_session, "NS-2026-0001")
    daniel = await _user(db_session, "daniel.weber@northstar.test")

    r = await client.patch(
        f"/api/v1/contracts/{c1.id}",
        json={"expiry_date": "2027-04-30"},
        headers={**meera_hdr, **_if_match(c1.version)},
    )
    assert r.status_code == 200
    assert r.json()["notice_deadline"] == "2027-03-01"
    assert await _approval_status(db_session, c1.id, daniel.id) == ReviewStepStatus.IN_REVIEW

    event = await db_session.scalar(
        select(AuditEvent)
        .where(
            AuditEvent.contract_id == c1.id,
            AuditEvent.action == AuditAction.CONTRACT_UPDATED,
        )
        .order_by(AuditEvent.occurred_at.desc())
    )
    assert event is not None
    assert "expiry_date" in event.details["changed_fields"]


async def test_ac_8_36b_unchanged_date_value_does_not_reset_reviews(
    client, db_session, auth_headers
):
    meera_hdr = auth_headers("meera.iyer@northstar.test")
    c1 = await _contract(db_session, "NS-2026-0001")
    meera = await _user(db_session, "meera.iyer@northstar.test")

    r = await client.patch(
        f"/api/v1/contracts/{c1.id}",
        json={"expiry_date": c1.expiry_date.isoformat()},
        headers={**meera_hdr, **_if_match(c1.version)},
    )
    assert r.status_code == 200
    assert await _approval_status(db_session, c1.id, meera.id) == ReviewStepStatus.APPROVED


async def test_ac_8_37_approved_contract_value_change_requires_amendment(
    client, db_session, auth_headers
):
    meera_hdr = auth_headers("meera.iyer@northstar.test")
    c4 = await _contract(db_session, "NS-2026-0004")
    c4.status = ContractStatus.APPROVED
    await db_session.flush()
    original_value = c4.value

    r = await client.patch(
        f"/api/v1/contracts/{c4.id}",
        json={"value": 999999},
        headers={**meera_hdr, **_if_match(c4.version)},
    )
    assert r.status_code == 422
    body = r.json()["error"]
    assert body["code"] == "AMENDMENT_REQUIRED"
    assert body["details"][0]["field"] == "value"

    await db_session.refresh(c4)
    assert c4.value == original_value


async def test_ac_8_37b_active_contract_expiry_change_requires_amendment(
    client, db_session, auth_headers
):
    meera_hdr = auth_headers("meera.iyer@northstar.test")
    c5 = await _contract(db_session, "NS-2026-0005")
    assert c5.status == ContractStatus.ACTIVE

    r = await client.patch(
        f"/api/v1/contracts/{c5.id}",
        json={"expiry_date": "2028-09-30", "title": "Meridian – renamed"},
        headers={**meera_hdr, **_if_match(c5.version)},
    )
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "AMENDMENT_REQUIRED"
    await db_session.refresh(c5)
    assert c5.title == "Meridian Facilities – Cleaning Services"


async def test_ac_8_38_active_contract_next_action_is_editable(client, db_session, auth_headers):
    meera_hdr = auth_headers("meera.iyer@northstar.test")
    c5 = await _contract(db_session, "NS-2026-0005")

    r = await client.patch(
        f"/api/v1/contracts/{c5.id}",
        json={"next_action_text": "Quarterly service review", "category": "FACILITIES"},
        headers={**meera_hdr, **_if_match(c5.version)},
    )
    assert r.status_code == 200
    assert r.json()["next_action"]["text"] == "Quarterly service review"


async def test_ac_8_39_owner_cannot_be_changed_to_an_approver(client, db_session, auth_headers):
    meera_hdr = auth_headers("meera.iyer@northstar.test")
    c1 = await _contract(db_session, "NS-2026-0001")
    daniel = await _user(db_session, "daniel.weber@northstar.test")

    r = await client.patch(
        f"/api/v1/contracts/{c1.id}",
        json={"owner_user_id": str(daniel.id)},
        headers={**meera_hdr, **_if_match(c1.version)},
    )
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "SELF_APPROVAL_NOT_ALLOWED"
    await db_session.refresh(c1)
    assert c1.owner_user_id != daniel.id


async def test_ac_8_40_procurement_cannot_remove_confidential_flag(
    client, db_session, auth_headers
):
    meera_hdr = auth_headers("meera.iyer@northstar.test")
    sup = await db_session.scalar(select(Supplier).where(Supplier.supplier_code == "SUP-0001"))
    kavya = await _user(db_session, "kavya.rao@northstar.test")
    assert sup is not None

    created = await client.post(
        "/api/v1/contracts",
        json={
            "title": "Confidential HR Services",
            "supplier_id": str(sup.id),
            "owner_user_id": str(kavya.id),
            "contract_type": "SERVICES",
            "category": "CONSULTING",
            "start_date": "2026-01-01",
            "expiry_date": "2027-12-31",
            "notice_period_days": 60,
            "confidential": True,
        },
        headers=meera_hdr,
    )
    assert created.status_code == 201
    contract_id = created.json()["id"]

    r = await client.patch(
        f"/api/v1/contracts/{contract_id}",
        json={"confidential": False},
        headers={**meera_hdr, "If-Match": created.headers["ETag"]},
    )
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "CONFIDENTIAL_UNSET_ADMIN_ONLY"

    denied = list(
        (
            await db_session.scalars(
                select(AuditEvent).where(
                    AuditEvent.action == AuditAction.PERMISSION_DENIED,
                    AuditEvent.contract_id == uuid.UUID(contract_id),
                )
            )
        ).all()
    )
    assert any(ev.details.get("error_code") == "CONFIDENTIAL_UNSET_ADMIN_ONLY" for ev in denied)

    still = await client.get(f"/api/v1/contracts/{contract_id}", headers=meera_hdr)
    assert still.json()["confidential"] is True


async def test_ac_8_41_admin_can_remove_confidential_flag(client, db_session, auth_headers):
    admin_hdr = auth_headers("admin@northstar.test")
    c7 = await _contract(db_session, "NS-2026-0007")
    assert c7.confidential is True

    r = await client.patch(
        f"/api/v1/contracts/{c7.id}",
        json={"confidential": False},
        headers={**admin_hdr, **_if_match(c7.version)},
    )
    assert r.status_code == 200
    assert r.json()["confidential"] is False


async def test_ac_8_42_procurement_can_set_confidential_flag(client, db_session, auth_headers):
    meera_hdr = auth_headers("meera.iyer@northstar.test")
    c1 = await _contract(db_session, "NS-2026-0001")

    r = await client.patch(
        f"/api/v1/contracts/{c1.id}",
        json={"confidential": True},
        headers={**meera_hdr, **_if_match(c1.version)},
    )
    assert r.status_code == 200
    assert r.json()["confidential"] is True
