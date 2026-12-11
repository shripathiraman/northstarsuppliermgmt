"""Tests for CC-07 T4: Contract list filters, sort, supplier/ERP search, and CSV export (AC-17.x)."""

import csv
import io

from sqlalchemy import select

from app.core.audit import AuditEvent
from app.core.enums import AuditAction
from app.suppliers.models import Supplier
from app.users.models import User


async def test_ac_17_6_contract_list_filters_mine_and_sorting(
    client, auth_headers, db_session
):
    """AC-17.6: Filters combine with AND; Owned by me works; sort asc/desc works; unknown sort -> 422."""
    kavya_hdr = auth_headers("kavya.rao@northstar.test")
    meera_hdr = auth_headers("meera.iyer@northstar.test")
    kavya = await db_session.scalar(select(User).where(User.email == "kavya.rao@northstar.test"))
    s1 = await db_session.scalar(select(Supplier).where(Supplier.supplier_code == "SUP-0001"))
    assert kavya is not None and s1 is not None

    # Owned by me (Kavya)
    r_mine = await client.get("/api/v1/contracts?mine=true", headers=kavya_hdr)
    assert r_mine.status_code == 200
    mine_refs = {i["contract_ref"] for i in r_mine.json()["items"]}
    assert "NS-2026-0001" in mine_refs
    assert "NS-2026-0002" not in mine_refs  # owned by Tom Becker

    # Combined filters: status + category + supplier_id + value_min/max
    r_combo = await client.get(
        f"/api/v1/contracts?status=IN_REVIEW&category=IT_SERVICES&supplier_id={s1.id}&value_min=100000&value_max=200000",
        headers=meera_hdr,
    )
    assert r_combo.status_code == 200
    assert [i["contract_ref"] for i in r_combo.json()["items"]] == ["NS-2026-0001"]

    # Sort by title desc and value asc
    r_title_desc = await client.get("/api/v1/contracts?sort=title&order=desc", headers=meera_hdr)
    assert r_title_desc.status_code == 200
    titles = [i["title"] for i in r_title_desc.json()["items"]]
    assert titles == sorted(titles, reverse=True)

    for allowed in ("notice_deadline", "expiry_date", "value", "title", "updated_at"):
        r_ok = await client.get(f"/api/v1/contracts?sort={allowed}&order=asc", headers=meera_hdr)
        assert r_ok.status_code == 200

    # Unknown sort -> 422
    r_bad_sort = await client.get("/api/v1/contracts?sort=unknown_col", headers=meera_hdr)
    assert r_bad_sort.status_code == 422
    assert r_bad_sort.json()["error"]["code"] == "INVALID_SORT_FIELD"


async def test_ac_17_7_search_by_supplier_code_and_erp_ref_and_ac_4_9(
    client, auth_headers
):
    """AC-17.7 / AC-4.9: Search matches supplier_code and erp_reference; out-of-scope fields do not."""
    meera_hdr = auth_headers("meera.iyer@northstar.test")

    r_code = await client.get("/api/v1/contracts?q=SUP-0003", headers=meera_hdr)
    assert r_code.status_code == 200
    assert [i["contract_ref"] for i in r_code.json()["items"]] == ["NS-2026-0003"]

    r_erp = await client.get("/api/v1/contracts?q=ERP-VEND-10424", headers=meera_hdr)
    assert r_erp.status_code == 200
    assert [i["contract_ref"] for i in r_erp.json()["items"]] == ["NS-2026-0004"]

    # AC-4.9 rewritten: fields outside search scope (e.g. owner email) do not match
    r_out = await client.get("/api/v1/contracts?q=kavya.rao@northstar.test", headers=meera_hdr)
    assert r_out.status_code == 200
    assert r_out.json()["total"] == 0


async def test_ac_17_8_csv_export_visibility_safe_and_audited(
    client, auth_headers, db_session
):
    """AC-17.8: CSV export matches filtered visible rows, excludes confidential C7, and is audited."""
    daniel_hdr = auth_headers("daniel.weber@northstar.test")
    admin_hdr = auth_headers("admin@northstar.test")

    r_csv = await client.get("/api/v1/contracts/export.csv", headers=daniel_hdr)
    assert r_csv.status_code == 200
    assert r_csv.headers["content-type"].startswith("text/csv")
    assert r_csv.content.startswith(b"\xef\xbb\xbf")  # UTF-8 BOM

    text = r_csv.content.decode("utf-8-sig")
    rows = list(csv.reader(io.StringIO(text)))
    assert rows[0][0] == "Ref"
    exported_refs = [r[0] for r in rows[1:]]
    assert "NS-2026-0007" not in exported_refs  # confidential C7 invisible to Daniel

    # Admin sees C7 in export
    r_admin_csv = await client.get("/api/v1/contracts/export.csv", headers=admin_hdr)
    assert r_admin_csv.status_code == 200
    admin_rows = list(csv.reader(io.StringIO(r_admin_csv.content.decode("utf-8-sig"))))
    assert "NS-2026-0007" in [r[0] for r in admin_rows[1:]]

    # Audit event recorded with row_count
    audit = await db_session.scalar(
        select(AuditEvent)
        .where(AuditEvent.action == AuditAction.CONTRACTS_EXPORTED)
        .order_by(AuditEvent.occurred_at.desc())
    )
    assert audit is not None
    assert audit.details["row_count"] == len(admin_rows) - 1
