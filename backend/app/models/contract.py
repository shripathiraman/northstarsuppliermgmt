"""Contract ORM model."""

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    CHAR,
    CheckConstraint,
    Computed,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.enums import ContractStatus, ContractType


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
        Index("ix_contracts_notice_deadline", "notice_deadline"),
        Index("ix_contracts_owner_user_id", "owner_user_id"),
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
    next_action_owner = relationship("User", foreign_keys=[next_action_owner_id])
    versions = relationship("ContractVersion", back_populates="contract", order_by="ContractVersion.version_no.desc()")
    approvals = relationship("ContractApproval", back_populates="contract", order_by="ContractApproval.sequence.asc()")
