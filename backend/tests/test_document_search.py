"""Tests for CC-08 T3 keyword search over extracted document texts."""

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.contracts.models import Contract
from app.core.audit import AuditEvent
from app.core.enums import AuditAction
from app.documents.extraction import PDF_MIME
from app.suppliers.models import Supplier
from seed import build_synthetic_pdf


@pytest.mark.asyncio
async def test_ac_19_10_keyword_search_returns_snippet_and_audits_without_query_text(
    client: AsyncClient,
    db_session: AsyncSession,
    auth_headers,
):
    pdf = build_synthetic_pdf(
        "Standard Notice Clauses",
        "Library",
        [
            "This clause governs termination and renewal notice timelines across all master "
            "agreements. UniqueKeywordZebra must be delivered in writing sixty days prior."
        ],
    )
    create_resp = await client.post(
        "/api/v1/documents",
        headers=auth_headers("meera.iyer@northstar.test"),
        files={"file": ("clauses.pdf", pdf, PDF_MIME)},
        data={
            "owner_type": "LIBRARY",
            "doc_type": "CLAUSE_TEMPLATE",
            "title": "Standard Notice Clauses",
        },
    )
    assert create_resp.status_code == 201

    resp = await client.get(
        "/api/v1/documents/search?q=UniqueKeywordZebra",
        headers=auth_headers("daniel.weber@northstar.test"),
    )
    assert resp.status_code == 200, resp.text
    hits = resp.json()
    assert len(hits) >= 1
    hit = hits[0]
    assert hit["source_kind"] == "DOCUMENT_VERSION"
    assert hit["document_id"] == create_resp.json()["id"]
    assert hit["version_no"] == 1
    assert hit["page_no"] == 1
    assert len(hit["snippet"]) <= 240
    assert "UniqueKeywordZebra" in hit["snippet"]

    audit = await db_session.scalar(
        select(AuditEvent)
        .where(AuditEvent.action == AuditAction.DOCUMENT_SEARCHED)
        .order_by(AuditEvent.occurred_at.desc())
    )
    assert audit is not None
    assert audit.details["query_length"] == len("UniqueKeywordZebra")
    assert audit.details["result_count"] >= 1
    assert "UniqueKeywordZebra" not in str(audit.details)


@pytest.mark.asyncio
async def test_ac_19_10_search_excludes_superseded_archived_and_invisible(
    client: AsyncClient,
    db_session: AsyncSession,
    auth_headers,
):
    # 1. Superseded version excluded
    pdf_v1 = build_synthetic_pdf("Policy", "v1", ["OldVersionTokenAlpha"])
    r1 = await client.post(
        "/api/v1/documents",
        headers=auth_headers("meera.iyer@northstar.test"),
        files={"file": ("p_v1.pdf", pdf_v1, PDF_MIME)},
        data={"owner_type": "LIBRARY", "doc_type": "POLICY", "title": "Search Policy"},
    )
    assert r1.status_code == 201
    doc_id = r1.json()["id"]
    etag = r1.headers["ETag"]

    pdf_v2 = build_synthetic_pdf("Policy", "v2", ["NewVersionTokenBeta"])
    r2 = await client.post(
        f"/api/v1/documents/{doc_id}/versions",
        headers={**auth_headers("meera.iyer@northstar.test"), "If-Match": etag},
        files={"file": ("p_v2.pdf", pdf_v2, PDF_MIME)},
    )
    assert r2.status_code == 201
    new_etag = r2.headers["ETag"]

    old_hits = (
        await client.get(
            "/api/v1/documents/search?q=OldVersionTokenAlpha",
            headers=auth_headers("meera.iyer@northstar.test"),
        )
    ).json()
    assert old_hits == []

    new_hits = (
        await client.get(
            "/api/v1/documents/search?q=NewVersionTokenBeta",
            headers=auth_headers("meera.iyer@northstar.test"),
        )
    ).json()
    assert len(new_hits) == 1

    # 2. Archived document excluded
    arch = await client.post(
        f"/api/v1/documents/{doc_id}/archive",
        headers={**auth_headers("meera.iyer@northstar.test"), "If-Match": new_etag},
        json={"reason": "No longer active"},
    )
    assert arch.status_code == 200
    arch_hits = (
        await client.get(
            "/api/v1/documents/search?q=NewVersionTokenBeta",
            headers=auth_headers("meera.iyer@northstar.test"),
        )
    ).json()
    assert arch_hits == []

    # 3. Confidential C7 attachment excluded for unassigned user
    c7 = await db_session.scalar(select(Contract).where(Contract.contract_ref == "NS-2026-0007"))
    assert c7 is not None
    c7_pdf = build_synthetic_pdf("C7", "Conf", ["SecretC7TokenGamma"])
    c7_resp = await client.post(
        "/api/v1/documents",
        headers=auth_headers("admin@northstar.test"),
        files={"file": ("c7_secret.pdf", c7_pdf, PDF_MIME)},
        data={
            "owner_type": "CONTRACT",
            "contract_id": str(c7.id),
            "doc_type": "CORRESPONDENCE",
            "title": "C7 Secret Memo",
        },
    )
    assert c7_resp.status_code == 201

    unassigned_hits = (
        await client.get(
            "/api/v1/documents/search?q=SecretC7TokenGamma",
            headers=auth_headers("tom.becker@northstar.test"),
        )
    ).json()
    assert unassigned_hits == []

    admin_hits = (
        await client.get(
            "/api/v1/documents/search?q=SecretC7TokenGamma",
            headers=auth_headers("admin@northstar.test"),
        )
    ).json()
    assert len(admin_hits) == 1

    # 4. Financial statement excluded for Legal, visible to Finance
    supplier = await db_session.scalar(select(Supplier).limit(1))
    assert supplier is not None
    fin_pdf = build_synthetic_pdf("Fin", "FY25", ["FinSecretTokenDelta"])
    fin_resp = await client.post(
        "/api/v1/documents",
        headers=auth_headers("meera.iyer@northstar.test"),
        files={"file": ("fin.pdf", fin_pdf, PDF_MIME)},
        data={
            "owner_type": "SUPPLIER",
            "supplier_id": str(supplier.id),
            "doc_type": "FINANCIAL_STATEMENT",
            "title": "Financials FY25",
        },
    )
    assert fin_resp.status_code == 201

    legal_fin = (
        await client.get(
            "/api/v1/documents/search?q=FinSecretTokenDelta",
            headers=auth_headers("daniel.weber@northstar.test"),
        )
    ).json()
    assert legal_fin == []

    finance_fin = (
        await client.get(
            "/api/v1/documents/search?q=FinSecretTokenDelta",
            headers=auth_headers("sofia.marques@northstar.test"),
        )
    ).json()
    assert len(finance_fin) == 1


@pytest.mark.asyncio
async def test_ac_19_10_search_requires_min_3_chars(
    client: AsyncClient,
    auth_headers,
):
    resp = await client.get(
        "/api/v1/documents/search?q=ab",
        headers=auth_headers("meera.iyer@northstar.test"),
    )
    assert resp.status_code == 422
