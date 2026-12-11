"""ORM models for the unified ReviewCycle domain (CC-06).

Tables: review_cycles, review_steps, review_round_events
"""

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
    ApproverRole,
    ReviewCyclePurpose,
    ReviewCycleStatus,
    ReviewDecisionCategory,
    ReviewStepDecision,
    ReviewStepStatus,
)

SCHEMA = "northstar"


class ReviewCycle(Base):
    """One review cycle for a contract version: Initial Approval, Amendment, or Renewal.

    A contract may have many historical cycles (round_no 1, 2, 3...) and at most one
    active cycle (status IN ('OPEN', 'IN_REVIEW', 'RETURNED')).
    """

    __tablename__ = "review_cycles"
    __table_args__ = (
        UniqueConstraint("contract_id", "round_no", name="uq_review_cycles_contract_round_no"),
        CheckConstraint(
            "purpose IN ('INITIAL_APPROVAL', 'AMENDMENT', 'RENEWAL')",
            name="ck_review_cycles_purpose",
        ),
        CheckConstraint(
            "status IN ('OPEN', 'IN_REVIEW', 'APPROVED', 'RETURNED', 'REJECTED')",
            name="ck_review_cycles_status",
        ),
        CheckConstraint("round_no >= 1", name="ck_review_cycles_round_no_positive"),
        CheckConstraint("current_round >= 1", name="ck_review_cycles_current_round_positive"),
        CheckConstraint(
            "renewal_decision IS NULL OR renewal_decision IN ('RENEW', 'RENEGOTIATE', 'TERMINATE')",
            name="ck_review_cycles_renewal_decision",
        ),
        CheckConstraint(
            "notice_method IS NULL OR notice_method IN ('EMAIL', 'LETTER', 'PORTAL')",
            name="ck_review_cycles_notice_method",
        ),
        Index(
            "uq_review_cycles_one_active_per_contract",
            "contract_id",
            unique=True,
            postgresql_where=text("status IN ('OPEN', 'IN_REVIEW', 'RETURNED')"),
        ),
        Index("ix_review_cycles_contract_id", "contract_id"),
        {"schema": SCHEMA},
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    contract_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(f"{SCHEMA}.contracts.id", ondelete="CASCADE"),
        nullable=False,
    )
    # Ordinal cycle number for this contract (1, 2, 3...)
    round_no: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default=text("1")
    )
    # Round/attempt inside this cycle (increments on each resubmit after RETURN)
    current_round: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default=text("1")
    )
    purpose: Mapped[ReviewCyclePurpose] = mapped_column(
        Enum(ReviewCyclePurpose, name="review_cycle_purpose", schema=SCHEMA, create_type=False),
        nullable=False,
    )
    status: Mapped[ReviewCycleStatus] = mapped_column(
        Enum(ReviewCycleStatus, name="review_cycle_status", schema=SCHEMA, create_type=False),
        nullable=False,
        default=ReviewCycleStatus.OPEN,
        server_default=text("'OPEN'"),
    )
    contract_version_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(f"{SCHEMA}.contract_versions.id", ondelete="RESTRICT"),
        nullable=True,
    )
    baseline_version_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(f"{SCHEMA}.contract_versions.id", ondelete="RESTRICT"),
        nullable=True,
    )
    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(f"{SCHEMA}.users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    submitted_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(f"{SCHEMA}.users.id", ondelete="RESTRICT"),
        nullable=True,
    )
    submitted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    closed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Proposed term changes for AMENDMENT / RENEWAL and deterministic "What changed" diff
    proposed_value: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    proposed_currency: Mapped[str | None] = mapped_column(String(3), nullable=True)
    proposed_start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    proposed_expiry_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    proposed_notice_period_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    proposed_uplift: Mapped[str | None] = mapped_column(String(100), nullable=True)
    proposed_auto_renewal: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    change_summary: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Renewal outcome fields (populated when purpose = RENEWAL and cycle is APPROVED)
    renewal_decision: Mapped[str | None] = mapped_column(String(20), nullable=True)
    renewal_decision_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    renewal_decided_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(f"{SCHEMA}.users.id", ondelete="RESTRICT"),
        nullable=True,
    )
    renewal_decided_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    new_expiry_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    new_notice_period_days: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # Notice proof fields
    notice_sent_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    notice_method: Mapped[str | None] = mapped_column(String(20), nullable=True)
    notice_reference: Mapped[str | None] = mapped_column(String(200), nullable=True)
    notice_on_time: Mapped[bool | None] = mapped_column(Boolean, nullable=True)

    version: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default=text("1")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    contract = relationship("Contract", back_populates="review_cycles", foreign_keys=[contract_id])
    contract_version = relationship("ContractVersion", foreign_keys=[contract_version_id])
    baseline_version = relationship("ContractVersion", foreign_keys=[baseline_version_id])
    creator = relationship("User", foreign_keys=[created_by])
    submitter = relationship("User", foreign_keys=[submitted_by])
    renewal_decider = relationship("User", foreign_keys=[renewal_decided_by])
    steps: Mapped[list["ReviewStep"]] = relationship(
        back_populates="cycle",
        cascade="all, delete-orphan",
        order_by="ReviewStep.sequence",
    )
    round_events: Mapped[list["ReviewRoundEvent"]] = relationship(
        back_populates="cycle",
        cascade="all, delete-orphan",
        order_by="ReviewRoundEvent.created_at",
    )


