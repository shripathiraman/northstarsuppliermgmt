"""ContractVersion ORM model."""

import uuid
from datetime import datetime

from sqlalchemy import (
    CHAR,
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.enums import VersionStatus


class ContractVersion(Base):
    """Immutable uploaded document version belonging to a contract."""

    __tablename__ = "contract_versions"
    __table_args__ = (
        UniqueConstraint("contract_id", "version_no", name="uq_contract_versions_contract_version_no"),
        CheckConstraint("version_no >= 1", name="contract_version_no_positive"),
        CheckConstraint("size_bytes > 0 AND size_bytes <= 20971520", name="contract_version_size_range"),
        Index(
            "uq_contract_versions_one_approved",
            "contract_id",
            unique=True,
            postgresql_where=text("version_status = 'APPROVED'"),
        ),
        {"schema": "northstar"},
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    contract_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("northstar.contracts.id", ondelete="RESTRICT"), nullable=False
    )
    version_no: Mapped[int] = mapped_column(Integer, nullable=False)
    version_status: Mapped[VersionStatus] = mapped_column(
        Enum(VersionStatus, name="version_status", schema="northstar", create_type=False),
        nullable=False,
    )
    is_signed: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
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

    contract = relationship("Contract", back_populates="versions")
    uploader = relationship("User", foreign_keys=[uploaded_by])
    file_record = relationship("ContractVersionFile", back_populates="version", uselist=False)
