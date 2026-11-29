"""Tests for confidential contract access control, creator visibility, and auditing."""

import pytest
from sqlalchemy import select

from app.auth.config import get_auth_settings
from app.contracts.models import Contract, ContractVersion
from app.core.audit import AuditEvent
from app.core.enums import AuditAction
from app.suppliers.models import Supplier
from app.users.models import User


@pytest.mark.parametrize("mode", ["SCOPED", "ALL"])
async def test_confidential_contract_hidden_from_unassigned_procurement(
    client, db_session, auth_headers, monkeypatch, mode
):
    """Unassigned Procurement gets 404 + PERMISSION_DENIED on confidential C7 in both modes."""
    monkeypatch.setattr(get_auth_settings(), "visibility_mode", mode)

    c7 = await db_session.scalar(select(Contract).where(Contract.contract_ref == "NS-2026-0007"))
    assert c7 is not None
    assert c7.confidential is True

    meera = await db_session.scalar(select(User).where(User.email == "meera.iyer@northstar.test"))
    assert meera is not None

    meera_hdr = auth_headers("meera.iyer@northstar.test")

    # Missing from list and search
    lst = await client.get("/api/v1/contracts", headers=meera_hdr)
    assert lst.status_code == 200
    assert all(item["contract_ref"] != "NS-2026-0007" for item in lst.json()["items"])

    search = await client.get("/api/v1/contracts?q=lexis", headers=meera_hdr)
    assert search.status_code == 200
    assert search.json()["total"] == 0

    # Detail returns 404 + PERMISSION_DENIED
    detail = await client.get(f"/api/v1/contracts/{c7.id}", headers=meera_hdr)
    assert detail.status_code == 404
    assert detail.json()["error"]["code"] == "CONTRACT_NOT_FOUND"

    # File download returns 404 + PERMISSION_DENIED
    ver_id = await db_session.scalar(
        select(ContractVersion.id).where(ContractVersion.contract_id == c7.id).limit(1)
    )
    assert ver_id is not None
    file_resp = await client.get(
        f"/api/v1/contracts/{c7.id}/versions/{ver_id}/file", headers=meera_hdr
    )
    assert file_resp.status_code == 404

    # PATCH returns 404 + PERMISSION_DENIED
    patch_resp = await client.patch(
        f"/api/v1/contracts/{c7.id}",
        headers={**meera_hdr, "If-Match": f'"{c7.version}"'},
        json={"title": "Attempted override"},
    )
    assert patch_resp.status_code == 404

    denials = list(
        (
            await db_session.scalars(
                select(AuditEvent).where(
                    AuditEvent.action == AuditAction.PERMISSION_DENIED,
                    AuditEvent.actor_user_id == meera.id,
                    AuditEvent.contract_id == c7.id,
                )
            )
        ).all()
    )
    assert len(denials) >= 3


async def test_confidential_contract_visible_to_admin_owner_approver_and_creator(
    client, db_session, auth_headers
):
    """Admin, owner, assigned approver, and creator can see and read confidential contracts."""
    c7 = await db_session.scalar(select(Contract).where(Contract.contract_ref == "NS-2026-0007"))
    assert c7 is not None
    ver_id = await db_session.scalar(
        select(ContractVersion.id).where(ContractVersion.contract_id == c7.id).limit(1)
    )

    for email in (
        "admin@northstar.test",
        "kavya.rao@northstar.test",
        "nina.patel@northstar.test",
    ):
        hdr = auth_headers(email)
        search = await client.get("/api/v1/contracts?q=lexis", headers=hdr)
        assert search.status_code == 200
        assert search.json()["total"] == 1
        assert search.json()["items"][0]["confidential"] is True

        detail = await client.get(f"/api/v1/contracts/{c7.id}", headers=hdr)
        assert detail.status_code == 200
        assert detail.json()["confidential"] is True

        file_resp = await client.get(
            f"/api/v1/contracts/{c7.id}/versions/{ver_id}/file", headers=hdr
        )
        assert file_resp.status_code == 200

    # Procurement creator retains access after creating a confidential contract for another owner
    supplier = await db_session.scalar(select(Supplier).limit(1))
    tom = await db_session.scalar(select(User).where(User.email == "tom.becker@northstar.test"))
    assert supplier is not None and tom is not None

    meera_hdr = auth_headers("meera.iyer@northstar.test")
    created = await client.post(
        "/api/v1/contracts",
        headers=meera_hdr,
        json={
            "title": "Executive Advisory Confidential",
            "supplier_id": str(supplier.id),
            "owner_user_id": str(tom.id),
            "contract_type": "SERVICES",
            "category": "CONSULTING",
            "status": "DRAFT",
            "start_date": "2026-11-01",
            "expiry_date": "2027-11-30",
            "notice_period_days": 60,
            "confidential": True,
        },
    )
    assert created.status_code == 201
    new_id = created.json()["id"]
    assert created.json()["confidential"] is True

    # Creator (Meera) and Owner (Tom) can see it; unassigned Legal (Daniel) cannot
    assert (await client.get(f"/api/v1/contracts/{new_id}", headers=meera_hdr)).status_code == 200
    assert (
        await client.get(
            f"/api/v1/contracts/{new_id}", headers=auth_headers("tom.becker@northstar.test")
        )
    ).status_code == 200
    assert (
        await client.get(
            f"/api/v1/contracts/{new_id}", headers=auth_headers("daniel.weber@northstar.test")
        )
    ).status_code == 404


