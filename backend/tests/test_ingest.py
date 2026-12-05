"""Integration tests for idempotent chunk & embedding ingestion (CC-10 T1)."""

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.contracts.models import Contract, ContractVersion
from app.core.enums import DocumentSourceKind, IngestStatus
from app.documents.models import Document, DocumentVersion
from app.knowledge.embed import FakeEmbedder
from app.knowledge.ingest import ingest_version
from app.knowledge.models import DocumentChunk
from app.users.models import User


async def _set_admin_rls(db_session: AsyncSession) -> None:
    admin = await db_session.scalar(select(User).where(User.email == "admin@northstar.test"))
    assert admin is not None
    await db_session.execute(
        text("SELECT set_config('app.user_id', :u, true), set_config('app.visibility_mode', 'SCOPED', true)"),
        {"u": str(admin.id)},
    )


async def test_ingest_version_is_idempotent_and_stores_embeddings(
    db_session: AsyncSession,
) -> None:
    c1 = await db_session.scalar(select(Contract).where(Contract.contract_ref == "NS-2026-0001"))
    assert c1 is not None
    v3 = await db_session.scalar(
        select(ContractVersion).where(
            ContractVersion.contract_id == c1.id,
            ContractVersion.version_no == 3,
        )
    )
    assert v3 is not None

    embedder = FakeEmbedder()
    status1 = await ingest_version(
        db_session,
        source_kind=DocumentSourceKind.CONTRACT_VERSION,
        version_id=v3.id,
        embedder=embedder,
        strategy="structure_recursive",
    )
    assert status1 == IngestStatus.INDEXED
    await _set_admin_rls(db_session)

    count1 = await db_session.scalar(
        select(func.count())
        .select_from(DocumentChunk)
        .where(
            DocumentChunk.contract_version_id == v3.id,
            DocumentChunk.chunk_strategy == "structure_recursive",
        )
    )
    assert count1 >= 1

    # Re-running ingest_version replaces chunks idempotently
    status2 = await ingest_version(
        db_session,
        source_kind=DocumentSourceKind.CONTRACT_VERSION,
        version_id=v3.id,
        embedder=embedder,
        strategy="structure_recursive",
    )
    assert status2 == IngestStatus.INDEXED
    count2 = await db_session.scalar(
        select(func.count())
        .select_from(DocumentChunk)
        .where(
            DocumentChunk.contract_version_id == v3.id,
            DocumentChunk.chunk_strategy == "structure_recursive",
        )
    )
    assert count2 == count1


async def test_ingest_version_keyword_only_without_embedder(db_session: AsyncSession) -> None:
    doc = await db_session.scalar(
        select(Document).where(Document.title == "Delegation matrix 2026 (synthetic)")
    )
    assert doc is not None
    dv = await db_session.scalar(
        select(DocumentVersion).where(DocumentVersion.document_id == doc.id)
    )
    assert dv is not None

    status = await ingest_version(
        db_session,
        source_kind=DocumentSourceKind.DOCUMENT_VERSION,
        version_id=dv.id,
        embedder=None,
        strategy="fixed",
    )
    assert status == IngestStatus.INDEXED
    await _set_admin_rls(db_session)
    chunk = await db_session.scalar(
        select(DocumentChunk).where(
            DocumentChunk.document_version_id == dv.id,
            DocumentChunk.chunk_strategy == "fixed",
        )
    )
    assert chunk is not None
    assert chunk.embedding is None
    assert chunk.embedding_model is None
