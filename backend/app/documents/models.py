"""ORM models for Document, DocumentVersion, DocumentFile, and DocumentText."""

import uuid
from datetime import date, datetime

from sqlalchemy import (
    CHAR,
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.core.enums import (
    CONTRACT_DOC_TYPES,
    LIBRARY_DOC_TYPES,
    SUPPLIER_DOC_TYPES,
    DocumentOwnerType,
    DocumentSourceKind,
    DocumentStatus,
    DocumentType,
    ExtractionStatus,
    IngestStatus,
)


def _in_list(values: frozenset[DocumentType]) -> str:
    return ", ".join(f"'{v.value}'" for v in sorted(values, key=lambda x: x.value))


class Document(Base):
    """Generic managed document owned by a contract, supplier, or the shared library."""

    __tablename__ = "documents"
    __table_args__ = (
        CheckConstraint(
            "(owner_type = 'CONTRACT' AND contract_id IS NOT NULL AND supplier_id IS NULL) OR "
            "(owner_type = 'SUPPLIER' AND supplier_id IS NOT NULL AND contract_id IS NULL) OR "
            "(owner_type = 'LIBRARY' AND contract_id IS NULL AND supplier_id IS NULL)",
            name="ck_documents_owner_fk_match",
        ),
        CheckConstraint(
            f"(owner_type = 'CONTRACT' AND doc_type IN ({_in_list(CONTRACT_DOC_TYPES)})) OR "
            f"(owner_type = 'SUPPLIER' AND doc_type IN ({_in_list(SUPPLIER_DOC_TYPES)})) OR "
            f"(owner_type = 'LIBRARY' AND doc_type IN ({_in_list(LIBRARY_DOC_TYPES)}))",
            name="ck_documents_doc_type_matches_owner",
        ),
        CheckConstraint("current_version_no >= 1", name="ck_documents_current_version_positive"),
        Index("ix_documents_contract_id", "contract_id"),
        Index("ix_documents_supplier_id", "supplier_id"),
        Index("ix_documents_owner_type_status", "owner_type", "status"),
        {"schema": "northstar"},
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    owner_type: Mapped[DocumentOwnerType] = mapped_column(
        Enum(DocumentOwnerType, name="document_owner_type", schema="northstar", create_type=False),
        nullable=False,
    )
    contract_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("northstar.contracts.id", ondelete="RESTRICT"), nullable=True
    )
    supplier_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("northstar.suppliers.id", ondelete="RESTRICT"), nullable=True
    )
    doc_type: Mapped[DocumentType] = mapped_column(
        Enum(DocumentType, name="document_type", schema="northstar", create_type=False),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(String(500), nullable=True)
    expiry_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[DocumentStatus] = mapped_column(
        Enum(DocumentStatus, name="document_status", schema="northstar", create_type=False),
        nullable=False,
        default=DocumentStatus.ACTIVE,
        server_default=text("'ACTIVE'"),
    )
    archived_reason: Mapped[str | None] = mapped_column(String(300), nullable=True)
    current_version_no: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default=text("1")
    )
    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("northstar.users.id", ondelete="RESTRICT"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
    version: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default=text("1")
    )

    contract = relationship("Contract", foreign_keys=[contract_id])
    supplier = relationship("Supplier", foreign_keys=[supplier_id])
    creator = relationship("User", foreign_keys=[created_by])
    versions = relationship(
        "DocumentVersion",
        back_populates="document",
        order_by="DocumentVersion.version_no.desc()",
    )


class DocumentVersion(Base):
    """Immutable uploaded file version belonging to a managed Document."""

    __tablename__ = "document_versions"
    __table_args__ = (
        UniqueConstraint("document_id", "version_no", name="uq_document_versions_doc_version_no"),
        CheckConstraint("version_no >= 1", name="ck_document_versions_version_no_positive"),
        CheckConstraint(
            "size_bytes > 0 AND size_bytes <= 20971520",
            name="ck_document_versions_size_range",
        ),
        Index("ix_document_versions_sha256", "sha256"),
        {"schema": "northstar"},
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("northstar.documents.id", ondelete="RESTRICT"), nullable=False
    )
    version_no: Mapped[int] = mapped_column(Integer, nullable=False)
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(120), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sha256: Mapped[str] = mapped_column(CHAR(64), nullable=False)
    note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    uploaded_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("northstar.users.id", ondelete="RESTRICT"), nullable=False
    )
    uploaded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    superseded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    extraction_status: Mapped[ExtractionStatus] = mapped_column(
        Enum(ExtractionStatus, name="extraction_status", schema="northstar", create_type=False),
        nullable=False,
        default=ExtractionStatus.PENDING,
        server_default=text("'PENDING'"),
    )
    extraction_error: Mapped[str | None] = mapped_column(String(500), nullable=True)
    ingest_status: Mapped[IngestStatus] = mapped_column(
        Enum(IngestStatus, name="ingest_status", schema="northstar", create_type=False),
        nullable=False,
        default=IngestStatus.PENDING,
        server_default=text("'PENDING'"),
    )
    ingest_error: Mapped[str | None] = mapped_column(String(500), nullable=True)

    document = relationship("Document", back_populates="versions")
    uploader = relationship("User", foreign_keys=[uploaded_by])
    file_record = relationship("DocumentFile", back_populates="version", uselist=False)


class DocumentFile(Base):
    """Immutable binary content (PDF/DOCX) for a DocumentVersion."""

    __tablename__ = "document_files"
    __table_args__ = (
        CheckConstraint(
            "octet_length(content) > 0 AND octet_length(content) <= 20971520",
            name="ck_document_files_size_range",
        ),
        {"schema": "northstar"},
    )

    version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("northstar.document_versions.id", ondelete="RESTRICT"),
        primary_key=True,
    )
    content: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    version = relationship("DocumentVersion", back_populates="file_record")


class DocumentText(Base):
    """Extracted text segment (per PDF page or DOCX heading section) for search & RAG."""

    __tablename__ = "document_texts"
    __table_args__ = (
        CheckConstraint(
            "(source_kind = 'CONTRACT_VERSION' AND contract_version_id IS NOT NULL "
            "AND document_version_id IS NULL) OR "
            "(source_kind = 'DOCUMENT_VERSION' AND document_version_id IS NOT NULL "
            "AND contract_version_id IS NULL)",
            name="ck_document_texts_source_fk_match",
        ),
        Index("ix_document_texts_contract_version_id", "contract_version_id"),
        Index("ix_document_texts_document_version_id", "document_version_id"),
        Index(
            "ix_document_texts_text_trgm",
            "text",
            postgresql_using="gin",
            postgresql_ops={"text": "northstar.gin_trgm_ops"},
        ),
        {"schema": "northstar"},
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    source_kind: Mapped[DocumentSourceKind] = mapped_column(
        Enum(DocumentSourceKind, name="document_source_kind", schema="northstar", create_type=False),
        nullable=False,
    )
    contract_version_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("northstar.contract_versions.id", ondelete="CASCADE"),
        nullable=True,
    )
    document_version_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("northstar.document_versions.id", ondelete="CASCADE"),
        nullable=True,
    )
    page_no: Mapped[int | None] = mapped_column(Integer, nullable=True)
    section: Mapped[str | None] = mapped_column(String(200), nullable=True)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    extracted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