async def test_confidential_flag_change_is_audited_and_enforced(
    client, db_session, auth_headers
):
    """Toggling confidential via PATCH is audited and immediately updates visibility."""
    c1 = await db_session.scalar(select(Contract).where(Contract.contract_ref == "NS-2026-0001"))
    assert c1 is not None and c1.confidential is False

    admin_hdr = auth_headers("admin@northstar.test")
    # Make C1 confidential
    r1 = await client.patch(
        f"/api/v1/contracts/{c1.id}",
        headers={**admin_hdr, "If-Match": f'"{c1.version}"'},
        json={"confidential": True},
    )
    assert r1.status_code == 200
    assert r1.json()["confidential"] is True

    # Unassigned Nina (not owner/approver on C1) now gets 404
    nina_hdr = auth_headers("nina.patel@northstar.test")
    assert (await client.get(f"/api/v1/contracts/{c1.id}", headers=nina_hdr)).status_code == 404

    # Toggle back to non-confidential
    r2 = await client.patch(
        f"/api/v1/contracts/{c1.id}",
        headers={**admin_hdr, "If-Match": f'"{r1.json()["version"]}"'},
        json={"confidential": False},
    )
    assert r2.status_code == 200
    assert r2.json()["confidential"] is False

    events = list(
        (
            await db_session.scalars(
                select(AuditEvent)
                .where(
                    AuditEvent.contract_id == c1.id,
                    AuditEvent.action == AuditAction.CONTRACT_UPDATED,
                )
                .order_by(AuditEvent.occurred_at.desc())
            )
        ).all()
    )
    assert len(events) >= 2
    assert "confidential" in events[0].details.get("changed_fields", [])
    assert events[0].details.get("confidential") is False
    assert "confidential" in events[1].details.get("changed_fields", [])
    assert events[1].details.get("confidential") is True


async def test_confidential_approvers_update_denied_with_404_and_audit(
    client, db_session, auth_headers
):
    """Unassigned Procurement gets 404 + PERMISSION_DENIED on PUT /approvers for confidential C7."""
    c7 = await db_session.scalar(select(Contract).where(Contract.contract_ref == "NS-2026-0007"))
    meera = await db_session.scalar(select(User).where(User.email == "meera.iyer@northstar.test"))
    assert c7 is not None and meera is not None

    meera_hdr = auth_headers("meera.iyer@northstar.test")
    resp = await client.put(
        f"/api/v1/contracts/{c7.id}/approvers",
        headers={**meera_hdr, "If-Match": f'"{c7.version}"'},
        json={"approvers": [{"approver_user_id": str(meera.id), "approver_role": "PROCUREMENT"}]},
    )
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "CONTRACT_NOT_FOUND"

    denials = list(
        (
            await db_session.scalars(
                select(AuditEvent).where(
                    AuditEvent.action == AuditAction.PERMISSION_DENIED,
                    AuditEvent.actor_user_id == meera.id,
                    AuditEvent.contract_id == c7.id,
                )
            )
        ).all()
    )
    assert any(
        ev.details.get("path") == f"/api/v1/contracts/{c7.id}/approvers"
        and ev.details.get("method") == "PUT"
        for ev in denials
    )


async def test_confidential_version_upload_denied_with_404_and_audit(
    client, db_session, auth_headers
):
    """Unassigned Procurement gets 404 + PERMISSION_DENIED on POST /versions for confidential C7."""
    c7 = await db_session.scalar(select(Contract).where(Contract.contract_ref == "NS-2026-0007"))
    meera = await db_session.scalar(select(User).where(User.email == "meera.iyer@northstar.test"))
    assert c7 is not None and meera is not None

    meera_hdr = auth_headers("meera.iyer@northstar.test")
    pdf_bytes = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"
    resp = await client.post(
        f"/api/v1/contracts/{c7.id}/versions",
        headers={**meera_hdr, "If-Match": f'"{c7.version}"'},
        data={"version_status": "DRAFT"},
        files={"file": ("Sneak_v2.pdf", pdf_bytes, "application/pdf")},
    )
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "CONTRACT_NOT_FOUND"

    denials = list(
        (
            await db_session.scalars(
                select(AuditEvent).where(
                    AuditEvent.action == AuditAction.PERMISSION_DENIED,
                    AuditEvent.actor_user_id == meera.id,
                    AuditEvent.contract_id == c7.id,
                )
            )
        ).all()
    )
    assert any(
        ev.details.get("path") == f"/api/v1/contracts/{c7.id}/versions"
        and ev.details.get("method") == "POST"
        for ev in denials
    )