class ReviewStep(Base):
    """One sequential step in a ReviewCycle, assigned to one reviewer by role."""

    __tablename__ = "review_steps"
    __table_args__ = (
        UniqueConstraint("cycle_id", "role", name="uq_review_steps_cycle_role"),
        UniqueConstraint("cycle_id", "sequence", name="uq_review_steps_cycle_sequence"),
        CheckConstraint("sequence >= 1", name="ck_review_steps_sequence_positive"),
        CheckConstraint(
            "role IN ('LEGAL', 'FINANCE', 'SECURITY', 'PROCUREMENT')",
            name="ck_review_steps_role",
        ),
        CheckConstraint(
            "status IN ('PENDING', 'IN_REVIEW', 'APPROVED', 'RETURNED', 'REJECTED', 'SKIPPED')",
            name="ck_review_steps_status",
        ),
        Index("ix_review_steps_cycle_id", "cycle_id"),
        Index(
            "ix_review_steps_reviewer_in_review",
            "reviewer_user_id",
            "status",
            postgresql_where=text("status = 'IN_REVIEW'"),
        ),
        {"schema": SCHEMA},
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    cycle_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(f"{SCHEMA}.review_cycles.id", ondelete="CASCADE"),
        nullable=False,
    )
    role: Mapped[ApproverRole] = mapped_column(
        Enum(ApproverRole, name="approver_role", schema=SCHEMA, create_type=False),
        nullable=False,
    )
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[ReviewStepStatus] = mapped_column(
        Enum(ReviewStepStatus, name="review_step_status", schema=SCHEMA, create_type=False),
        nullable=False,
        default=ReviewStepStatus.PENDING,
        server_default=text("'PENDING'"),
    )
    reviewer_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(f"{SCHEMA}.users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    checklist: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    decision: Mapped[ReviewStepDecision | None] = mapped_column(
        Enum(ReviewStepDecision, name="review_step_decision", schema=SCHEMA, create_type=False),
        nullable=True,
    )
    decision_category: Mapped[ReviewDecisionCategory | None] = mapped_column(
        Enum(
            ReviewDecisionCategory,
            name="review_decision_category",
            schema=SCHEMA,
            create_type=False,
        ),
        nullable=True,
    )
    decision_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    owner_response: Mapped[str | None] = mapped_column(Text, nullable=True)
    responded_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    decided_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    delegated_from_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(f"{SCHEMA}.users.id", ondelete="RESTRICT"),
        nullable=True,
    )
    delegated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    cycle: Mapped[ReviewCycle] = relationship(back_populates="steps")
    reviewer = relationship("User", foreign_keys=[reviewer_user_id])
    delegated_from = relationship("User", foreign_keys=[delegated_from_user_id])


class ReviewRoundEvent(Base):
    """Immutable round/history snapshot for every submit, decision, delegation, resubmit, reminder."""

    __tablename__ = "review_round_events"
    __table_args__ = (
        CheckConstraint("round_no >= 1", name="ck_review_round_events_round_no_positive"),
        Index("ix_review_round_events_cycle_round", "cycle_id", "round_no"),
        {"schema": SCHEMA},
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    cycle_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(f"{SCHEMA}.review_cycles.id", ondelete="CASCADE"),
        nullable=False,
    )
    round_no: Mapped[int] = mapped_column(Integer, nullable=False)
    event_type: Mapped[str] = mapped_column(String(80), nullable=False)
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(f"{SCHEMA}.users.id", ondelete="RESTRICT"),
        nullable=True,
    )
    step_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    role: Mapped[ApproverRole | None] = mapped_column(
        Enum(ApproverRole, name="approver_role", schema=SCHEMA, create_type=False),
        nullable=True,
    )
    decision: Mapped[str | None] = mapped_column(String(20), nullable=True)
    decision_category: Mapped[str | None] = mapped_column(String(50), nullable=True)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    owner_response: Mapped[str | None] = mapped_column(Text, nullable=True)
    version_no: Mapped[int | None] = mapped_column(Integer, nullable=True)
    payload: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    cycle: Mapped[ReviewCycle] = relationship(back_populates="round_events")
    actor = relationship("User", foreign_keys=[actor_user_id])
