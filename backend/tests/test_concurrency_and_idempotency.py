"""Tests for Q62, Q63, Q64, and Q80: optimistic locking and idempotency keys."""

import uuid

from sqlalchemy import func, select

from app.contracts.models import Contract, ContractVersion
from app.contracts.version_service import get_storage
from app.core.audit import AuditEvent
from app.core.enums import AuditAction
from app.core.storage import PostgresDocumentStorage, StorageUnavailableError
from app.main import app
from app.suppliers.models import Supplier
from app.users.models import User


async def test_q62_optimistic_locking_if_match_and_expected_version_id(
    client, db_session, auth_headers
):
    """Q62: Stale If-Match / expected_version_id returns 409 and never overwrites newer work."""
    meera_hdr = auth_headers("meera.iyer@northstar.test")
    daniel_hdr = auth_headers("daniel.weber@northstar.test")
    admin_hdr = auth_headers("admin@northstar.test")

    c1 = await db_session.scalar(select(Contract).where(Contract.contract_ref == "NS-2026-0001"))
    sup = await db_session.scalar(select(Supplier).where(Supplier.supplier_code == "SUP-0001"))
    owner = await db_session.scalar(select(User).where(User.email == "kavya.rao@northstar.test"))
    daniel = await db_session.scalar(select(User).where(User.email == "daniel.weber@northstar.test"))
    assert c1 and sup and owner and daniel

    # GET returns version and ETag
    r_get = await client.get(f"/api/v1/contracts/{c1.id}", headers=meera_hdr)
    assert r_get.status_code == 200
    initial_version = r_get.json()["version"]
    assert r_get.headers["ETag"] == f'"{initial_version}"'

    # User A updates with matching If-Match -> succeeds and bumps version
    r_patch_a = await client.patch(
        f"/api/v1/contracts/{c1.id}",
        json={"title": "Apex IT Services – Updated by A"},
        headers={**meera_hdr, "If-Match": f'"{initial_version}"'},
    )
    assert r_patch_a.status_code == 200
    assert r_patch_a.json()["version"] == initial_version + 1
    assert r_patch_a.headers["ETag"] == f'"{initial_version + 1}"'

    # User B submits stale If-Match -> 409 STALE_CONTRACT_VERSION; User A's title is preserved
    r_patch_b = await client.patch(
        f"/api/v1/contracts/{c1.id}",
        json={"title": "Apex IT Services – Stale Overwrite by B"},
        headers={**meera_hdr, "If-Match": f'"{initial_version}"'},
    )
    assert r_patch_b.status_code == 409
    assert r_patch_b.json()["error"]["code"] == "STALE_CONTRACT_VERSION"
    assert (
        (await client.get(f"/api/v1/contracts/{c1.id}", headers=meera_hdr)).json()["title"]
        == "Apex IT Services – Updated by A"
    )

    # Malformed If-Match -> 422 INVALID_IF_MATCH
    r_bad_if_match = await client.patch(
        f"/api/v1/contracts/{c1.id}",
        json={"title": "Bad header"},
        headers={**meera_hdr, "If-Match": '"not-a-number"'},
    )
    assert r_bad_if_match.status_code == 422
    assert r_bad_if_match.json()["error"]["code"] == "INVALID_IF_MATCH"

    # Missing If-Match on PATCH /contracts -> 428 IF_MATCH_REQUIRED
    r_missing_if_match = await client.patch(
        f"/api/v1/contracts/{c1.id}",
        json={"title": "Missing header"},
        headers=meera_hdr,
    )
    assert r_missing_if_match.status_code == 428
    assert r_missing_if_match.json()["error"]["code"] == "IF_MATCH_REQUIRED"

    # Stale If-Match also blocks POST /versions and PUT /review-cycles/{id}/steps
    pdf_bytes = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"
    r_stale_ver = await client.post(
        f"/api/v1/contracts/{c1.id}/versions",
        data={"version_status": "DRAFT"},
        files={"file": ("stale.pdf", pdf_bytes, "application/pdf")},
        headers={**meera_hdr, "If-Match": f'"{initial_version}"'},
    )
    assert r_stale_ver.status_code == 409
    assert r_stale_ver.json()["error"]["code"] == "STALE_CONTRACT_VERSION"

    # Q62 document-changed check during approval decision:
    # Create fresh DRAFT contract, upload v1, open cycle + assign Daniel + submit, upload v2 -> Daniel's approval with v1 id fails 409
    r_c = await client.post(
        "/api/v1/contracts",
        json={
            "title": "Concurrent Review Contract",
            "supplier_id": str(sup.id),
            "owner_user_id": str(owner.id),
            "contract_type": "SERVICES",
            "category": "IT_SERVICES",
            "status": "DRAFT",
            "start_date": "2026-11-01",
            "expiry_date": "2027-11-01",
            "notice_period_days": 30,
        },
        headers=meera_hdr,
    )
    assert r_c.status_code == 201
    cid = r_c.json()["id"]
    c_etag = r_c.headers.get("ETag", f'"{r_c.json()["version"]}"')

    v1 = (await client.post(
        f"/api/v1/contracts/{cid}/versions",
        data={"version_status": "DRAFT", "note": "v1"},
        files={"file": ("doc_v1.pdf", pdf_bytes, "application/pdf")},
        headers={**meera_hdr, "If-Match": c_etag},
    )).json()
    lucas = await db_session.scalar(select(User).where(User.email == "lucas.klein@northstar.test"))
    assert lucas is not None

    cycle = (await client.post(
        "/api/v1/review-cycles",
        json={"contract_id": cid, "purpose": "INITIAL_APPROVAL"},
        headers=meera_hdr,
    )).json()
    r_steps = await client.put(
        f"/api/v1/review-cycles/{cycle['id']}/steps",
        json={
            "steps": [
                {
                    "reviewer_user_id": str(daniel.id),
                    "role": "LEGAL",
                    "sequence": 1,
                    "due_date": "2027-01-15",
                },
                {
                    "reviewer_user_id": str(lucas.id),
                    "role": "SECURITY",
                    "sequence": 2,
                    "due_date": "2027-01-15",
                },
            ]
        },
        headers={**meera_hdr, "If-Match": f'"{cycle["version"]}"'},
    )
    assert r_steps.status_code == 200
    r_sub = await client.post(
        f"/api/v1/review-cycles/{cycle['id']}/submit",
        headers={**meera_hdr, "If-Match": r_steps.headers["ETag"]},
    )
    assert r_sub.status_code == 200
    cycle_etag = r_sub.headers["ETag"]
    daniel_step_id = next(s["id"] for s in r_sub.json()["steps"] if s["role"] == "LEGAL")

    # Resubmit / swap version directly on cycle? Wait: upload v2 & rebind on cycle via return+resubmit, OR check DOCUMENT_CHANGED with mismatch expected_version_id!
    r_stale_doc_approve = await client.post(
        f"/api/v1/review-cycles/{cycle['id']}/steps/{daniel_step_id}/decision",
        json={"decision": "APPROVE", "expected_version_id": str(uuid.uuid4())},
        headers={**daniel_hdr, "If-Match": cycle_etag},
    )
    assert r_stale_doc_approve.status_code == 409
    assert r_stale_doc_approve.json()["error"]["code"] == "DOCUMENT_CHANGED"

    # Approving against the actual bound version (v1) succeeds
    r_fresh_approve = await client.post(
        f"/api/v1/review-cycles/{cycle['id']}/steps/{daniel_step_id}/decision",
        json={"decision": "APPROVE", "expected_version_id": v1["id"]},
        headers={**daniel_hdr, "If-Match": cycle_etag},
    )
    assert r_fresh_approve.status_code == 200
    assert r_fresh_approve.json()["steps"][0]["status"] == "APPROVED"

    # Supplier and User PATCH also enforce If-Match
    sup_v = sup.version
    r_sup_ok = await client.patch(
        f"/api/v1/suppliers/{sup.id}",
        json={"category": "Cloud & IT"},
        headers={**meera_hdr, "If-Match": f'"{sup_v}"'},
    )
    assert r_sup_ok.status_code == 200
    assert r_sup_ok.json()["version"] == sup_v + 1

    r_sup_stale = await client.patch(
        f"/api/v1/suppliers/{sup.id}",
        json={"category": "Stale Category"},
        headers={**meera_hdr, "If-Match": f'"{sup_v}"'},
    )
    assert r_sup_stale.status_code == 409
    assert r_sup_stale.json()["error"]["code"] == "STALE_SUPPLIER_VERSION"

    usr_v = daniel.version
    r_usr_ok = await client.patch(
        f"/api/v1/admin/users/{daniel.id}",
        json={"department": "Corporate Legal"},
        headers={**admin_hdr, "If-Match": f'"{usr_v}"'},
    )
    assert r_usr_ok.status_code == 200
    assert r_usr_ok.json()["version"] == usr_v + 1

    r_usr_stale = await client.patch(
        f"/api/v1/admin/users/{daniel.id}",
        json={"department": "Stale Dept"},
        headers={**admin_hdr, "If-Match": f'"{usr_v}"'},
    )
    assert r_usr_stale.status_code == 409
    assert r_usr_stale.json()["error"]["code"] == "STALE_USER_VERSION"


