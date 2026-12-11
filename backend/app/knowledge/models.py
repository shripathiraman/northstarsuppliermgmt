"""ORM model for document_chunks (CC-10)."""

import uuid
from datetime import datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.enums import DocumentSourceKind

EMBEDDING_DIM = 384


class DocumentChunk(Base):
    """Chunked and optionally embedded text segment from DocumentText for hybrid RAG."""

    __tablename__ = "document_chunks"
    __table_args__ = (
        CheckConstraint(
            "(source_kind = 'CONTRACT_VERSION' AND contract_version_id IS NOT NULL "
            "AND document_version_id IS NULL) OR "
            "(source_kind = 'DOCUMENT_VERSION' AND document_version_id IS NOT NULL "
            "AND contract_version_id IS NULL)",
            name="ck_document_chunks_source_fk_match",
        ),
        CheckConstraint("chunk_index >= 0", name="ck_document_chunks_index_nonneg"),
        Index("ix_document_chunks_document_text_id", "document_text_id"),
        Index("ix_document_chunks_contract_version_id", "contract_version_id"),
        Index("ix_document_chunks_document_version_id", "document_version_id"),
        Index("ix_document_chunks_strategy", "chunk_strategy"),
        Index(
            "ix_document_chunks_text_trgm",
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
    document_text_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("northstar.document_texts.id", ondelete="CASCADE"),
        nullable=False,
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
    chunk_strategy: Mapped[str] = mapped_column(
        String(40),
        nullable=False,
        default="structure_recursive",
        server_default=text("'structure_recursive'"),
    )
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    page_no: Mapped[int | None] = mapped_column(Integer, nullable=True)
    section: Mapped[str | None] = mapped_column(String(200), nullable=True)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    embedding: Mapped[list[float] | None] = mapped_column(Vector(EMBEDDING_DIM), nullable=True)
    embedding_model: Mapped[str | None] = mapped_column(String(100), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
