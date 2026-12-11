"""Visibility and non-leakage tests for CC-08 T2 managed documents (M3, M8)."""

import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.contracts.models import Contract
from app.documents.extraction import PDF_MIME
from app.suppliers.models import Supplier
from seed import build_synthetic_pdf


@pytest.mark.asyncio
async def test_ac_19_5_financial_statement_restricted_to_procurement_finance_admin(
    client: AsyncClient,
    db_session: AsyncSession,
    auth_headers,
):
    supplier = await db_session.scalar(select(Supplier).limit(1))
    assert supplier is not None

    pdf = build_synthetic_pdf("Vertex Financials", "FY25", ["Revenue EUR 12M"])
    create_resp = await client.post(
        "/api/v1/documents",
        headers=auth_headers("meera.iyer@northstar.test"),
        files={"file": ("vertex_fy25_secret.pdf", pdf, PDF_MIME)},
        data={
            "owner_type": "SUPPLIER",
            "supplier_id": str(supplier.id),
            "doc_type": "FINANCIAL_STATEMENT",
            "title": "Vertex FY25 Audited Financials",
        },
    )
    assert create_resp.status_code == 201
    doc_id = create_resp.json()["id"]
    ver_id = create_resp.json()["current_version"]["id"]

    # Legal cannot see in list
    legal_list = await client.get(
        "/api/v1/documents",
        headers=auth_headers("daniel.weber@northstar.test"),
    )
    assert legal_list.status_code == 200
    assert all(item["id"] != doc_id for item in legal_list.json()["items"])

    # Legal gets exact same 404 body as unknown ID
    legal_get = await client.get(
        f"/api/v1/documents/{doc_id}",
        headers=auth_headers("daniel.weber@northstar.test"),
    )
    unknown_get = await client.get(
        f"/api/v1/documents/{uuid.uuid4()}",
        headers=auth_headers("daniel.weber@northstar.test"),
    )
    assert legal_get.status_code == 404
    assert unknown_get.status_code == 404
    assert legal_get.json() == unknown_get.json()

    # Legal cannot download file
    legal_file = await client.get(
        f"/api/v1/documents/{doc_id}/versions/{ver_id}/file",
        headers=auth_headers("daniel.weber@northstar.test"),
    )
    assert legal_file.status_code == 404

    # Finance CAN see and open it
    fin_list = await client.get(
        "/api/v1/documents",
        headers=auth_headers("sofia.marques@northstar.test"),
    )
    assert any(item["id"] == doc_id for item in fin_list.json()["items"])

    fin_get = await client.get(
        f"/api/v1/documents/{doc_id}",
        headers=auth_headers("sofia.marques@northstar.test"),
    )
    assert fin_get.status_code == 200
    assert fin_get.json()["title"] == "Vertex FY25 Audited Financials"


@pytest.mark.asyncio
async def test_ac_19_6_confidential_contract_attachment_hidden_from_unassigned_user(
    client: AsyncClient,
    db_session: AsyncSession,
    auth_headers,
):
    c7 = await db_session.scalar(select(Contract).where(Contract.contract_ref == "NS-2026-0007"))
    assert c7 is not None
    assert c7.confidential is True

    pdf = build_synthetic_pdf("Confidential C7", "Memo", ["Project Falcon secret terms"])
    create_resp = await client.post(
        "/api/v1/documents",
        headers=auth_headers("admin@northstar.test"),
        files={"file": ("project_falcon_secret.pdf", pdf, PDF_MIME)},
        data={
            "owner_type": "CONTRACT",
            "contract_id": str(c7.id),
            "doc_type": "CORRESPONDENCE",
            "title": "Project Falcon Confidential Correspondence",
        },
    )
    assert create_resp.status_code == 201
    doc_id = create_resp.json()["id"]

    # Unassigned user (tom.becker, BUSINESS_OWNER not on C7) cannot see it anywhere
    unassigned_list = await client.get(
        "/api/v1/documents",
        headers=auth_headers("tom.becker@northstar.test"),
    )
    assert unassigned_list.status_code == 200
    assert all(item["id"] != doc_id for item in unassigned_list.json()["items"])

    unassigned_get = await client.get(
        f"/api/v1/documents/{doc_id}",
        headers=auth_headers("tom.becker@northstar.test"),
    )
    unknown_get = await client.get(
        f"/api/v1/documents/{uuid.uuid4()}",
        headers=auth_headers("tom.becker@northstar.test"),
    )
    assert unassigned_get.status_code == 404
    assert unassigned_get.json() == unknown_get.json()
    assert "Falcon" not in unassigned_get.text
    assert "project_falcon_secret" not in unassigned_get.text

    # Admin CAN see it
    admin_get = await client.get(
        f"/api/v1/documents/{doc_id}",
        headers=auth_headers("admin@northstar.test"),
    )
    assert admin_get.status_code == 200
