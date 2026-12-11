"""API tests for CC-08 T2 managed documents (create, version, update, archive, file, rules)."""

import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.contracts.models import Contract
from app.core.audit import AuditEvent
from app.core.enums import AuditAction, UserRole
from app.documents.extraction import PDF_MIME
from app.suppliers.models import Supplier
from app.users.models import User
from seed import build_synthetic_pdf


@pytest.mark.asyncio
async def test_ac_19_1_iso_certificate_requires_expiry_date(
    client: AsyncClient,
    db_session: AsyncSession,
    auth_headers,
):
    supplier = await db_session.scalar(select(Supplier).limit(1))
    assert supplier is not None
    pdf = build_synthetic_pdf("ISO 27001", "Cert", ["Valid certificate"])

    # Missing expiry_date -> 422
    resp_bad = await client.post(
        "/api/v1/documents",
        headers=auth_headers("meera.iyer@northstar.test"),
        files={"file": ("iso.pdf", pdf, PDF_MIME)},
        data={
            "owner_type": "SUPPLIER",
            "supplier_id": str(supplier.id),
            "doc_type": "ISO_CERTIFICATE",
            "title": "ISO 27001 Certificate",
        },
    )
    assert resp_bad.status_code == 422
    assert resp_bad.json()["error"]["code"] == "EXPIRY_DATE_REQUIRED"

    # With expiry_date -> 201 v1 current
    resp_ok = await client.post(
        "/api/v1/documents",
        headers=auth_headers("meera.iyer@northstar.test"),
        files={"file": ("iso.pdf", pdf, PDF_MIME)},
        data={
            "owner_type": "SUPPLIER",
            "supplier_id": str(supplier.id),
            "doc_type": "ISO_CERTIFICATE",
            "title": "ISO 27001 Certificate",
            "expiry_date": "2027-06-30",
        },
    )
    assert resp_ok.status_code == 201, resp_ok.text
    body = resp_ok.json()
    assert body["current_version_no"] == 1
    assert body["current_version"]["version_no"] == 1
    assert body["current_version"]["superseded_at"] is None
    assert body["expiry_date"] == "2027-06-30"


@pytest.mark.asyncio
async def test_ac_19_2_new_version_supersedes_previous(
    client: AsyncClient,
    auth_headers,
):
    pdf_v1 = build_synthetic_pdf("Policy", "v1", ["Section 1"])
    create_resp = await client.post(
        "/api/v1/documents",
        headers=auth_headers("meera.iyer@northstar.test"),
        files={"file": ("policy_v1.pdf", pdf_v1, PDF_MIME)},
        data={
            "owner_type": "LIBRARY",
            "doc_type": "POLICY",
            "title": "Procurement Policy",
        },
    )
    assert create_resp.status_code == 201
    doc_id = create_resp.json()["id"]
    etag = create_resp.headers["ETag"]

    pdf_v2 = build_synthetic_pdf("Policy", "v2", ["Section 2 updated"])
    v2_resp = await client.post(
        f"/api/v1/documents/{doc_id}/versions",
        headers={**auth_headers("meera.iyer@northstar.test"), "If-Match": etag},
        files={"file": ("policy_v2.pdf", pdf_v2, PDF_MIME)},
        data={"note": "Annual update"},
    )
    assert v2_resp.status_code == 201, v2_resp.text
    assert v2_resp.json()["version_no"] == 2

    detail = (
        await client.get(
            f"/api/v1/documents/{doc_id}",
            headers=auth_headers("meera.iyer@northstar.test"),
        )
    ).json()
    assert detail["current_version_no"] == 2
    assert len(detail["versions"]) == 2
    v2, v1 = detail["versions"][0], detail["versions"][1]
    assert v2["version_no"] == 2
    assert v2["superseded_at"] is None
    assert v1["version_no"] == 1
    assert v1["superseded_at"] is not None


