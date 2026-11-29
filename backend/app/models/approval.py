from datetime import date
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    Date,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.dialects.postgresql import ENUM
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.models.base import Base


class ContractApproval(Base):
    __tablename__ = "contract_approvals"
    __table_args__ = (
        CheckConstraint("sequence > 0", name="ck_contract_approvals_sequence"),
        UniqueConstraint(
            "contract_id",
            "approver_user_id",
            name="uq_contract_approvals_contract_user",
        ),
        Index(
            "ix_contract_approvals_user_status",
            "approver_user_id",
            "status",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    contract_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(f"{Base.metadata.schema}.contracts.id"),
        nullable=False,
    )
    approver_user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(f"{Base.metadata.schema}.users.id"),
        nullable=False,
    )
    approver_role: Mapped[str] = mapped_column(String(30), nullable=False)
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(
        ENUM(
            "PENDING",
            "IN_REVIEW",
            "DONE",
            "RETURNED",
            name="approval_status",
            schema=Base.metadata.schema,
            create_type=False,
        ),
        nullable=False,
        server_default=text("'PENDING'"),
    )
    due_date: Mapped[date | None] = mapped_column(Date)
