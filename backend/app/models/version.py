from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ENUM
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.models.base import Base


class ContractVersion(Base):
    __tablename__ = "contract_versions"
    __table_args__ = (
        CheckConstraint("version_no > 0", name="ck_contract_versions_version_no"),
        CheckConstraint(
            "size_bytes BETWEEN 1 AND 20971520",
            name="ck_contract_versions_size_bytes",
        ),
        CheckConstraint(
            "sha256 ~ '^[0-9a-f]{64}$'",
            name="ck_contract_versions_sha256",
        ),
        UniqueConstraint("storage_key", name="uq_contract_versions_storage_key"),
        UniqueConstraint(
            "contract_id",
            "version_no",
            name="uq_contract_versions_contract_version",
        ),
        Index(
            "uq_contract_versions_approved_per_contract",
            "contract_id",
            unique=True,
            postgresql_where=text("version_status = 'APPROVED'"),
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
    version_no: Mapped[int] = mapped_column(Integer, nullable=False)
    version_status: Mapped[str] = mapped_column(
        ENUM(
            "DRAFT",
            "APPROVED",
            "SUPERSEDED",
            name="version_status",
            schema=Base.metadata.schema,
            create_type=False,
        ),
        nullable=False,
    )
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(127), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    storage_key: Mapped[str] = mapped_column(String, nullable=False)
    uploaded_by: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(f"{Base.metadata.schema}.users.id"),
        nullable=False,
    )
    uploaded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
