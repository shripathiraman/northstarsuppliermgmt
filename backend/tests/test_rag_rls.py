"""PostgreSQL Row-Level Security tests for document_chunks (CC-10 T3, AC-20.11..AC-20.16)."""

import uuid

import pytest
from sqlalchemy import and_, delete, or_, select, text
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.ext.asyncio import AsyncSession

from app.contracts.models import Contract, ContractVersion
from app.contracts.repository import visibility_predicate
from app.core.enums import DocumentSourceKind, DocumentType
from app.documents.models import Document, DocumentVersion
from app.documents.repository import document_visibility_predicate
from app.knowledge.ingest import ingest_version
from app.knowledge.models import DocumentChunk
from app.reviews.models import ReviewCycle, ReviewStep
from app.users.models import User


async def _ingest_all_in_session(db_session: AsyncSession) -> None:
    cv_ids = (await db_session.scalars(select(ContractVersion.id))).all()
    for vid in cv_ids:
        await ingest_version(
            db_session,
            source_kind=DocumentSourceKind.CONTRACT_VERSION,
            version_id=vid,
            embedder=None,
        )
    dv_ids = (await db_session.scalars(select(DocumentVersion.id))).all()
    for vid in dv_ids:
        await ingest_version(
            db_session,
            source_kind=DocumentSourceKind.DOCUMENT_VERSION,
            version_id=vid,
            embedder=None,
        )


async def _set_rls(db_session: AsyncSession, user_id: str | None, mode: str = "SCOPED") -> None:
    if user_id is None:
        await db_session.execute(
            text("SELECT set_config('app.user_id', '', true), set_config('app.visibility_mode', :m, true)"),
            {"m": mode},
        )
    else:
        await db_session.execute(
            text("SELECT set_config('app.user_id', :u, true), set_config('app.visibility_mode', :m, true)"),
            {"u": user_id, "m": mode},
        )


async def test_ac_20_11_rls_blocks_c7_for_meera_allows_for_admin(db_session: AsyncSession) -> None:
    await _ingest_all_in_session(db_session)
    meera = await db_session.scalar(select(User).where(User.email == "meera.iyer@northstar.test"))
    admin = await db_session.scalar(select(User).where(User.email == "admin@northstar.test"))
    c7 = await db_session.scalar(select(Contract).where(Contract.contract_ref == "NS-2026-0007"))
    assert meera is not None and admin is not None and c7 is not None

    c7_cv_ids = set(
        (
            await db_session.scalars(
                select(ContractVersion.id).where(ContractVersion.contract_id == c7.id)
            )
        ).all()
    )
    assert c7_cv_ids

    await _set_rls(db_session, str(meera.id))
    meera_rows = (await db_session.execute(text("SELECT contract_version_id FROM northstar.document_chunks"))).scalars().all()
    assert not (set(meera_rows) & c7_cv_ids)

    await _set_rls(db_session, str(admin.id))
    admin_rows = (await db_session.execute(text("SELECT contract_version_id FROM northstar.document_chunks"))).scalars().all()
    assert set(admin_rows) & c7_cv_ids


async def test_ac_20_12_unknown_or_unset_user_id_returns_zero_rows(
    db_session: AsyncSession,
) -> None:
    await _ingest_all_in_session(db_session)

    await _set_rls(db_session, None)
    assert (await db_session.execute(text("SELECT id FROM northstar.document_chunks"))).scalars().all() == []

    await _set_rls(db_session, str(uuid.uuid4()))
    assert (await db_session.execute(text("SELECT id FROM northstar.document_chunks"))).scalars().all() == []

    await _set_rls(db_session, "not-a-uuid")
    assert (await db_session.execute(text("SELECT id FROM northstar.document_chunks"))).scalars().all() == []


