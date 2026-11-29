from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    Computed,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ENUM
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.models.base import Base


class Contract(Base):
    __tablename__ = "contracts"
    __table_args__ = (
        CheckConstraint(
            "expiry_date > start_date",
            name="contracts_date_range_check",
        ),
        CheckConstraint(
            "notice_period_days >= 0",
            name="contracts_notice_period_check",
        ),
        CheckConstraint(
            "notice_deadline >= start_date",
            name="contracts_notice_deadline_check",
        ),
        CheckConstraint(
            "value IS NULL OR value >= 0",
            name="contracts_value_check",
        ),
        CheckConstraint(
            "currency IS NULL OR currency ~ '^[A-Z]{3}$'",
            name="contracts_currency_check",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    contract_ref: Mapped[str] = mapped_column(String(16), unique=True, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    supplier_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(f"{Base.metadata.schema}.suppliers.id"),
        nullable=False,
    )
    owner_user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(f"{Base.metadata.schema}.users.id"),
        nullable=False,
    )
    contract_type: Mapped[str] = mapped_column(
        ENUM(
            "SERVICES",
            "LICENCE",
            "SLA",
            "SUPPLY",
            "OTHER",
            name="contract_type",
            schema=Base.metadata.schema,
            create_type=False,
        ),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        ENUM(
            "DRAFT",
            "IN_REVIEW",
            "APPROVED",
            "SIGNED",
            "ACTIVE",
            "TERMINATED",
            name="contract_status",
            schema=Base.metadata.schema,
            create_type=False,
        ),
        nullable=False,
        server_default=text("'DRAFT'"),
    )
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    expiry_date: Mapped[date] = mapped_column(Date, nullable=False)
    notice_period_days: Mapped[int] = mapped_column(Integer, nullable=False)
    notice_deadline: Mapped[date] = mapped_column(
        Date,
        Computed("expiry_date - notice_period_days", persisted=True),
        nullable=False,
    )
    value: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    currency: Mapped[str | None] = mapped_column(String(3))
    next_action_text: Mapped[str | None] = mapped_column(String(300))
    next_action_owner_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(f"{Base.metadata.schema}.users.id"),
    )
    next_action_due: Mapped[date | None] = mapped_column(Date)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
