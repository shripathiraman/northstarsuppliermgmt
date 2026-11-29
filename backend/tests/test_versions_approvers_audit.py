"""Tests for US-6, US-9, US-10, AC-X.1, and AC-X.2 (Versions, View source, Approvers, Audit)."""

import hashlib
import io
import uuid

import pytest
from docx import Document
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.exc import DBAPIError

from app.auth.config import get_auth_settings
from app.contracts import approver_service
from app.contracts.models import Contract, ContractVersion
from app.contracts.schemas import ApprovalInput
from app.contracts.version_service import get_storage
from app.core.audit import AuditEvent
from app.core.config import get_core_settings
from app.core.enums import ApprovalStatus, ApproverRole, AuditAction, VersionStatus
from app.core.exceptions import AppError
from app.core.storage import PostgresDocumentStorage, StorageUnavailableError
from app.main import app
from app.users.models import User


def _make_docx_bytes() -> bytes:
    doc = Document()
    doc.add_paragraph("Northstar test DOCX")
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


async def test_version_upload_supersede_and_view_source(client, db_session, auth_headers):
    """AC-6.1..AC-6.5, AC-9.1..AC-9.2, AC-9.7, Q49: Upload DRAFT, approve via reviews, supersede previous, stream PDF/DOCX."""
    meera_hdr = auth_headers("meera.iyer@northstar.test")
    daniel_hdr = auth_headers("daniel.weber@northstar.test")
    sofia_hdr = auth_headers("sofia.marques@northstar.test")
    c1 = await db_session.scalar(select(Contract).where(Contract.contract_ref == "NS-2026-0001"))
    c3 = await db_session.scalar(select(Contract).where(Contract.contract_ref == "NS-2026-0003"))
    assert c1 and c3

    pdf_bytes = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"

    # Q49: Direct upload with version_status=APPROVED is rejected without review
    r_direct_approved = await client.post(
        f"/api/v1/contracts/{c1.id}/versions",
        data={"version_status": "APPROVED"},
        files={"file": ("Apex_bypass.pdf", pdf_bytes, "application/pdf")},
        headers=meera_hdr,
    )
    assert r_direct_approved.status_code == 422
    assert r_direct_approved.json()["error"]["code"] == "VERSION_APPROVAL_REQUIRES_REVIEW"

    # Upload v4 DRAFT PDF -> resets Meera's prior DONE review on v3 to PENDING
    c1_etag = (await client.get(f"/api/v1/contracts/{c1.id}", headers=meera_hdr)).headers.get("ETag", f'"{c1.version}"')
    r_v4 = await client.post(
        f"/api/v1/contracts/{c1.id}/versions",
        data={"version_status": "DRAFT", "note": "Redline v4"},
        files={"file": ("Apex_v4.pdf", pdf_bytes, "application/pdf")},
        headers={**meera_hdr, "If-Match": c1_etag},
    )
    assert r_v4.status_code == 201
    v4 = r_v4.json()
    assert v4["version_no"] == 4
    assert v4["version_status"] == "DRAFT"
    assert v4["note"] == "Redline v4"

    # Upload v5 DRAFT PDF
    c1_etag = r_v4.headers.get("ETag", f'"{c1.version + 1}"')
    r_v5 = await client.post(
        f"/api/v1/contracts/{c1.id}/versions",
        data={"version_status": "DRAFT"},
        files={"file": ("Apex_v5.pdf", pdf_bytes, "application/pdf")},
        headers={**meera_hdr, "If-Match": c1_etag},
    )
    assert r_v5.status_code == 201
    v5 = r_v5.json()
    assert v5["version_no"] == 5
    assert v5["version_status"] == "DRAFT"

    # All assigned approvers submit DONE -> latest DRAFT (v5) becomes APPROVED, v3 becomes SUPERSEDED
    for hdr in (meera_hdr, daniel_hdr, sofia_hdr):
        r_dec = await client.post(
            f"/api/v1/contracts/{c1.id}/approvers/decision",
            json={"decision": "DONE"},
            headers=hdr,
        )
        assert r_dec.status_code == 200

    versions = (await client.get(f"/api/v1/contracts/{c1.id}/versions", headers=meera_hdr)).json()
    by_no = {v["version_no"]: v for v in versions}
    assert by_no[3]["version_status"] == "SUPERSEDED"
    assert by_no[5]["version_status"] == "APPROVED"

    # View source PDF -> inline + DOCUMENT_VIEWED audit event
    r_pdf = await client.get(f"/api/v1/contracts/{c1.id}/versions/{v5['id']}/file", headers=meera_hdr)
    assert r_pdf.status_code == 200
    assert r_pdf.content == pdf_bytes
    assert r_pdf.headers["content-type"].startswith("application/pdf")
    assert "inline" in r_pdf.headers["content-disposition"]

    # AC-6.2: View earlier SUPERSEDED version (C1 v1)
    c1_v1 = next(v for v in c1.versions if v.version_no == 1)
    r_v1 = await client.get(f"/api/v1/contracts/{c1.id}/versions/{c1_v1.id}/file", headers=meera_hdr)
    assert r_v1.status_code == 200
    assert r_v1.content.startswith(b"%PDF-")

    activity = (await client.get(f"/api/v1/contracts/{c1.id}/activity?limit=5", headers=meera_hdr)).json()
    assert activity[0]["action"] == "DOCUMENT_VIEWED"
    assert "v1" in activity[0]["label"]

    # View source DOCX (C3 v1) -> attachment
    c3_v1 = await db_session.scalar(select(ContractVersion).where(ContractVersion.contract_id == c3.id).order_by(ContractVersion.version_no.desc()).limit(1))
    r_docx = await client.get(f"/api/v1/contracts/{c3.id}/versions/{c3_v1.id}/file", headers=meera_hdr)
    assert r_docx.status_code == 200
    assert "attachment" in r_docx.headers["content-disposition"]

    # Upload valid DOCX as DRAFT
    docx_bytes = _make_docx_bytes()
    c3_etag = (await client.get(f"/api/v1/contracts/{c3.id}", headers=meera_hdr)).headers.get("ETag", f'"{c3.version}"')
    r_up_docx = await client.post(
        f"/api/v1/contracts/{c3.id}/versions",
        data={"version_status": "DRAFT"},
        files={
            "file": (
                "Vertex_v2.docx",
                docx_bytes,
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
        headers={**meera_hdr, "If-Match": c3_etag},
    )
    assert r_up_docx.status_code == 201
    assert r_up_docx.json()["version_no"] == 2
    assert r_up_docx.json()["version_status"] == "DRAFT"


async def test_version_upload_negative_and_storage_errors(client, db_session, auth_headers):
    """AC-9.3..AC-9.6, AC-9.8, AC-6.6: Spoofed MIME, >20MB, 0-byte, storage 503 rollback, missing bytes 404."""
    meera_hdr = auth_headers("meera.iyer@northstar.test")
    legal_hdr = auth_headers("daniel.weber@northstar.test")
    c1 = await db_session.scalar(select(Contract).where(Contract.contract_ref == "NS-2026-0001"))
    meera = await db_session.scalar(select(User).where(User.email == "meera.iyer@northstar.test"))
    assert c1 is not None and meera is not None

    # AC-9.8: Legal cannot upload
    r_forbid = await client.post(
        f"/api/v1/contracts/{c1.id}/versions",
        data={"version_status": "DRAFT"},
        files={"file": ("x.pdf", b"%PDF-1.4\n%%EOF", "application/pdf")},
        headers=legal_hdr,
    )
    assert r_forbid.status_code == 403

    # AC-9.3: .exe renamed to .pdf -> 415 UNSUPPORTED_FILE_TYPE
    r_exe = await client.post(
        f"/api/v1/contracts/{c1.id}/versions",
        data={"version_status": "DRAFT"},
        files={"file": ("malware.pdf", b"MZ\x90\x00\x03\x00\x00\x00", "application/pdf")},
        headers=meera_hdr,
    )
    assert r_exe.status_code == 415
    assert r_exe.json()["error"]["code"] == "UNSUPPORTED_FILE_TYPE"

    # AC-9.5: 0-byte file -> 422 EMPTY_FILE
    r_empty = await client.post(
        f"/api/v1/contracts/{c1.id}/versions",
        data={"version_status": "DRAFT"},
        files={"file": ("empty.pdf", b"", "application/pdf")},
        headers=meera_hdr,
    )
    assert r_empty.status_code == 422
    assert r_empty.json()["error"]["code"] == "EMPTY_FILE"

    # AC-9.4: > 20 MB -> 413 FILE_TOO_LARGE
    big = b"%PDF-1.4\n" + (b"0" * (20 * 1024 * 1024 + 10))
    r_big = await client.post(
        f"/api/v1/contracts/{c1.id}/versions",
        data={"version_status": "DRAFT"},
        files={"file": ("big.pdf", big, "application/pdf")},
        headers=meera_hdr,
    )
    assert r_big.status_code == 413
    assert r_big.json()["error"]["code"] == "FILE_TOO_LARGE"

    c1_id = c1.id
    meera_id = meera.id
    # AC-9.6: Storage write fails -> 503 STORAGE_UNAVAILABLE and version row rolled back
    before_count = await db_session.scalar(
        select(func.count(ContractVersion.id)).where(ContractVersion.contract_id == c1_id)
    )

    class FailingStorage(PostgresDocumentStorage):
        async def save(self, db, version_id, content):
            raise StorageUnavailableError("DB bytea storage error")

    c1_etag = (await client.get(f"/api/v1/contracts/{c1_id}", headers=meera_hdr)).headers.get("ETag", f'"{c1.version}"')
    app.dependency_overrides[get_storage] = lambda: FailingStorage()
    r_503 = await client.post(
        f"/api/v1/contracts/{c1_id}/versions",
        data={"version_status": "DRAFT"},
        files={"file": ("v4.pdf", b"%PDF-1.4\n%%EOF", "application/pdf")},
        headers={**meera_hdr, "If-Match": c1_etag},
    )
    assert r_503.status_code == 503
    assert r_503.json()["error"]["code"] == "STORAGE_UNAVAILABLE"

    after_count = await db_session.scalar(
        select(func.count(ContractVersion.id)).where(ContractVersion.contract_id == c1_id)
    )
    assert after_count == before_count

    # Restore default storage for AC-6.6
    app.dependency_overrides.pop(get_storage, None)

    # AC-6.6: Metadata row exists without corresponding contract_version_files row -> 404 FILE_NOT_FOUND
    orphan_ver = ContractVersion(
        contract_id=c1_id,
        version_no=99,
        version_status=VersionStatus.DRAFT,
        file_name="orphan.pdf",
        mime_type="application/pdf",
        size_bytes=12,
        sha256=hashlib.sha256(b"orphan").hexdigest(),
        uploaded_by=meera_id,
    )
    db_session.add(orphan_ver)
    await db_session.flush()

    r_missing = await client.get(
        f"/api/v1/contracts/{c1_id}/versions/{orphan_ver.id}/file",
        headers=meera_hdr,
    )
    assert r_missing.status_code == 404
    assert r_missing.json()["error"]["code"] == "FILE_NOT_FOUND"


async def test_approvers_put_self_approval_duplicate_and_rbac(client, db_session, auth_headers):
    """AC-10.1..AC-10.6: Replace approvers, reject self-approval and duplicates, enforce RBAC."""
    meera_hdr = auth_headers("meera.iyer@northstar.test")
    owner_hdr = auth_headers("kavya.rao@northstar.test")

    c4 = await db_session.scalar(select(Contract).where(Contract.contract_ref == "NS-2026-0004"))
    meera = await db_session.scalar(select(User).where(User.email == "meera.iyer@northstar.test"))
    sofia = await db_session.scalar(select(User).where(User.email == "sofia.marques@northstar.test"))
    lucas = await db_session.scalar(select(User).where(User.email == "lucas.klein@northstar.test"))
    kavya = await db_session.scalar(select(User).where(User.email == "kavya.rao@northstar.test"))
    assert c4 and meera and sofia and lucas and kavya

    # AC-10.6: Business owner cannot PUT approvers (RBAC check fires before version check)
    r_forbid = await client.put(
        f"/api/v1/contracts/{c4.id}/approvers",
        json={"approvers": []},
        headers=owner_hdr,
    )
    assert r_forbid.status_code == 403

    # Fetch current ETag for version-required calls
    c4_etag = (await client.get(f"/api/v1/contracts/{c4.id}", headers=meera_hdr)).headers.get("ETag", f'"{c4.version}"')

    # AC-10.3: Self-approval (Kavya owns C4)
    r_self = await client.put(
        f"/api/v1/contracts/{c4.id}/approvers",
        json={
            "approvers": [
                {"approver_user_id": str(kavya.id), "approver_role": "LEGAL", "sequence": 1, "status": "PENDING"}
            ]
        },
        headers={**meera_hdr, "If-Match": c4_etag},
    )
    assert r_self.status_code == 422
    assert r_self.json()["error"]["code"] == "SELF_APPROVAL_NOT_ALLOWED"

    # AC-10.4: Duplicate approver
    r_dup = await client.put(
        f"/api/v1/contracts/{c4.id}/approvers",
        json={
            "approvers": [
                {"approver_user_id": str(sofia.id), "approver_role": "FINANCE", "sequence": 1, "status": "PENDING"},
                {"approver_user_id": str(sofia.id), "approver_role": "FINANCE", "sequence": 2, "status": "PENDING"},
            ]
        },
        headers={**meera_hdr, "If-Match": c4_etag},
    )
    assert r_dup.status_code == 422
    assert r_dup.json()["error"]["code"] == "DUPLICATE_APPROVER"

    lucas_before = (await client.get(
        "/api/v1/workspace/summary", headers=auth_headers("lucas.klein@northstar.test")
    )).json()["awaiting_me"]

    # AC-10.1: Assign Meera IN_REVIEW, Sofia PENDING, Lucas PENDING
    r_put = await client.put(
        f"/api/v1/contracts/{c4.id}/approvers",
        json={
            "approvers": [
                {"approver_user_id": str(meera.id), "approver_role": "PROCUREMENT", "sequence": 1, "status": "IN_REVIEW"},
                {"approver_user_id": str(sofia.id), "approver_role": "FINANCE", "sequence": 2, "status": "PENDING"},
                {"approver_user_id": str(lucas.id), "approver_role": "SECURITY", "sequence": 3, "status": "PENDING"},
            ]
        },
        headers={**meera_hdr, "If-Match": c4_etag},
    )
    assert r_put.status_code == 200
    assert len(r_put.json()) == 3

    lucas_summary = (await client.get("/api/v1/workspace/summary", headers=auth_headers("lucas.klein@northstar.test"))).json()
    assert lucas_summary["awaiting_me"] == lucas_before + 1  # C4 added to Lucas's queue


async def test_approvers_replace_removes_visibility_and_rejects_invalid_inputs(
    client, db_session, auth_headers, monkeypatch
):
    """AC-10.2, AC-10.5: Replacing approvers revokes SCOPED visibility; unknown user or invalid status -> 422."""
    meera_hdr = auth_headers("meera.iyer@northstar.test")
    lucas_hdr = auth_headers("lucas.klein@northstar.test")

    c4 = await db_session.scalar(select(Contract).where(Contract.contract_ref == "NS-2026-0004"))
    meera = await db_session.scalar(select(User).where(User.email == "meera.iyer@northstar.test"))
    sofia = await db_session.scalar(select(User).where(User.email == "sofia.marques@northstar.test"))
    lucas = await db_session.scalar(select(User).where(User.email == "lucas.klein@northstar.test"))
    assert c4 and meera and sofia and lucas

    # Fetch current ETag once; version-bumping calls will update it
    async def _c4_etag() -> str:
        return (await client.get(f"/api/v1/contracts/{c4.id}", headers=meera_hdr)).headers.get("ETag", f'"{c4.version}"')

    # AC-10.5: Unknown user -> 422 USER_NOT_FOUND
    r_unk = await client.put(
        f"/api/v1/contracts/{c4.id}/approvers",
        json={
            "approvers": [
                {"approver_user_id": str(uuid.uuid4()), "approver_role": "LEGAL", "sequence": 1, "status": "PENDING"}
            ]
        },
        headers={**meera_hdr, "If-Match": await _c4_etag()},
    )
    assert r_unk.status_code == 422
    assert r_unk.json()["error"]["code"] == "USER_NOT_FOUND"

    # AC-10.5: Invalid status "APPROVED" -> 422 VALIDATION_ERROR (caught by schema before service)
    r_bad_status = await client.put(
        f"/api/v1/contracts/{c4.id}/approvers",
        json={
            "approvers": [
                {"approver_user_id": str(sofia.id), "approver_role": "FINANCE", "sequence": 1, "status": "APPROVED"}
            ]
        },
        headers={**meera_hdr, "If-Match": await _c4_etag()},
    )
    assert r_bad_status.status_code == 422
    assert r_bad_status.json()["error"]["code"] == "VALIDATION_ERROR"

    # AC-10.5: Decision statuses (DONE / RETURNED) cannot be set via PUT /approvers (no approving on behalf)
    daniel = await db_session.scalar(select(User).where(User.email == "daniel.weber@northstar.test"))
    assert daniel is not None
    before_approvals = (await client.get(f"/api/v1/contracts/{c4.id}/approvers", headers=meera_hdr)).json()

    for forbidden_status in ("DONE", "RETURNED"):
        r_decision = await client.put(
            f"/api/v1/contracts/{c4.id}/approvers",
            json={
                "approvers": [
                    {
                        "approver_user_id": str(daniel.id),
                        "approver_role": "LEGAL",
                        "sequence": 1,
                        "status": forbidden_status,
                    },
                    {
                        "approver_user_id": str(sofia.id),
                        "approver_role": "FINANCE",
                        "sequence": 2,
                        "status": "PENDING",
                    },
                ]
            },
            headers={**meera_hdr, "If-Match": await _c4_etag()},
        )
        assert r_decision.status_code == 422
        assert r_decision.json()["error"]["code"] == "VALIDATION_ERROR"

    assert (await client.get(f"/api/v1/contracts/{c4.id}/approvers", headers=meera_hdr)).json() == before_approvals

    # Service-layer defense-in-depth rejects ApprovalStatus.DONE / RETURNED directly too
    bypass_item = ApprovalInput.model_construct(
        approver_user_id=daniel.id,
        approver_role=ApproverRole.LEGAL,
        sequence=1,
        status=ApprovalStatus.DONE,
        due_date=None,
    )
    with pytest.raises(AppError) as exc_info:
        await approver_service.replace_approvers(
            db_session, c4.id, [bypass_item], meera, expected_version=c4.version
        )
    assert exc_info.value.status_code == 422
    assert exc_info.value.code == "APPROVAL_DECISION_NOT_ALLOWED"

    # AC-10.2: Assign 3 approvers (incl. Lucas), then replace with 2 (without Lucas) under SCOPED
    monkeypatch.setattr(get_auth_settings(), "visibility_mode", "SCOPED")
    etag = await _c4_etag()
    r_assign3 = await client.put(
        f"/api/v1/contracts/{c4.id}/approvers",
        json={
            "approvers": [
                {"approver_user_id": str(meera.id), "approver_role": "PROCUREMENT", "sequence": 1, "status": "IN_REVIEW"},
                {"approver_user_id": str(sofia.id), "approver_role": "FINANCE", "sequence": 2, "status": "PENDING"},
                {"approver_user_id": str(lucas.id), "approver_role": "SECURITY", "sequence": 3, "status": "PENDING"},
            ]
        },
        headers={**meera_hdr, "If-Match": etag},
    )
    assert (await client.get(f"/api/v1/contracts/{c4.id}", headers=lucas_hdr)).status_code == 200

    etag = r_assign3.headers.get("ETag", await _c4_etag())
    await client.put(
        f"/api/v1/contracts/{c4.id}/approvers",
        json={
            "approvers": [
                {"approver_user_id": str(meera.id), "approver_role": "PROCUREMENT", "sequence": 1, "status": "IN_REVIEW"},
                {"approver_user_id": str(sofia.id), "approver_role": "FINANCE", "sequence": 2, "status": "PENDING"},
            ]
        },
        headers={**meera_hdr, "If-Match": etag},
    )
    assert (await client.get(f"/api/v1/contracts/{c4.id}", headers=lucas_hdr)).status_code == 404


async def test_version_upload_holds_contract_row_lock(client, db_session, auth_headers):
    """AC-9.7: Upload acquires SELECT ... FOR UPDATE lock on the contract row to serialize version_no."""
    meera_hdr = auth_headers("meera.iyer@northstar.test")
    c1 = await db_session.scalar(select(Contract).where(Contract.contract_ref == "NS-2026-0001"))
    assert c1 is not None

    lock_verified = False

    class LockInspectingStorage(PostgresDocumentStorage):
        async def save(self, db, version_id, content):
            nonlocal lock_verified
            rec = await super().save(db, version_id, content)
            probe_eng = create_engine(get_core_settings().database_url)
            try:
                with probe_eng.connect() as conn:
                    with pytest.raises(DBAPIError):
                        conn.execute(
                            text("SELECT id FROM northstar.contracts WHERE id = :cid FOR UPDATE NOWAIT"),
                            {"cid": c1.id},
                        )
                    lock_verified = True
            finally:
                probe_eng.dispose()
            return rec

    c1_etag = (await client.get(f"/api/v1/contracts/{c1.id}", headers=meera_hdr)).headers.get("ETag", f'"{c1.version}"')
    app.dependency_overrides[get_storage] = lambda: LockInspectingStorage()
    resp = await client.post(
        f"/api/v1/contracts/{c1.id}/versions",
        data={"version_status": "DRAFT"},
        files={"file": ("locked.pdf", b"%PDF-1.4\n%%EOF", "application/pdf")},
        headers={**meera_hdr, "If-Match": c1_etag},
    )
    assert resp.status_code == 201
    assert lock_verified is True


async def test_audit_events_append_only_in_db(db_session):
    """AC-X.2: UPDATE and DELETE on northstar.audit_events are refused by PostgreSQL."""
    with pytest.raises(DBAPIError):
        await db_session.execute(text("UPDATE northstar.audit_events SET entity_type = 'TAMPERED'"))
        await db_session.flush()
    await db_session.rollback()

    with pytest.raises(DBAPIError):
        await db_session.execute(text("DELETE FROM northstar.audit_events"))
        await db_session.flush()
    await db_session.rollback()


async def test_failed_permission_attempts_403_and_404_are_audited(
    client, db_session, auth_headers, monkeypatch
):
    """Q61: Failed permission attempts (403 FORBIDDEN and 404 SCOPED visibility denials) are audited."""
    meera_hdr = auth_headers("meera.iyer@northstar.test")
    kavya_hdr = auth_headers("kavya.rao@northstar.test")
    sofia_hdr = auth_headers("sofia.marques@northstar.test")
    daniel_hdr = auth_headers("daniel.weber@northstar.test")

    c4 = await db_session.scalar(select(Contract).where(Contract.contract_ref == "NS-2026-0004"))
    c5 = await db_session.scalar(select(Contract).where(Contract.contract_ref == "NS-2026-0005"))
    kavya = await db_session.scalar(select(User).where(User.email == "kavya.rao@northstar.test"))
    sofia = await db_session.scalar(select(User).where(User.email == "sofia.marques@northstar.test"))
    daniel = await db_session.scalar(select(User).where(User.email == "daniel.weber@northstar.test"))
    assert c4 and c5 and kavya and sofia and daniel

    # 1. 403 FORBIDDEN on a contract-scoped route (PUT /contracts/{id}/approvers)
    r_403_contract = await client.put(
        f"/api/v1/contracts/{c4.id}/approvers",
        json={"approvers": []},
        headers=kavya_hdr,
    )
    assert r_403_contract.status_code == 403

    contract_403_ev = await db_session.scalar(
        select(AuditEvent)
        .where(
            AuditEvent.action == AuditAction.PERMISSION_DENIED,
            AuditEvent.actor_user_id == kavya.id,
            AuditEvent.contract_id == c4.id,
        )
        .order_by(AuditEvent.occurred_at.desc())
    )
    assert contract_403_ev is not None
    assert contract_403_ev.details["status_code"] == 403
    assert contract_403_ev.details["error_code"] == "FORBIDDEN"
    assert contract_403_ev.details["method"] == "PUT"

    c4_activity = (await client.get(f"/api/v1/contracts/{c4.id}/activity?limit=10", headers=meera_hdr)).json()
    assert any(
        ev["action"] == "PERMISSION_DENIED" and "403 PUT" in ev["label"]
        for ev in c4_activity
    )

    # 2. 403 FORBIDDEN on non-contract route (/admin/users)
    r_403_admin = await client.get("/api/v1/admin/users", headers=sofia_hdr)
    assert r_403_admin.status_code == 403

    admin_403_ev = await db_session.scalar(
        select(AuditEvent)
        .where(
            AuditEvent.action == AuditAction.PERMISSION_DENIED,
            AuditEvent.actor_user_id == sofia.id,
            AuditEvent.contract_id.is_(None),
        )
        .order_by(AuditEvent.occurred_at.desc())
    )
    assert admin_403_ev is not None
    assert admin_403_ev.details["status_code"] == 403
    assert admin_403_ev.details["path"] == "/api/v1/admin/users"

    # 3. 404 CONTRACT_NOT_FOUND visibility denial under SCOPED mode (detail + file stream)
    monkeypatch.setattr(get_auth_settings(), "visibility_mode", "SCOPED")
    r_404_detail = await client.get(f"/api/v1/contracts/{c5.id}", headers=daniel_hdr)
    assert r_404_detail.status_code == 404

    c5_ver_id = await db_session.scalar(select(ContractVersion.id).where(ContractVersion.contract_id == c5.id).order_by(ContractVersion.version_no.desc()).limit(1))
    r_404_file = await client.get(f"/api/v1/contracts/{c5.id}/versions/{c5_ver_id}/file", headers=daniel_hdr)
    assert r_404_file.status_code == 404

    denied_c5_events = list(
        (await db_session.scalars(
            select(AuditEvent).where(
                AuditEvent.action == AuditAction.PERMISSION_DENIED,
                AuditEvent.actor_user_id == daniel.id,
                AuditEvent.contract_id == c5.id,
            )
        )).all()
    )
    assert len(denied_c5_events) >= 2
    assert all(ev.details["status_code"] == 404 for ev in denied_c5_events)
    assert any(ev.details["path"] == f"/api/v1/contracts/{c5.id}" for ev in denied_c5_events)
    assert any(
        ev.details["path"] == f"/api/v1/contracts/{c5.id}/versions/{c5_ver_id}/file"
        for ev in denied_c5_events
    )

    # 4. Genuine missing contract UUID returns 404 without FK error
    missing_id = uuid.uuid4()
    r_missing = await client.get(f"/api/v1/contracts/{missing_id}", headers=daniel_hdr)
    assert r_missing.status_code == 404
    assert r_missing.json()["error"]["code"] == "CONTRACT_NOT_FOUND"


async def test_q49_new_draft_resets_approvals_and_signed_upload_requires_approval(
    client, db_session, auth_headers, monkeypatch
):
    """Q49: Unassigned reviewers cannot decide, new draft resets stale reviews, signed copy requires approval."""
    monkeypatch.setattr(get_auth_settings(), "visibility_mode", "ALL")
    meera_hdr = auth_headers("meera.iyer@northstar.test")
    daniel_hdr = auth_headers("daniel.weber@northstar.test")
    sofia_hdr = auth_headers("sofia.marques@northstar.test")
    lucas_hdr = auth_headers("lucas.klein@northstar.test")

    sup = await db_session.scalar(select(Contract).where(Contract.contract_ref == "NS-2026-0001"))
    assert sup is not None
    c4 = await db_session.scalar(select(Contract).where(Contract.contract_ref == "NS-2026-0004"))
    assert c4 is not None

    pdf_bytes = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"

    # Non-assigned reviewer (Lucas) cannot submit decision on C4 -> 403 FORBIDDEN
    r_unassigned = await client.post(
        f"/api/v1/contracts/{c4.id}/approvers/decision",
        json={"decision": "DONE"},
        headers=lucas_hdr,
    )
    assert r_unassigned.status_code == 403
    assert r_unassigned.json()["error"]["code"] == "FORBIDDEN"

    # Signed copy cannot be uploaded before all reviews are DONE
    c4_etag = (await client.get(f"/api/v1/contracts/{c4.id}", headers=meera_hdr)).headers.get("ETag", f'"{c4.version}"')
    r_early_signed = await client.post(
        f"/api/v1/contracts/{c4.id}/versions",
        data={"version_status": "DRAFT", "is_signed": "true"},
        files={"file": ("C4_signed.pdf", pdf_bytes, "application/pdf")},
        headers={**meera_hdr, "If-Match": c4_etag},
    )
    assert r_early_signed.status_code == 422
    assert r_early_signed.json()["error"]["code"] == "SIGNED_COPY_REQUIRES_APPROVAL"

    # Sofia completes review on C4 (Meera already DONE) -> C4 moves to APPROVED
    r_sofia_done = await client.post(
        f"/api/v1/contracts/{c4.id}/approvers/decision",
        json={"decision": "DONE", "note": "Budget verified"},
        headers=sofia_hdr,
    )
    assert r_sofia_done.status_code == 200
    c4_after_done = await client.get(f"/api/v1/contracts/{c4.id}", headers=meera_hdr)
    assert c4_after_done.json()["status"] == "APPROVED"

    # Uploading a new non-signed draft resets prior DONE reviews and reverts APPROVED -> IN_REVIEW
    c4_etag = c4_after_done.headers.get("ETag", f'"{c4_after_done.json()["version"]}"')
    r_new_draft = await client.post(
        f"/api/v1/contracts/{c4.id}/versions",
        data={"version_status": "DRAFT", "note": "Updated clause"},
        files={"file": ("C4_v2_draft.pdf", pdf_bytes, "application/pdf")},
        headers={**meera_hdr, "If-Match": c4_etag},
    )
    assert r_new_draft.status_code == 201
    detail_after_draft = (await client.get(f"/api/v1/contracts/{c4.id}", headers=meera_hdr)).json()
    assert detail_after_draft["status"] == "IN_REVIEW"
    assert all(a["status"] == "PENDING" for a in detail_after_draft["approvals"])

    # Daniel was never assigned on C4 -> still 403
    assert (
        (await client.post(
            f"/api/v1/contracts/{c4.id}/approvers/decision",
            json={"decision": "RETURNED"},
            headers=daniel_hdr,
        )).status_code
        == 403
    )


async def test_q61_approvers_put_preserves_decisions_ids_and_audits_full_diff(
    client, db_session, auth_headers
):
    """Q61/D2: PUT /approvers preserves retained IDs/decisions, blocks removing decided approvers, locks post-sign, and audits diff."""
    meera_hdr = auth_headers("meera.iyer@northstar.test")
    lucas_hdr = auth_headers("lucas.klein@northstar.test")

    c4 = await db_session.scalar(select(Contract).where(Contract.contract_ref == "NS-2026-0004"))
    c5 = await db_session.scalar(select(Contract).where(Contract.contract_ref == "NS-2026-0005"))
    c6 = await db_session.scalar(select(Contract).where(Contract.contract_ref == "NS-2026-0006"))
    meera = await db_session.scalar(select(User).where(User.email == "meera.iyer@northstar.test"))
    sofia = await db_session.scalar(select(User).where(User.email == "sofia.marques@northstar.test"))
    daniel = await db_session.scalar(select(User).where(User.email == "daniel.weber@northstar.test"))
    lucas = await db_session.scalar(select(User).where(User.email == "lucas.klein@northstar.test"))
    assert c4 and c5 and c6 and meera and sofia and daniel and lucas

    # Record initial approval row IDs on C4 (Meera DONE, Sofia PENDING)
    before = (await client.get(f"/api/v1/contracts/{c4.id}/approvers", headers=meera_hdr)).json()
    before_by_user = {row["approver_user_id"]: row for row in before}
    meera_approval_id = before_by_user[str(meera.id)]["id"]
    sofia_approval_id = before_by_user[str(sofia.id)]["id"]
    assert before_by_user[str(meera.id)]["status"] == "DONE"
    assert before_by_user[str(sofia.id)]["status"] == "PENDING"

    # Helper: get current ETag for C4
    async def _c4_etag() -> str:
        return (await client.get(f"/api/v1/contracts/{c4.id}", headers=meera_hdr)).headers.get("ETag", f'"{c4.version}"')

    # D2: Removing an approver who has already decided (DONE) is rejected -> 409 DECIDED_APPROVER_LOCKED
    r_remove_done = await client.put(
        f"/api/v1/contracts/{c4.id}/approvers",
        json={
            "approvers": [
                {"approver_user_id": str(sofia.id), "approver_role": "FINANCE", "sequence": 1, "status": "PENDING"}
            ]
        },
        headers={**meera_hdr, "If-Match": await _c4_etag()},
    )
    assert r_remove_done.status_code == 409
    assert r_remove_done.json()["error"]["code"] == "DECIDED_APPROVER_LOCKED"

    # PUT /approvers retains Meera (passing PENDING as required by schema) and replaces undecided Sofia with Lucas
    r_put = await client.put(
        f"/api/v1/contracts/{c4.id}/approvers",
        json={
            "approvers": [
                {"approver_user_id": str(meera.id), "approver_role": "PROCUREMENT", "sequence": 1, "status": "PENDING"},
                {"approver_user_id": str(lucas.id), "approver_role": "SECURITY", "sequence": 2, "status": "IN_REVIEW"},
            ]
        },
        headers={**meera_hdr, "If-Match": await _c4_etag()},
    )
    assert r_put.status_code == 200
    after_by_user = {row["approver_user_id"]: row for row in r_put.json()}
    lucas_approval_id = after_by_user[str(lucas.id)]["id"]

    # Retained approver keeps both their original approval ID and earlier DONE decision
    assert after_by_user[str(meera.id)]["id"] == meera_approval_id
    assert after_by_user[str(meera.id)]["status"] == "DONE"
    assert after_by_user[str(lucas.id)]["status"] == "IN_REVIEW"

    # Audit event stores full diff including removed undecided Sofia
    assign_ev = await db_session.scalar(
        select(AuditEvent)
        .where(
            AuditEvent.contract_id == c4.id,
            AuditEvent.action == AuditAction.APPROVERS_ASSIGNED,
        )
        .order_by(AuditEvent.occurred_at.desc())
    )
    assert assign_ev is not None
    assert assign_ev.details["count"] == 2
    assert len(assign_ev.details["previous"]) == 2
    assert len(assign_ev.details["current"]) == 2
    assert [r["approver_user_id"] for r in assign_ev.details["removed"]] == [str(sofia.id)]
    assert assign_ev.details["removed"][0]["approval_id"] == sofia_approval_id
    assert assign_ev.details["removed"][0]["status"] == "PENDING"
    assert [a["approver_user_id"] for a in assign_ev.details["added"]] == [str(lucas.id)]
    assert assign_ev.details["updated"] == []

    # Lucas submits RETURNED decision; check APPROVAL_DECIDED captures version and previous_status
    r_ret = await client.post(
        f"/api/v1/contracts/{c4.id}/approvers/decision",
        json={"decision": "RETURNED", "note": "Need SLA cap clarification"},
        headers=lucas_hdr,
    )
    assert r_ret.status_code == 200
    dec_ev = await db_session.scalar(
        select(AuditEvent)
        .where(
            AuditEvent.contract_id == c4.id,
            AuditEvent.action == AuditAction.APPROVAL_DECIDED,
            AuditEvent.actor_user_id == lucas.id,
        )
        .order_by(AuditEvent.occurred_at.desc())
    )
    assert dec_ev is not None
    assert dec_ev.details["decision"] == "RETURNED"
    assert dec_ev.details["previous_status"] == "IN_REVIEW"
    assert dec_ev.details["version_no"] == 1
    assert dec_ev.details["note"] == "Need SLA cap clarification"

    # D2: Removing an approver who has decided RETURNED is also rejected -> 409 DECIDED_APPROVER_LOCKED
    r_remove_returned = await client.put(
        f"/api/v1/contracts/{c4.id}/approvers",
        json={
            "approvers": [
                {"approver_user_id": str(meera.id), "approver_role": "PROCUREMENT", "sequence": 1, "status": "PENDING"},
                {"approver_user_id": str(sofia.id), "approver_role": "FINANCE", "sequence": 2, "status": "PENDING"},
            ]
        },
        headers={**meera_hdr, "If-Match": await _c4_etag()},
    )
    assert r_remove_returned.status_code == 409
    assert r_remove_returned.json()["error"]["code"] == "DECIDED_APPROVER_LOCKED"
    current_approvals = (await client.get(f"/api/v1/contracts/{c4.id}/approvers", headers=meera_hdr)).json()
    assert {a["approver_user_id"]: a["status"] for a in current_approvals} == {
        str(meera.id): "DONE",
        str(lucas.id): "RETURNED",
    }

    # Uploading a new draft resets Meera's DONE and Lucas's RETURNED decisions and records reset_approvals in VERSION_UPLOADED
    pdf_bytes = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"
    r_draft = await client.post(
        f"/api/v1/contracts/{c4.id}/versions",
        data={"version_status": "DRAFT", "note": "Clarified SLA cap"},
        files={"file": ("C4_v2.pdf", pdf_bytes, "application/pdf")},
        headers={**meera_hdr, "If-Match": await _c4_etag()},
    )
    assert r_draft.status_code == 201
    ver_ev = await db_session.scalar(
        select(AuditEvent)
        .where(
            AuditEvent.contract_id == c4.id,
            AuditEvent.action == AuditAction.VERSION_UPLOADED,
        )
        .order_by(AuditEvent.occurred_at.desc())
    )
    assert ver_ev is not None
    assert ver_ev.details["reset_approvals"] == [
        {
            "approval_id": meera_approval_id,
            "approver_user_id": str(meera.id),
            "approver_role": "PROCUREMENT",
            "previous_status": "DONE",
        },
        {
            "approval_id": lucas_approval_id,
            "approver_user_id": str(lucas.id),
            "approver_role": "SECURITY",
            "previous_status": "RETURNED",
        },
    ]

    # Once the new draft resets approvals to PENDING, removing Lucas succeeds
    r_put_after_reset = await client.put(
        f"/api/v1/contracts/{c4.id}/approvers",
        json={
            "approvers": [
                {"approver_user_id": str(meera.id), "approver_role": "PROCUREMENT", "sequence": 1, "status": "PENDING"},
                {"approver_user_id": str(sofia.id), "approver_role": "FINANCE", "sequence": 2, "status": "PENDING"},
            ]
        },
        headers={**meera_hdr, "If-Match": r_draft.headers.get("ETag", await _c4_etag())},
    )
    assert r_put_after_reset.status_code == 200

    # Post-signature/active/terminated contracts lock approver edits (422 APPROVALS_LOCKED)
    for locked_contract in (c5, c6):
        locked_etag = (await client.get(f"/api/v1/contracts/{locked_contract.id}", headers=meera_hdr)).headers.get("ETag", f'"{locked_contract.version}"')
        r_locked = await client.put(
            f"/api/v1/contracts/{locked_contract.id}/approvers",
            json={
                "approvers": [
                    {"approver_user_id": str(daniel.id), "approver_role": "LEGAL", "sequence": 1, "status": "PENDING"}
                ]
            },
            headers={**meera_hdr, "If-Match": locked_etag},
        )
        assert r_locked.status_code == 422
        assert r_locked.json()["error"]["code"] == "APPROVALS_LOCKED"


async def test_phase1_approver_role_due_date_and_currency_controls(client, db_session, auth_headers):
    """Phase 1 audit controls: role matching, no ADMIN/BUSINESS_OWNER approvers, no past due_date, ISO 4217 currency."""
    meera_hdr = auth_headers("meera.iyer@northstar.test")
    c4 = await db_session.scalar(select(Contract).where(Contract.contract_ref == "NS-2026-0004"))
    sofia = await db_session.scalar(select(User).where(User.email == "sofia.marques@northstar.test"))
    admin = await db_session.scalar(select(User).where(User.email == "admin@northstar.test"))
    daniel = await db_session.scalar(select(User).where(User.email == "daniel.weber@northstar.test"))
    assert c4 and sofia and admin and daniel

    etag = (await client.get(f"/api/v1/contracts/{c4.id}", headers=meera_hdr)).headers["ETag"]

    # Sofia (FINANCE) cannot be saved in the LEGAL slot
    r_mismatch = await client.put(
        f"/api/v1/contracts/{c4.id}/approvers",
        json={
            "approvers": [
                {"approver_user_id": str(sofia.id), "approver_role": "LEGAL", "sequence": 1, "status": "PENDING"}
            ]
        },
        headers={**meera_hdr, "If-Match": etag},
    )
    assert r_mismatch.status_code == 422
    assert r_mismatch.json()["error"]["code"] == "APPROVER_ROLE_MISMATCH"

    # Admin cannot be picked as an approver
    r_admin = await client.put(
        f"/api/v1/contracts/{c4.id}/approvers",
        json={
            "approvers": [
                {"approver_user_id": str(admin.id), "approver_role": "LEGAL", "sequence": 1, "status": "PENDING"}
            ]
        },
        headers={**meera_hdr, "If-Match": etag},
    )
    assert r_admin.status_code == 422
    assert r_admin.json()["error"]["code"] == "INVALID_APPROVER_ROLE"

    # Past due_date (2025-01-01) is rejected
    r_past = await client.put(
        f"/api/v1/contracts/{c4.id}/approvers",
        json={
            "approvers": [
                {
                    "approver_user_id": str(daniel.id),
                    "approver_role": "LEGAL",
                    "sequence": 1,
                    "status": "PENDING",
                    "due_date": "2025-01-01",
                }
            ]
        },
        headers={**meera_hdr, "If-Match": etag},
    )
    assert r_past.status_code == 422
    assert r_past.json()["error"]["code"] == "INVALID_DUE_DATE"

    # Non-ISO 4217 currency "XYZ" is rejected on PATCH
    r_bad_curr = await client.patch(
        f"/api/v1/contracts/{c4.id}",
        json={"currency": "XYZ"},
        headers={**meera_hdr, "If-Match": etag},
    )
    assert r_bad_curr.status_code == 422
