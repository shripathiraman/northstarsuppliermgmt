"""Supplier ORM model."""

import uuid
from datetime import datetime

from sqlalchemy import (
    CHAR,
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.core.enums import SupplierRisk, SupplierStatus


class Supplier(Base):
    """Registered vendor / supplier record."""

    __tablename__ = "suppliers"
    __table_args__ = (
        CheckConstraint("country ~ '^[A-Z]{2}$'", name="supplier_country_iso2"),
        Index("uq_suppliers_lower_name_country", func.lower(text("name")), text("country"), unique=True),
        Index(
            "ix_suppliers_name_trgm",
            "name",
            postgresql_using="gin",
            postgresql_ops={"name": "northstar.gin_trgm_ops"},
        ),
        {"schema": "northstar"},
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    supplier_code: Mapped[str] = mapped_column(String(12), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    country: Mapped[str] = mapped_column(CHAR(2), nullable=False)
    category: Mapped[str] = mapped_column(String(80), nullable=False)
    erp_reference: Mapped[str | None] = mapped_column(String(40), unique=True, nullable=True)
    contact_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    contact_email: Mapped[str | None] = mapped_column(String(254), nullable=True)
    status: Mapped[SupplierStatus] = mapped_column(
        Enum(SupplierStatus, name="supplier_status", schema="northstar", create_type=False),
        nullable=False,
        default=SupplierStatus.ACTIVE,
        server_default=text("'ACTIVE'"),
    )
    risk_rating: Mapped[SupplierRisk | None] = mapped_column(
        Enum(SupplierRisk, name="supplier_risk", schema="northstar", create_type=False),
        nullable=True,
    )
    risk_note: Mapped[str | None] = mapped_column(String(300), nullable=True)
    status_reason: Mapped[str | None] = mapped_column(String(300), nullable=True)
    status_changed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    status_changed_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("northstar.users.id", ondelete="SET NULL"),
        nullable=True,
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

    contracts = relationship("Contract", back_populates="supplier")
