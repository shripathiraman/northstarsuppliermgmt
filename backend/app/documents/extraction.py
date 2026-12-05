"""PDF and DOCX text extraction service and background runner (CC-08)."""

import io
import logging
import uuid
from dataclasses import dataclass
from typing import Protocol

import docx
import pypdf
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.contracts.models import ContractVersion, ContractVersionFile
from app.core.audit import record_audit_event
from app.core.enums import AuditAction, DocumentSourceKind, ExtractionStatus
from app.documents.models import DocumentFile, DocumentText, DocumentVersion

logger = logging.getLogger(__name__)

PDF_MIME = "application/pdf"
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


@dataclass(frozen=True, slots=True)
class Segment:
    """Single extracted text unit (a PDF page or a DOCX heading section)."""

    page_no: int | None
    section: str | None
    text: str


class Extractor(Protocol):
    """Protocol for text extraction implementations (injectable in tests)."""

    def extract(self, content: bytes, mime_type: str) -> list[Segment]:
        """Extract ordered text segments from raw PDF or DOCX bytes."""
        ...


class DefaultExtractor:
    """Production text extractor using pypdf for PDFs and python-docx for DOCX."""

    def extract(self, content: bytes, mime_type: str) -> list[Segment]:
        if mime_type == PDF_MIME:
            return self._extract_pdf(content)
        if mime_type == DOCX_MIME:
            return self._extract_docx(content)
        raise ValueError(f"Unsupported MIME type for extraction: {mime_type}")

    @staticmethod
    def _extract_pdf(content: bytes) -> list[Segment]:
        reader = pypdf.PdfReader(io.BytesIO(content))
        segments: list[Segment] = []
        for idx, page in enumerate(reader.pages, start=1):
            text = (page.extract_text() or "").strip()
            if text:
                segments.append(Segment(page_no=idx, section=None, text=text))
        return segments

    @staticmethod
    def _extract_docx(content: bytes) -> list[Segment]:
        document = docx.Document(io.BytesIO(content))
        segments: list[Segment] = []
        current_section: str | None = None
        buffer: list[str] = []

        def _flush() -> None:
            joined = "\n".join(buffer).strip()
            if joined:
                segments.append(Segment(page_no=None, section=current_section, text=joined))
            buffer.clear()

        for para in document.paragraphs:
            text = para.text.strip()
            if not text:
                continue
            style_name = (para.style.name if para.style else "") or ""
            if style_name.startswith("Heading") or style_name == "Title":
                _flush()
                current_section = text[:200]
            else:
                buffer.append(text)

        _flush()

        for table in document.tables:
            rows_text: list[str] = []
            for row in table.rows:
                cells = [c.text.strip() for c in row.cells if c.text.strip()]
                if cells:
                    rows_text.append(" | ".join(cells))
            if rows_text:
                segments.append(
                    Segment(
                        page_no=None,
                        section=current_section or "Table",
                        text="\n".join(rows_text),
                    )
                )

        return segments


def get_extractor() -> Extractor:
    """FastAPI dependency returning the default PDF/DOCX text extractor."""
    return DefaultExtractor()


async def extract_and_store_version(
    db: AsyncSession,
    *,
    source_kind: DocumentSourceKind,
    version_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    extractor: Extractor,
) -> ExtractionStatus:
    """Extract text for a ContractVersion or DocumentVersion and persist DocumentText rows."""
    contract_id: uuid.UUID | None = None
    if source_kind == DocumentSourceKind.CONTRACT_VERSION:
        version_row = await db.scalar(
            select(ContractVersion).where(ContractVersion.id == version_id)
        )
        file_bytes = await db.scalar(
            select(ContractVersionFile.content).where(ContractVersionFile.version_id == version_id)
        )
        if version_row is not None:
            contract_id = version_row.contract_id
        fk_col = DocumentText.contract_version_id
        entity_type = "CONTRACT_VERSION"
    else:
        version_row = await db.scalar(
            select(DocumentVersion).where(DocumentVersion.id == version_id)
        )
        file_bytes = await db.scalar(
            select(DocumentFile.content).where(DocumentFile.version_id == version_id)
        )
        fk_col = DocumentText.document_version_id
        entity_type = "DOCUMENT_VERSION"

    if version_row is None or file_bytes is None:
        logger.warning("Skipping extraction: missing version or file bytes for %s", version_id)
        return ExtractionStatus.FAILED

    await db.execute(
        delete(DocumentText).where(
            DocumentText.source_kind == source_kind,
            fk_col == version_id,
        )
    )

    try:
        segments = extractor.extract(file_bytes, version_row.mime_type)
        non_empty = [s for s in segments if s.text and s.text.strip()]
        if not non_empty:
            version_row.extraction_status = ExtractionStatus.NO_TEXT
            version_row.extraction_error = None
        else:
            for seg in non_empty:
                db.add(
                    DocumentText(
                        source_kind=source_kind,
                        contract_version_id=(
                            version_id
                            if source_kind == DocumentSourceKind.CONTRACT_VERSION
                            else None
                        ),
                        document_version_id=(
                            version_id
                            if source_kind == DocumentSourceKind.DOCUMENT_VERSION
                            else None
                        ),
                        page_no=seg.page_no,
                        section=seg.section[:200] if seg.section else None,
                        text=seg.text.strip(),
                    )
                )
            version_row.extraction_status = ExtractionStatus.EXTRACTED
            version_row.extraction_error = None
    except Exception as exc:
        err_msg = str(exc)[:500] or exc.__class__.__name__
        logger.exception("Text extraction failed for %s %s", source_kind.value, version_id)
        version_row.extraction_status = ExtractionStatus.FAILED
        version_row.extraction_error = err_msg
        record_audit_event(
            db,
            entity_type=entity_type,
            entity_id=version_id,
            contract_id=contract_id,
            action=AuditAction.TEXT_EXTRACTED,
            actor_user_id=actor_user_id,
            details={"status": "FAILED", "error": err_msg},
        )

    await db.flush()
    return version_row.extraction_status


async def run_extraction_background(
    db: AsyncSession,
    *,
    source_kind: DocumentSourceKind,
    version_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    extractor: Extractor,
) -> None:
    """Background task wrapper that runs extraction, then chunk ingestion, and commits."""
    from app.knowledge.config import get_knowledge_settings
    from app.knowledge.embed import get_embedder
    from app.knowledge.ingest import ingest_version

    try:
        status = await extract_and_store_version(
            db,
            source_kind=source_kind,
            version_id=version_id,
            actor_user_id=actor_user_id,
            extractor=extractor,
        )
        if status == ExtractionStatus.EXTRACTED:
            await ingest_version(
                db,
                source_kind=source_kind,
                version_id=version_id,
                embedder=get_embedder(),
                strategy=get_knowledge_settings().chunk_strategy,
            )
        await db.commit()
    except Exception:
        logger.exception("Unhandled error in background extraction for %s", version_id)
        await db.rollback()
