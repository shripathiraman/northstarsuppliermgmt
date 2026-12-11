"""Backfill chunking and embeddings for all extracted ContractVersion and DocumentVersion rows (CC-10)."""

import argparse
import asyncio
import sys
from collections import Counter
from pathlib import Path

from sqlalchemy import select

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

# Allow running directly as `python scripts/ingest_all.py` from `backend/`.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import app.models  # noqa: F401
from app.contracts.models import ContractVersion
from app.core.database import AsyncSessionLocal
from app.core.enums import DocumentSourceKind, ExtractionStatus, IngestStatus
from app.documents.models import DocumentVersion
from app.knowledge.chunk import ChunkStrategy
from app.knowledge.embed import Embedder, get_embedder
from app.knowledge.ingest import ingest_version


async def ingest_all(
    *,
    strategies: tuple[ChunkStrategy, ...] = ("structure_recursive",),
    embedder: Embedder | None = None,
    use_default_embedder: bool = True,
) -> dict[str, Counter[IngestStatus]]:
    """Run idempotent chunk + embedding ingestion over all extracted versions."""
    active_embedder = get_embedder() if (embedder is None and use_default_embedder) else embedder
    results: dict[str, Counter[IngestStatus]] = {s: Counter() for s in strategies}

    async with AsyncSessionLocal() as db:
        cv_ids = list(
            (
                await db.scalars(
                    select(ContractVersion.id)
                    .where(ContractVersion.extraction_status == ExtractionStatus.EXTRACTED)
                    .order_by(ContractVersion.uploaded_at.asc())
                )
            ).all()
        )
        dv_ids = list(
            (
                await db.scalars(
                    select(DocumentVersion.id)
                    .where(DocumentVersion.extraction_status == ExtractionStatus.EXTRACTED)
                    .order_by(DocumentVersion.uploaded_at.asc())
                )
            ).all()
        )

        for strategy in strategies:
            for vid in cv_ids:
                status = await ingest_version(
                    db,
                    source_kind=DocumentSourceKind.CONTRACT_VERSION,
                    version_id=vid,
                    embedder=active_embedder,
                    strategy=strategy,
                )
                results[strategy][status] += 1
            for vid in dv_ids:
                status = await ingest_version(
                    db,
                    source_kind=DocumentSourceKind.DOCUMENT_VERSION,
                    version_id=vid,
                    embedder=active_embedder,
                    strategy=strategy,
                )
                results[strategy][status] += 1

        await db.commit()

    return results


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Backfill document_chunks for Northstar RAG.")
    parser.add_argument(
        "--strategy",
        choices=("structure_recursive", "fixed", "all"),
        default="structure_recursive",
        help="Chunking strategy to build ('all' builds both for evaluation).",
    )
    parser.add_argument(
        "--no-embed",
        action="store_true",
        help="Skip embeddings (keyword-only chunks).",
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = _parse_args()
    strats: tuple[ChunkStrategy, ...] = (
        ("structure_recursive", "fixed") if args.strategy == "all" else (args.strategy,)
    )
    summary = asyncio.run(ingest_all(strategies=strats, use_default_embedder=not args.no_embed))
    print(
        "Chunk ingestion backfill complete:",
        {strat: {k.value: v for k, v in cnt.items()} for strat, cnt in summary.items()},
    )
