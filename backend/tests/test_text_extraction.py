"""Tests for CC-08 T1 text extraction service and upload hook."""

import io

import docx
import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.contracts.models import Contract, ContractVersion
from app.core.audit import AuditEvent
from app.core.enums import AuditAction, DocumentSourceKind, ExtractionStatus
from app.documents.extraction import (
    DOCX_MIME,
    PDF_MIME,
    DefaultExtractor,
    Segment,
    extract_and_store_version,
    get_extractor,
)
from app.documents.models import DocumentText
from app.main import app
from seed import build_synthetic_docx, build_synthetic_pdf


def _make_blank_pdf() -> bytes:
    """Build a valid 1-page PDF with an empty content stream (no text layer)."""
    return build_synthetic_pdf("", "", [])


def _make_multi_heading_docx() -> bytes:
    doc = docx.Document()
    doc.add_heading("§1 Term", level=1)
    doc.add_paragraph("Initial term is 24 months.")
    doc.add_heading("§2 Notice", level=1)
    doc.add_paragraph("Notice period is 60 days prior to expiry.")
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def test_ac_19_9_default_extractor_pdf_and_docx():
    extractor = DefaultExtractor()

    pdf_bytes = build_synthetic_pdf("Northstar MSA", "Draft v1", ["§5 Notice period is 60 days."])
    pdf_segments = extractor.extract(pdf_bytes, PDF_MIME)
    assert len(pdf_segments) == 1
    assert pdf_segments[0].page_no == 1
    assert pdf_segments[0].section is None
    assert "Notice period is 60 days" in pdf_segments[0].text

    docx_bytes = _make_multi_heading_docx()
    docx_segments = extractor.extract(docx_bytes, DOCX_MIME)
    assert len(docx_segments) == 2
    assert docx_segments[0].page_no is None
    assert docx_segments[0].section == "§1 Term"
    assert "24 months" in docx_segments[0].text
    assert docx_segments[1].section == "§2 Notice"
    assert "60 days" in docx_segments[1].text

    blank_pdf = _make_blank_pdf()
    assert extractor.extract(blank_pdf, PDF_MIME) == []


@pytest.mark.asyncio
async def test_ac_19_9_upload_contract_version_extracts_text(
    client: AsyncClient,
    db_session: AsyncSession,
    auth_headers,
):
    contract = await db_session.scalar(
        select(Contract).where(Contract.contract_ref == "NS-2026-0001")
    )
    assert contract is not None

    pdf_bytes = build_synthetic_pdf("SOW Addendum", "V2", ["Clause 5 Notice: 90 days written."])
    resp = await client.post(
        f"/api/v1/contracts/{contract.id}/versions",
        headers={
            **auth_headers("meera.iyer@northstar.test"),
            "If-Match": f'W/"{contract.version}"',
        },
        files={"file": ("sow_v2.pdf", pdf_bytes, PDF_MIME)},
        data={"version_status": "DRAFT", "is_signed": "false"},
    )
    assert resp.status_code == 201, resp.text
    version_id = resp.json()["id"]

    cv = await db_session.scalar(select(ContractVersion).where(ContractVersion.id == version_id))
    assert cv is not None
    assert cv.extraction_status == ExtractionStatus.EXTRACTED

    texts = (
        await db_session.scalars(
            select(DocumentText).where(DocumentText.contract_version_id == cv.id)
        )
    ).all()
    assert len(texts) >= 1
    assert texts[0].page_no == 1
    assert "90 days written" in texts[0].text

    # Re-running extract_and_store_version is idempotent (replaces, does not duplicate)
    status = await extract_and_store_version(
        db_session,
        source_kind=DocumentSourceKind.CONTRACT_VERSION,
        version_id=cv.id,
        actor_user_id=cv.uploaded_by,
        extractor=DefaultExtractor(),
    )
    assert status == ExtractionStatus.EXTRACTED
    count = await db_session.scalar(
        select(func.count(DocumentText.id)).where(DocumentText.contract_version_id == cv.id)
    )
    assert count == len(texts)


@pytest.mark.asyncio
async def test_ac_19_9_no_text_pdf_sets_no_text_status(
    client: AsyncClient,
    db_session: AsyncSession,
    auth_headers,
):
    contract = await db_session.scalar(
        select(Contract).where(Contract.contract_ref == "NS-2026-0001")
    )
    assert contract is not None

    # Inject an extractor that returns empty segments (simulating scanned image-only PDF)
    class _EmptyExtractor:
        def extract(self, content: bytes, mime_type: str) -> list[Segment]:
            return []

    app.dependency_overrides[get_extractor] = lambda: _EmptyExtractor()
    try:
        resp = await client.post(
            f"/api/v1/contracts/{contract.id}/versions",
            headers={
                **auth_headers("meera.iyer@northstar.test"),
                "If-Match": f'W/"{contract.version}"',
            },
            files={"file": ("scan.pdf", _make_blank_pdf(), PDF_MIME)},
            data={"version_status": "DRAFT", "is_signed": "false"},
        )
    finally:
        app.dependency_overrides.pop(get_extractor, None)

    assert resp.status_code == 201, resp.text
    version_id = resp.json()["id"]
    cv = await db_session.scalar(select(ContractVersion).where(ContractVersion.id == version_id))
    assert cv is not None
    assert cv.extraction_status == ExtractionStatus.NO_TEXT
    count = await db_session.scalar(
        select(func.count(DocumentText.id)).where(DocumentText.contract_version_id == cv.id)
    )
    assert count == 0


@pytest.mark.asyncio
async def test_ac_19_9_extractor_failure_does_not_block_upload(
    client: AsyncClient,
    db_session: AsyncSession,
    auth_headers,
):
    contract = await db_session.scalar(
        select(Contract).where(Contract.contract_ref == "NS-2026-0001")
    )
    assert contract is not None

    class _FailingExtractor:
        def extract(self, content: bytes, mime_type: str) -> list[Segment]:
            raise RuntimeError("Corrupt PDF xref stream")

    app.dependency_overrides[get_extractor] = lambda: _FailingExtractor()
    try:
        docx_bytes = build_synthetic_docx("Fallback", "Sub", ["Body line"])
        resp = await client.post(
            f"/api/v1/contracts/{contract.id}/versions",
            headers={
                **auth_headers("meera.iyer@northstar.test"),
                "If-Match": f'W/"{contract.version}"',
            },
            files={"file": ("broken.docx", docx_bytes, DOCX_MIME)},
            data={"version_status": "DRAFT", "is_signed": "false"},
        )
    finally:
        app.dependency_overrides.pop(get_extractor, None)

    assert resp.status_code == 201, resp.text
    version_id = resp.json()["id"]
    cv = await db_session.scalar(select(ContractVersion).where(ContractVersion.id == version_id))
    assert cv is not None
    assert cv.extraction_status == ExtractionStatus.FAILED
    assert cv.extraction_error is not None
    assert "Corrupt PDF xref stream" in cv.extraction_error

    audit = await db_session.scalar(
        select(AuditEvent).where(
            AuditEvent.entity_id == cv.id,
            AuditEvent.action == AuditAction.TEXT_EXTRACTED,
        )
    )
    assert audit is not None
    assert audit.details["status"] == "FAILED"
