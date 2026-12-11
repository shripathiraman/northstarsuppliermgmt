"""PostgreSQL BYTEA storage adapter for contract document versions."""

import uuid

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.contracts.models import ContractVersionFile


class StorageUnavailableError(Exception):
    """Raised when document bytes cannot be written to PostgreSQL."""


class StorageFileNotFoundError(Exception):
    """Raised when document bytes for a version_id do not exist in PostgreSQL."""


class PostgresDocumentStorage:
    """Stores and retrieves PDF/DOCX bytes in northstar.contract_version_files."""

    async def save(
        self, db: AsyncSession, version_id: uuid.UUID, content: bytes
    ) -> ContractVersionFile:
        """Persist document bytes in the active database transaction."""
        try:
            record = ContractVersionFile(version_id=version_id, content=content)
            db.add(record)
            await db.flush()
            return record
        except SQLAlchemyError as exc:
            raise StorageUnavailableError(str(exc)) from exc

    async def open(self, db: AsyncSession, version_id: uuid.UUID) -> bytes:
        """Fetch raw document bytes for version_id or raise StorageFileNotFoundError."""
        try:
            content = await db.scalar(
                select(ContractVersionFile.content).where(
                    ContractVersionFile.version_id == version_id
                )
            )
        except SQLAlchemyError as exc:
            raise StorageUnavailableError(str(exc)) from exc

        if content is None:
            raise StorageFileNotFoundError(f"Missing document bytes for version: {version_id}")
        return content
