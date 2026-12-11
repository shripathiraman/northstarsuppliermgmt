"""Backfill text extraction for all existing ContractVersion and DocumentVersion rows (CC-08)."""

import asyncio
import sys
from collections import Counter
from pathlib import Path

from sqlalchemy import select

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

# Allow running directly as `python scripts/extract_all.py` from `backend/`.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import app.models  # noqa: F401
from app.contracts.models import ContractVersion
from app.core.database import AsyncSessionLocal
from app.core.enums import DocumentSourceKind, ExtractionStatus
from app.documents.extraction import DefaultExtractor, extract_and_store_version
from app.documents.models import DocumentVersion


async def extract_all() -> Counter[ExtractionStatus]:
    """Run idempotent text extraction over every contract and document version."""
    extractor = DefaultExtractor()
    counts: Counter[ExtractionStatus] = Counter()

    async with AsyncSessionLocal() as db:
        cv_rows = (
            await db.execute(
                select(ContractVersion.id, ContractVersion.uploaded_by).order_by(
                    ContractVersion.uploaded_at.asc()
                )
            )
        ).all()
        for version_id, uploaded_by in cv_rows:
            status = await extract_and_store_version(
                db,
                source_kind=DocumentSourceKind.CONTRACT_VERSION,
                version_id=version_id,
                actor_user_id=uploaded_by,
                extractor=extractor,
            )
            counts[status] += 1

        dv_rows = (
            await db.execute(
                select(DocumentVersion.id, DocumentVersion.uploaded_by).order_by(
                    DocumentVersion.uploaded_at.asc()
                )
            )
        ).all()
        for version_id, uploaded_by in dv_rows:
            status = await extract_and_store_version(
                db,
                source_kind=DocumentSourceKind.DOCUMENT_VERSION,
                version_id=version_id,
                actor_user_id=uploaded_by,
                extractor=extractor,
            )
            counts[status] += 1

        await db.commit()

    return counts


if __name__ == "__main__":
    summary = asyncio.run(extract_all())
    print("Text extraction backfill complete:", {k.value: v for k, v in summary.items()})
