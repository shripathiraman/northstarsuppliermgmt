"""ContractApproval ORM model."""

import uuid
from datetime import date, datetime

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.enums import ApprovalStatus, ApproverRole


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