@pytest.mark.asyncio
async def test_ac_19_3_contract_owner_can_upload_non_owner_forbidden(
    client: AsyncClient,
    db_session: AsyncSession,
    auth_headers,
):
    c1 = await db_session.scalar(select(Contract).where(Contract.contract_ref == "NS-2026-0001"))
    assert c1 is not None
    owner = await db_session.scalar(select(User).where(User.id == c1.owner_user_id))
    assert owner is not None

    other_bo = await db_session.scalar(
        select(User).where(User.role == UserRole.BUSINESS_OWNER, User.id != c1.owner_user_id)
    )
    assert other_bo is not None
    # Make C1 visible to other_bo via next_action_owner_id without making them the contract owner
    c1.next_action_owner_id = other_bo.id
    await db_session.flush()

    pdf = build_synthetic_pdf("SOW", "C1", ["Deliverables"])
    # Owner succeeds
    resp_owner = await client.post(
        "/api/v1/documents",
        headers=auth_headers(owner.email),
        files={"file": ("sow_c1.pdf", pdf, PDF_MIME)},
        data={
            "owner_type": "CONTRACT",
            "contract_id": str(c1.id),
            "doc_type": "SOW",
            "title": "C1 Statement of Work",
        },
    )
    assert resp_owner.status_code == 201, resp_owner.text

    # Non-owner Business Owner gets 403 + PERMISSION_DENIED audit
    resp_other = await client.post(
        "/api/v1/documents",
        headers=auth_headers(other_bo.email),
        files={"file": ("sow_other.pdf", build_synthetic_pdf("SOW2", "x", ["y"]), PDF_MIME)},
        data={
            "owner_type": "CONTRACT",
            "contract_id": str(c1.id),
            "doc_type": "SOW",
            "title": "Unauthorized SOW",
        },
    )
    assert resp_other.status_code == 403
    audit = await db_session.scalar(
        select(AuditEvent)
        .where(
            AuditEvent.actor_user_id == other_bo.id,
            AuditEvent.action == AuditAction.PERMISSION_DENIED,
        )
        .order_by(AuditEvent.occurred_at.desc())
    )
    assert audit is not None


@pytest.mark.asyncio
async def test_ac_19_4_library_write_restricted_to_procurement_and_admin(
    client: AsyncClient,
    auth_headers,
):
    pdf = build_synthetic_pdf("Template", "MSA", ["Clause 1"])
    # Legal cannot upload library doc
    resp_legal = await client.post(
        "/api/v1/documents",
        headers=auth_headers("daniel.weber@northstar.test"),
        files={"file": ("msa.pdf", pdf, PDF_MIME)},
        data={
            "owner_type": "LIBRARY",
            "doc_type": "CONTRACT_TEMPLATE",
            "title": "MSA Template",
        },
    )
    assert resp_legal.status_code == 403

    # Procurement uploads it
    resp_proc = await client.post(
        "/api/v1/documents",
        headers=auth_headers("meera.iyer@northstar.test"),
        files={"file": ("msa.pdf", pdf, PDF_MIME)},
        data={
            "owner_type": "LIBRARY",
            "doc_type": "CONTRACT_TEMPLATE",
            "title": "MSA Template",
        },
    )
    assert resp_proc.status_code == 201
    doc_id = resp_proc.json()["id"]
    etag = resp_proc.headers["ETag"]

    # Legal sees it in list and cannot archive it
    list_legal = await client.get(
        "/api/v1/documents?owner_type=LIBRARY",
        headers=auth_headers("daniel.weber@northstar.test"),
    )
    assert list_legal.status_code == 200
    assert any(item["id"] == doc_id for item in list_legal.json()["items"])

    arch_legal = await client.post(
        f"/api/v1/documents/{doc_id}/archive",
        headers={**auth_headers("daniel.weber@northstar.test"), "If-Match": etag},
        json={"reason": "Should fail"},
    )
    assert arch_legal.status_code == 403


