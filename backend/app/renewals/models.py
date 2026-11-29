"""RenewalCase and RenewalReview ORM models (CC-04, ADR-0011)."""

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.core.enums import (
    ApprovalStatus,
    ApproverRole,
    NoticeMethod,
    RenewalCaseStatus,
    RenewalDecision,
)

CASE_STATUS_CHECK = (
    "status IN ('" + "', '".join(s.value for s in RenewalCaseStatus) + "')"
)
DECISION_ENUM_VALUES = "', '".join(d.value for d in RenewalDecision)
RECOMMENDATION_CHECK = f"recommendation IS NULL OR recommendation IN ('{DECISION_ENUM_VALUES}')"
DECISION_CHECK = f"decision IS NULL OR decision IN ('{DECISION_ENUM_VALUES}')"
NOTICE_METHOD_VALUES = "', '".join(m.value for m in NoticeMethod)
NOTICE_METHOD_CHECK = f"notice_method IS NULL OR notice_method IN ('{NOTICE_METHOD_VALUES}')"


class RenewalCase(Base):
    """One renewal workflow case for a contract; at most one OPEN/IN_REVIEW per contract."""

    __tablename__ = "renewal_cases"
    __table_args__ = (
        CheckConstraint(CASE_STATUS_CHECK, name="renewal_case_status"),
        CheckConstraint(RECOMMENDATION_CHECK, name="renewal_case_recommendation"),
        CheckConstraint(DECISION_CHECK, name="renewal_case_decision"),
        CheckConstraint(NOTICE_METHOD_CHECK, name="renewal_case_notice_method"),
        Index(
            "uq_renewal_cases_one_open_per_contract",
            "contract_id",
            unique=True,
            postgresql_where=text("status IN ('OPEN', 'IN_REVIEW')"),
        ),
        Index("ix_renewal_cases_contract_id", "contract_id"),
        {"schema": "northstar"},
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    contract_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("northstar.contracts.id", ondelete="CASCADE"),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default=RenewalCaseStatus.OPEN.value
    )
    started_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("northstar.users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    reason: Mapped[str] = mapped_column(Text, nullable=False)

    recommendation: Mapped[str | None] = mapped_column(String(20), nullable=True)
    recommendation_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    recommended_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("northstar.users.id", ondelete="RESTRICT"),
        nullable=True,
    )
    recommended_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    decision: Mapped[str | None] = mapped_column(String(20), nullable=True)
    decision_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    decided_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("northstar.users.id", ondelete="RESTRICT"),
        nullable=True,
    )
    decided_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    new_expiry_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    new_notice_period_days: Mapped[int | None] = mapped_column(Integer, nullable=True)

    notice_sent_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    notice_method: Mapped[str | None] = mapped_column(String(20), nullable=True)
    notice_reference: Mapped[str | None] = mapped_column(String(200), nullable=True)
    notice_on_time: Mapped[bool | None] = mapped_column(Boolean, nullable=True)

    resubmit_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    proposed_value: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    proposed_currency: Mapped[str | None] = mapped_column(String(3), nullable=True)
    proposed_expiry_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    proposed_notice_period_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    returned_at_version_no: Mapped[int | None] = mapped_column(Integer, nullable=True)
    resubmit_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    last_return_reasons: Mapped[list[dict[str, str | None]] | None] = mapped_column(
        JSONB, nullable=True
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

    reviews: Mapped[list["RenewalReview"]] = relationship(
        back_populates="renewal_case",
        cascade="all, delete-orphan",
        order_by="RenewalReview.sequence",
    )


class RenewalReview(Base):
    """Assigned reviewer decision on a renewal case, bound to a contract version."""

    __tablename__ = "renewal_reviews"
    __table_args__ = (
        UniqueConstraint(
            "renewal_case_id",
            "reviewer_user_id",
            name="uq_renewal_reviews_case_reviewer",
        ),
        {"schema": "northstar"},
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    renewal_case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("northstar.renewal_cases.id", ondelete="CASCADE"),
        nullable=False,
    )
    reviewer_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("northstar.users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    reviewer_role: Mapped[ApproverRole] = mapped_column(
        Enum(ApproverRole, name="approver_role", schema="northstar", create_type=False),
        nullable=False,
    )
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[ApprovalStatus] = mapped_column(
        Enum(ApprovalStatus, name="approval_status", schema="northstar", create_type=False),
        nullable=False,
        default=ApprovalStatus.PENDING,
    )
    decision_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    contract_version_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("northstar.contract_versions.id", ondelete="RESTRICT"),
        nullable=True,
    )
    decided_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)

    renewal_case: Mapped[RenewalCase] = relationship(back_populates="reviews")
