"""Idempotent chunking + embedding ingestion service for extracted versions (CC-10)."""

import logging
import uuid

from sqlalchemy import delete, insert, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.contracts.models import ContractVersion
from app.core.enums import DocumentSourceKind, IngestStatus
from app.documents.models import DocumentText, DocumentVersion
from app.knowledge.chunk import ChunkStrategy, chunk_segments
from app.knowledge.embed import Embedder
from app.knowledge.models import DocumentChunk

logger = logging.getLogger(__name__)


async def ingest_version(
    db: AsyncSession,
    *,
    source_kind: DocumentSourceKind,
    version_id: uuid.UUID,
    embedder: Embedder | None,
    strategy: ChunkStrategy = "structure_recursive",
) -> IngestStatus:
    """Chunk and embed DocumentText rows for a single version (idempotent per strategy)."""
    if source_kind == DocumentSourceKind.CONTRACT_VERSION:
        version_row = await db.scalar(
            select(ContractVersion).where(ContractVersion.id == version_id)
        )
        fk_col_text = DocumentText.contract_version_id
        fk_col_chunk = DocumentChunk.contract_version_id
    else:
        version_row = await db.scalar(
            select(DocumentVersion).where(DocumentVersion.id == version_id)
        )
        fk_col_text = DocumentText.document_version_id
        fk_col_chunk = DocumentChunk.document_version_id

    if version_row is None:
        logger.warning("Skipping ingest: missing version %s (%s)", version_id, source_kind.value)
        return IngestStatus.SKIPPED

    try:
        await db.execute(
            delete(DocumentChunk).where(
                DocumentChunk.source_kind == source_kind,
                fk_col_chunk == version_id,
                DocumentChunk.chunk_strategy == strategy,
            )
        )

        segments = list(
            (
                await db.scalars(
                    select(DocumentText)
                    .where(
                        DocumentText.source_kind == source_kind,
                        fk_col_text == version_id,
                    )
                    .order_by(DocumentText.page_no.asc().nulls_last(), DocumentText.id.asc())
                )
            ).all()
        )
        chunks = chunk_segments(segments, strategy=strategy)
        if not chunks:
            version_row.ingest_status = IngestStatus.SKIPPED
            version_row.ingest_error = None
            await db.flush()
            return IngestStatus.SKIPPED

        vectors: list[list[float]] | None = None
        model_name: str | None = None
        if embedder is not None:
            vectors = embedder.passage_embed([c.text for c in chunks])
            model_name = embedder.model_name

        rows_to_insert = [
            {
                "document_text_id": chunk.document_text_id,
                "source_kind": chunk.source_kind,
                "contract_version_id": chunk.contract_version_id,
                "document_version_id": chunk.document_version_id,
                "chunk_strategy": chunk.chunk_strategy,
                "chunk_index": chunk.chunk_index,
                "page_no": chunk.page_no,
                "section": chunk.section,
                "text": chunk.text,
                "embedding": vectors[idx] if vectors is not None else None,
                "embedding_model": model_name,
            }
            for idx, chunk in enumerate(chunks)
        ]
        await db.execute(insert(DocumentChunk).values(rows_to_insert))

        version_row.ingest_status = IngestStatus.INDEXED
        version_row.ingest_error = None
        await db.flush()
        return IngestStatus.INDEXED
    except Exception as exc:
        err_msg = str(exc)[:500] or exc.__class__.__name__
        logger.exception("Chunk ingestion failed for %s %s", source_kind.value, version_id)
        version_row.ingest_status = IngestStatus.FAILED
        version_row.ingest_error = err_msg
        await db.flush()
        return IngestStatus.FAILED