@pytest.mark.asyncio
async def test_ac_19_7_duplicate_file_warning_and_acknowledge(
    client: AsyncClient,
    db_session: AsyncSession,
    auth_headers,
):
    pdf = build_synthetic_pdf("Dup", "v1", ["Same bytes"])
    r1 = await client.post(
        "/api/v1/documents",
        headers=auth_headers("meera.iyer@northstar.test"),
        files={"file": ("dup1.pdf", pdf, PDF_MIME)},
        data={"owner_type": "LIBRARY", "doc_type": "POLICY", "title": "Policy One"},
    )
    assert r1.status_code == 201
    doc1_id = r1.json()["id"]

    # Same file, same owner, no acknowledgement -> 409 DUPLICATE_FILE
    r2 = await client.post(
        "/api/v1/documents",
        headers=auth_headers("meera.iyer@northstar.test"),
        files={"file": ("dup2.pdf", pdf, PDF_MIME)},
        data={"owner_type": "LIBRARY", "doc_type": "POLICY", "title": "Policy Two"},
    )
    assert r2.status_code == 409
    assert r2.json()["error"]["code"] == "DUPLICATE_FILE"
    assert doc1_id in r2.json()["error"]["details"][0]["issue"]

    # With acknowledge_duplicate=true -> 201 and audited
    r3 = await client.post(
        "/api/v1/documents",
        headers=auth_headers("meera.iyer@northstar.test"),
        files={"file": ("dup2.pdf", pdf, PDF_MIME)},
        data={
            "owner_type": "LIBRARY",
            "doc_type": "POLICY",
            "title": "Policy Two",
            "acknowledge_duplicate": "true",
        },
    )
    assert r3.status_code == 201
    doc2_id = uuid.UUID(r3.json()["id"])
    audit = await db_session.scalar(
        select(AuditEvent).where(
            AuditEvent.entity_id == doc2_id,
            AuditEvent.action == AuditAction.DOCUMENT_CREATED,
        )
    )
    assert audit is not None
    assert audit.details.get("duplicate_acknowledged") is True


@pytest.mark.asyncio
async def test_ac_19_8_archive_requires_reason_and_hides_by_default(
    client: AsyncClient,
    auth_headers,
):
    pdf = build_synthetic_pdf("Old", "v1", ["Obsolete policy"])
    r1 = await client.post(
        "/api/v1/documents",
        headers=auth_headers("meera.iyer@northstar.test"),
        files={"file": ("old.pdf", pdf, PDF_MIME)},
        data={"owner_type": "LIBRARY", "doc_type": "POLICY", "title": "Old Policy"},
    )
    assert r1.status_code == 201
    doc_id = r1.json()["id"]
    ver_id = r1.json()["current_version"]["id"]
    etag = r1.headers["ETag"]

    # Missing/short reason -> 422
    bad_arch = await client.post(
        f"/api/v1/documents/{doc_id}/archive",
        headers={**auth_headers("meera.iyer@northstar.test"), "If-Match": etag},
        json={"reason": ""},
    )
    assert bad_arch.status_code == 422

    # Valid archive
    ok_arch = await client.post(
        f"/api/v1/documents/{doc_id}/archive",
        headers={**auth_headers("meera.iyer@northstar.test"), "If-Match": etag},
        json={"reason": "Superseded by 2027 SOP"},
    )
    assert ok_arch.status_code == 200
    assert ok_arch.json()["status"] == "ARCHIVED"
    assert ok_arch.json()["archived_reason"] == "Superseded by 2027 SOP"

    # Hidden from default list
    default_list = await client.get(
        "/api/v1/documents",
        headers=auth_headers("meera.iyer@northstar.test"),
    )
    assert all(item["id"] != doc_id for item in default_list.json()["items"])

    # Procurement can see with include_archived=true; Legal cannot
    proc_list = await client.get(
        "/api/v1/documents?include_archived=true",
        headers=auth_headers("meera.iyer@northstar.test"),
    )
    assert any(item["id"] == doc_id for item in proc_list.json()["items"])

    legal_list = await client.get(
        "/api/v1/documents?include_archived=true",
        headers=auth_headers("daniel.weber@northstar.test"),
    )
    assert all(item["id"] != doc_id for item in legal_list.json()["items"])

    # File download and metadata still work
    file_resp = await client.get(
        f"/api/v1/documents/{doc_id}/versions/{ver_id}/file",
        headers=auth_headers("meera.iyer@northstar.test"),
    )
    assert file_resp.status_code == 200
    assert file_resp.content == pdf
