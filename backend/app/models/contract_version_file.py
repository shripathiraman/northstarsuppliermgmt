"""ContractVersionFile ORM model storing document bytes in PostgreSQL."""

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, LargeBinary, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class ContractVersionFile(Base):
    """Immutable binary content (PDF/DOCX) for a contract version."""

    __tablename__ = "contract_version_files"
    __table_args__ = (
        CheckConstraint(
            "octet_length(content) > 0 AND octet_length(content) <= 20971520",
            name="contract_version_file_size_range",
        ),
        {"schema": "northstar"},
    )

    version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("northstar.contract_versions.id", ondelete="RESTRICT"),
        primary_key=True,
    )
    content: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    version = relationship("ContractVersion", back_populates="file_record")