async def test_ac_20_13_rls_revocation_and_restoration_for_daniel(
    db_session: AsyncSession,
) -> None:
    await _ingest_all_in_session(db_session)
    daniel = await db_session.scalar(select(User).where(User.email == "daniel.weber@northstar.test"))
    c7 = await db_session.scalar(select(Contract).where(Contract.contract_ref == "NS-2026-0007"))
    assert daniel is not None and c7 is not None

    c7_cv_ids = set(
        (
            await db_session.scalars(
                select(ContractVersion.id).where(ContractVersion.contract_id == c7.id)
            )
        ).all()
    )
    cycle = await db_session.scalar(select(ReviewCycle).where(ReviewCycle.contract_id == c7.id))
    assert cycle is not None

    # Grant Daniel a review step on C7 -> he sees C7 chunks
    step = ReviewStep(
        cycle_id=cycle.id,
        sequence=99,
        role="SECURITY",
        reviewer_user_id=daniel.id,
        status="PENDING",
    )
    db_session.add(step)
    await db_session.flush()

    await _set_rls(db_session, str(daniel.id))
    before = set((await db_session.execute(text("SELECT contract_version_id FROM northstar.document_chunks"))).scalars().all())
    assert before & c7_cv_ids

    # Revoke Daniel's step -> his next query sees no C7 chunk
    await db_session.execute(delete(ReviewStep).where(ReviewStep.id == step.id))
    await db_session.flush()

    await _set_rls(db_session, str(daniel.id))
    after_revoke = set((await db_session.execute(text("SELECT contract_version_id FROM northstar.document_chunks"))).scalars().all())
    assert not (after_revoke & c7_cv_ids)

    # Restore Daniel's step -> he sees C7 chunks again
    db_session.add(
        ReviewStep(
            cycle_id=cycle.id,
            sequence=99,
            role="SECURITY",
            reviewer_user_id=daniel.id,
            status="PENDING",
        )
    )
    await db_session.flush()

    await _set_rls(db_session, str(daniel.id))
    after_restore = set((await db_session.execute(text("SELECT contract_version_id FROM northstar.document_chunks"))).scalars().all())
    assert after_restore & c7_cv_ids


async def test_ac_20_14_library_and_financial_statement_rls(db_session: AsyncSession) -> None:
    await _ingest_all_in_session(db_session)
    daniel = await db_session.scalar(select(User).where(User.email == "daniel.weber@northstar.test"))
    sofia = await db_session.scalar(select(User).where(User.email == "sofia.marques@northstar.test"))
    assert daniel is not None and sofia is not None

    matrix_doc = await db_session.scalar(
        select(Document).where(Document.title == "Delegation matrix 2026 (synthetic)")
    )
    fin_doc = await db_session.scalar(
        select(Document).where(Document.doc_type == DocumentType.FINANCIAL_STATEMENT)
    )
    assert matrix_doc is not None and fin_doc is not None

    matrix_dv_ids = set(
        (await db_session.scalars(select(DocumentVersion.id).where(DocumentVersion.document_id == matrix_doc.id))).all()
    )
    fin_dv_ids = set(
        (await db_session.scalars(select(DocumentVersion.id).where(DocumentVersion.document_id == fin_doc.id))).all()
    )

    await _set_rls(db_session, str(daniel.id))
    daniel_dvs = set((await db_session.execute(text("SELECT document_version_id FROM northstar.document_chunks"))).scalars().all())
    assert daniel_dvs & matrix_dv_ids
    assert not (daniel_dvs & fin_dv_ids)

    await _set_rls(db_session, str(sofia.id))
    sofia_dvs = set((await db_session.execute(text("SELECT document_version_id FROM northstar.document_chunks"))).scalars().all())
    assert sofia_dvs & matrix_dv_ids
    assert sofia_dvs & fin_dv_ids


async def test_ac_20_15_rls_parity_with_application_predicates(db_session: AsyncSession) -> None:
    await _ingest_all_in_session(db_session)
    users = (await db_session.scalars(select(User))).all()
    assert len(users) >= 8

    for user in users:
        await _set_rls(db_session, str(user.id))
        rls_ids = set(
            (await db_session.execute(text("SELECT id FROM northstar.document_chunks"))).scalars().all()
        )

        app_stmt = (
            select(DocumentChunk.id)
            .outerjoin(ContractVersion, DocumentChunk.contract_version_id == ContractVersion.id)
            .outerjoin(Contract, ContractVersion.contract_id == Contract.id)
            .outerjoin(DocumentVersion, DocumentChunk.document_version_id == DocumentVersion.id)
            .outerjoin(Document, DocumentVersion.document_id == Document.id)
            .where(
                or_(
                    and_(
                        DocumentChunk.source_kind == DocumentSourceKind.CONTRACT_VERSION,
                        visibility_predicate(user),
                    ),
                    and_(
                        DocumentChunk.source_kind == DocumentSourceKind.DOCUMENT_VERSION,
                        document_visibility_predicate(user),
                    ),
                )
            )
        )
        app_ids = set((await db_session.scalars(app_stmt)).all())
        assert rls_ids == app_ids, f"Parity mismatch for {user.email}: {rls_ids ^ app_ids}"


async def test_ac_20_16_northstar_app_cannot_disable_rls_or_alter_table(
    db_session: AsyncSession,
) -> None:
    with pytest.raises(ProgrammingError):
        await db_session.execute(
            text("ALTER TABLE northstar.document_chunks DISABLE ROW LEVEL SECURITY")
        )