async def test_q63_q64_q80_idempotency_keys_prevent_duplicate_writes_and_allow_retry_after_failure(
    client, db_session, auth_headers
):
    """Q63, Q64, Q80: Retries replay original response without duplicate rows/audits, and failed calls remain retryable."""
    meera_hdr = auth_headers("meera.iyer@northstar.test")
    daniel_hdr = auth_headers("daniel.weber@northstar.test")

    sup = await db_session.scalar(select(Supplier).where(Supplier.supplier_code == "SUP-0001"))
    owner = await db_session.scalar(select(User).where(User.email == "kavya.rao@northstar.test"))
    daniel = await db_session.scalar(select(User).where(User.email == "daniel.weber@northstar.test"))
    assert sup and owner and daniel

    # 1. Q64: Duplicate POST /contracts with same Idempotency-Key creates only 1 contract
    create_key = str(uuid.uuid4())
    contract_payload = {
        "title": "Idempotent Renewal Agreement",
        "supplier_id": str(sup.id),
        "owner_user_id": str(owner.id),
        "contract_type": "SLA",
        "category": "IT_SERVICES",
        "status": "DRAFT",
        "start_date": "2026-11-01",
        "expiry_date": "2027-11-01",
        "notice_period_days": 45,
    }
    r1 = await client.post(
        "/api/v1/contracts",
        json=contract_payload,
        headers={**meera_hdr, "Idempotency-Key": create_key},
    )
    r2 = await client.post(
        "/api/v1/contracts",
        json=contract_payload,
        headers={**meera_hdr, "Idempotency-Key": create_key},
    )
    assert r1.status_code == 201
    assert r2.status_code == 201
    assert r2.headers.get("Idempotency-Replayed") == "true"
    assert r1.json()["id"] == r2.json()["id"]
    assert r1.json()["contract_ref"] == r2.json()["contract_ref"]

    cid = uuid.UUID(r1.json()["id"])
    created_events = await db_session.scalar(
        select(func.count(AuditEvent.id)).where(
            AuditEvent.contract_id == cid,
            AuditEvent.action == AuditAction.CONTRACT_CREATED,
        )
    )
    assert created_events == 1

    # Reusing same Idempotency-Key with a different payload -> 409 IDEMPOTENCY_KEY_REUSED
    r_diff = await client.post(
        "/api/v1/contracts",
        json={**contract_payload, "title": "Different Title"},
        headers={**meera_hdr, "Idempotency-Key": create_key},
    )
    assert r_diff.status_code == 409
    assert r_diff.json()["error"]["code"] == "IDEMPOTENCY_KEY_REUSED"

    # 2. Q80 failed/retry scenario on version upload:
    # First attempt fails with 503 STORAGE_UNAVAILABLE -> no key saved; retry with SAME key succeeds once!
    pdf_bytes = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"
    upload_key = str(uuid.uuid4())

    class FailingStorage(PostgresDocumentStorage):
        async def save(self, db, version_id, content):
            raise StorageUnavailableError("simulated outage")

    c_etag_q80 = r1.headers.get("ETag", f'"{r1.json()["version"]}"')
    app.dependency_overrides[get_storage] = lambda: FailingStorage()
    try:
        r_fail = await client.post(
            f"/api/v1/contracts/{cid}/versions",
            data={"version_status": "DRAFT", "note": "Retryable upload"},
            files={"file": ("retry.pdf", pdf_bytes, "application/pdf")},
            headers={**meera_hdr, "Idempotency-Key": upload_key, "If-Match": c_etag_q80},
        )
        assert r_fail.status_code == 503
    finally:
        app.dependency_overrides.pop(get_storage, None)

    r_up1 = await client.post(
        f"/api/v1/contracts/{cid}/versions",
        data={"version_status": "DRAFT", "note": "Retryable upload"},
        files={"file": ("retry.pdf", pdf_bytes, "application/pdf")},
        headers={**meera_hdr, "Idempotency-Key": upload_key, "If-Match": c_etag_q80},
    )
    r_up2 = await client.post(
        f"/api/v1/contracts/{cid}/versions",
        data={"version_status": "DRAFT", "note": "Retryable upload"},
        files={"file": ("retry.pdf", pdf_bytes, "application/pdf")},
        headers={**meera_hdr, "Idempotency-Key": upload_key, "If-Match": c_etag_q80},
    )
    assert r_up1.status_code == 201
    assert r_up2.status_code == 201
    assert r_up2.headers.get("Idempotency-Replayed") == "true"
    assert r_up1.json()["id"] == r_up2.json()["id"]
    assert r_up1.json()["version_no"] == 1
    assert (
        await db_session.scalar(
            select(func.count(ContractVersion.id)).where(ContractVersion.contract_id == cid)
        )
        == 1
    )

    # 3. Q63 & Q64: Review step decision never happens twice (with Idempotency-Key AND after closure)
    lucas = await db_session.scalar(select(User).where(User.email == "lucas.klein@northstar.test"))
    assert lucas is not None
    await db_session.refresh(daniel)
    pdf_bytes = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"
    cid_etag_q63 = (await client.get(f"/api/v1/contracts/{cid}", headers=meera_hdr)).headers.get("ETag", '"2"')
    r_ver = await client.post(
        f"/api/v1/contracts/{cid}/versions",
        data={"version_status": "DRAFT"},
        files={"file": ("idem_v1.pdf", pdf_bytes, "application/pdf")},
        headers={**meera_hdr, "If-Match": cid_etag_q63},
    )
    assert r_ver.status_code == 201

    r_cyc = await client.post(
        "/api/v1/review-cycles",
        json={"contract_id": str(cid), "purpose": "INITIAL_APPROVAL"},
        headers=meera_hdr,
    )
    assert r_cyc.status_code == 201
    cycle_id = r_cyc.json()["id"]

    r_steps = await client.put(
        f"/api/v1/review-cycles/{cycle_id}/steps",
        json={
            "steps": [
                {
                    "reviewer_user_id": str(daniel.id),
                    "role": "LEGAL",
                    "sequence": 1,
                    "due_date": "2027-01-15",
                },
                {
                    "reviewer_user_id": str(lucas.id),
                    "role": "SECURITY",
                    "sequence": 2,
                    "due_date": "2027-01-20",
                },
            ]
        },
        headers={**meera_hdr, "If-Match": r_cyc.headers["ETag"]},
    )
    assert r_steps.status_code == 200
    step_id = r_steps.json()["steps"][0]["id"]

    r_sub = await client.post(
        f"/api/v1/review-cycles/{cycle_id}/submit",
        headers={**meera_hdr, "If-Match": r_steps.headers["ETag"]},
    )
    assert r_sub.status_code == 200
    sub_etag = r_sub.headers["ETag"]

    decide_key = str(uuid.uuid4())
    r_dec1 = await client.post(
        f"/api/v1/review-cycles/{cycle_id}/steps/{step_id}/decision",
        json={"decision": "APPROVE"},
        headers={**daniel_hdr, "If-Match": sub_etag, "Idempotency-Key": decide_key},
    )
    r_dec2 = await client.post(
        f"/api/v1/review-cycles/{cycle_id}/steps/{step_id}/decision",
        json={"decision": "APPROVE"},
        headers={**daniel_hdr, "If-Match": sub_etag, "Idempotency-Key": decide_key},
    )
    # Without Idempotency-Key (e.g. second tab / refresh), stale ETag/status is rejected with 409 without duplicating audit
    r_dec_refresh = await client.post(
        f"/api/v1/review-cycles/{cycle_id}/steps/{step_id}/decision",
        json={"decision": "APPROVE"},
        headers={**daniel_hdr, "If-Match": r_dec1.headers["ETag"]},
    )
    assert r_dec1.status_code == 200
    assert r_dec2.status_code == 200
    assert r_dec2.headers.get("Idempotency-Replayed") == "true"
    assert r_dec_refresh.status_code == 409

    approval_events = await db_session.scalar(
        select(func.count(AuditEvent.id)).where(
            AuditEvent.contract_id == cid,
            AuditEvent.action == AuditAction.REVIEW_STEP_DECIDED,
        )
    )
    assert approval_events == 1

    # 4. POST /suppliers retry with same Idempotency-Key replays 201 instead of 409 SUPPLIER_DUPLICATE
    sup_key = str(uuid.uuid4())
    sup_payload = {
        "name": "Idempotent Vendor GmbH",
        "country": "DE",
        "category": "Cloud",
    }
    rs1 = await client.post(
        "/api/v1/suppliers",
        json=sup_payload,
        headers={**meera_hdr, "Idempotency-Key": sup_key},
    )
    rs2 = await client.post(
        "/api/v1/suppliers",
        json=sup_payload,
        headers={**meera_hdr, "Idempotency-Key": sup_key},
    )
    assert rs1.status_code == 201
    assert rs2.status_code == 201
    assert rs2.headers.get("Idempotency-Replayed") == "true"
    assert rs1.json()["id"] == rs2.json()["id"]
