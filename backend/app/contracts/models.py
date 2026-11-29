"""Contract, ContractVersion, ContractVersionFile, and ContractApproval ORM models."""

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    CHAR,
    BigInteger,
    Boolean,
    CheckConstraint,
    Computed,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    Numeric,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.core.enums import (
    ApprovalStatus,
    ApproverRole,
    ContractCategory,
    ContractStatus,
    ContractType,
    VersionStatus,
)


class Contract(Base):
    """Supplier contract record with generated notice_deadline."""

    __tablename__ = "contracts"
    __table_args__ = (
        CheckConstraint("expiry_date > start_date", name="contract_expiry_after_start"),
        CheckConstraint(
            "effective_date IS NULL OR effective_date < expiry_date",
            name="contract_effective_before_expiry",
        ),
        CheckConstraint("notice_period_days >= 0", name="contract_notice_period_non_negative"),
        CheckConstraint("value IS NULL OR value >= 0", name="contract_value_non_negative"),
        CheckConstraint("currency IS NULL OR currency ~ '^[A-Z]{3}$'", name="contract_currency_iso4217"),
        CheckConstraint(
            "source_reference IS NULL OR source_reference ~ '^https://[^[:space:]]+$'",
            name="contract_source_reference_https",
        ),
        Index("ix_contracts_notice_deadline", "notice_deadline"),
        Index("ix_contracts_owner_user_id", "owner_user_id"),
        Index("ix_contracts_created_by_user_id", "created_by_user_id"),
        Index(
            "ix_contracts_title_trgm",
            "title",
            postgresql_using="gin",
            postgresql_ops={"title": "northstar.gin_trgm_ops"},
        ),
        {"schema": "northstar"},
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    contract_ref: Mapped[str] = mapped_column(String(16), unique=True, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    supplier_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("northstar.suppliers.id", ondelete="RESTRICT"), nullable=False
    )
    owner_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("northstar.users.id", ondelete="RESTRICT"), nullable=False
    )
    contract_type: Mapped[ContractType] = mapped_column(
        Enum(ContractType, name="contract_type", schema="northstar", create_type=False),
        nullable=False,
    )
    status: Mapped[ContractStatus] = mapped_column(
        Enum(ContractStatus, name="contract_status", schema="northstar", create_type=False),
        nullable=False,
        default=ContractStatus.DRAFT,
        server_default=text("'DRAFT'"),
    )
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    effective_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    expiry_date: Mapped[date] = mapped_column(Date, nullable=False)
    notice_period_days: Mapped[int] = mapped_column(Integer, nullable=False)
    notice_deadline: Mapped[date] = mapped_column(
        Date,
        Computed("expiry_date - notice_period_days", persisted=True),
        nullable=False,
    )
    value: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    currency: Mapped[str | None] = mapped_column(CHAR(3), nullable=True)
    next_action_text: Mapped[str | None] = mapped_column(String(300), nullable=True)
    next_action_owner_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("northstar.users.id", ondelete="RESTRICT"), nullable=True
    )
    next_action_due: Mapped[date | None] = mapped_column(Date, nullable=True)
    category: Mapped[ContractCategory | None] = mapped_column(
        Enum(ContractCategory, name="contract_category", schema="northstar", create_type=False),
        nullable=True,
    )
    source_reference: Mapped[str | None] = mapped_column(String(500), nullable=True)
    confidential: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("northstar.users.id", ondelete="RESTRICT"), nullable=True
    )
    version: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default=text("1")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    supplier = relationship("Supplier", back_populates="contracts")
    owner = relationship("User", foreign_keys=[owner_user_id])
    created_by = relationship("User", foreign_keys=[created_by_user_id])
    next_action_owner = relationship("User", foreign_keys=[next_action_owner_id])
    versions = relationship(
        "ContractVersion", back_populates="contract", order_by="ContractVersion.version_no.desc()"
    )
    approvals = relationship(
        "ContractApproval", back_populates="contract", order_by="ContractApproval.sequence.asc()"
    )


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


class ContractApproval(Base):
    """Approver assignment and status for a contract."""

    __tablename__ = "contract_approvals"
    __table_args__ = (
        UniqueConstraint("contract_id", "approver_user_id", name="uq_contract_approvals_contract_user"),
        CheckConstraint("sequence >= 1", name="contract_approval_sequence_positive"),
        Index("ix_contract_approvals_user_status", "approver_user_id", "status"),
        {"schema": "northstar"},
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    contract_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("northstar.contracts.id", ondelete="CASCADE"), nullable=False
    )
    approver_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("northstar.users.id", ondelete="RESTRICT"), nullable=False
    )
    approver_role: Mapped[ApproverRole] = mapped_column(
        Enum(ApproverRole, name="approver_role", schema="northstar", create_type=False),
        nullable=False,
    )
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[ApprovalStatus] = mapped_column(
        Enum(ApprovalStatus, name="approval_status", schema="northstar", create_type=False),
        nullable=False,
        default=ApprovalStatus.PENDING,
        server_default=text("'PENDING'"),
    )
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    contract = relationship("Contract", back_populates="approvals")
    approver = relationship("User", foreign_keys=[approver_user_id])
