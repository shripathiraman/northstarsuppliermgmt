"""Pydantic schemas for managed documents and keyword search (CC-08)."""

import uuid
from datetime import date, datetime
from typing import Any

from pydantic import Field

from app.auth.schemas import UserSummary
from app.core.enums import (
    AuditAction,
    DocumentOwnerType,
    DocumentSourceKind,
    DocumentStatus,
    DocumentType,
    ExtractionStatus,
)
from app.core.schemas import OrmSchema, StrictSchema


class DocumentVersionOut(OrmSchema):
    """Single immutable version of a managed document."""

    id: uuid.UUID
    version_no: int
    file_name: str
    mime_type: str
    size_bytes: int
    sha256: str
    note: str | None = None
    uploaded_by: UserSummary = Field(validation_alias="uploader")
    uploaded_at: datetime
    superseded_at: datetime | None = None
    extraction_status: ExtractionStatus = ExtractionStatus.PENDING
    extraction_error: str | None = None


class DocumentListItemOut(OrmSchema):
    """Summary representation of a managed document with its current version."""

    id: uuid.UUID
    owner_type: DocumentOwnerType
    contract_id: uuid.UUID | None = None
    supplier_id: uuid.UUID | None = None
    owner_label: str
    doc_type: DocumentType
    title: str
    description: str | None = None
    expiry_date: date | None = None
    status: DocumentStatus
    archived_reason: str | None = None
    current_version_no: int
    current_version: DocumentVersionOut | None = None
    created_at: datetime
    updated_at: datetime
    version: int = 1


class DocumentAuditEventOut(OrmSchema):
    """Audit trail entry for a managed document."""

    id: uuid.UUID
    action: AuditAction
    actor_name: str
    occurred_at: datetime
    details: dict[str, Any] = Field(default_factory=dict)


class DocumentDetailOut(DocumentListItemOut):
    """Full document metadata, version history, and audit trail."""

    versions: list[DocumentVersionOut] = Field(default_factory=list)
    audit_events: list[DocumentAuditEventOut] = Field(default_factory=list)


class DocumentUpdate(StrictSchema):
    """Metadata update payload for PATCH /documents/{id}."""

    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=500)
    expiry_date: date | None = None


class DocumentArchiveRequest(StrictSchema):
    """Archive payload for POST /documents/{id}/archive."""

    reason: str = Field(min_length=3, max_length=300)


class DocumentSearchHitOut(OrmSchema):
    """Keyword search match across extracted text segments."""

    source_kind: DocumentSourceKind
    document_id: uuid.UUID | None = None
    contract_id: uuid.UUID | None = None
    version_id: uuid.UUID
    title: str
    owner_label: str
    version_no: int
    version_status: str | None = None
    page_no: int | None = None
    section: str | None = None
    snippet: str
