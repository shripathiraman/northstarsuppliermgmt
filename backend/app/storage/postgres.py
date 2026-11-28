"""PostgreSQL BYTEA storage adapter for contract document versions."""

import uuid

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.models.contract_version_file import ContractVersionFile


class StorageUnavailableError(Exception):
    """Raised when document bytes cannot be written to PostgreSQL."""


class StorageFileNotFoundError(Exception):
    """Raised when document bytes for a version_id do not exist in PostgreSQL."""


class PostgresDocumentStorage:
    """Stores and retrieves PDF/DOCX bytes in northstar.contract_version_files."""

    def save(self, db: Session, version_id: uuid.UUID, content: bytes) -> ContractVersionFile:
        """Persist document bytes in the active database transaction."""
        try:
            record = ContractVersionFile(version_id=version_id, content=content)
            db.add(record)
            db.flush()
            return record
        except SQLAlchemyError as exc:
            raise StorageUnavailableError(str(exc)) from exc

    def open(self, db: Session, version_id: uuid.UUID) -> bytes:
        """Fetch raw document bytes for version_id or raise StorageFileNotFoundError."""
        try:
            content = db.scalar(
                select(ContractVersionFile.content).where(
                    ContractVersionFile.version_id == version_id
                )
            )
        except SQLAlchemyError as exc:
            raise StorageUnavailableError(str(exc)) from exc

        if content is None:
            raise StorageFileNotFoundError(f"Missing document bytes for version: {version_id}")
        return content
