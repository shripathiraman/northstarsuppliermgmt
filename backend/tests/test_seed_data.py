import hashlib
import tempfile
import unittest
from collections import Counter
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker

from backend.app.auth.passwords import verify_password
from backend.app.database import get_engine
from backend.app.models.approval import ContractApproval
from backend.app.models.audit_event import AuditEvent
from backend.app.models.contract import Contract
from backend.app.models.supplier import Supplier
from backend.app.models.user import User
from backend.app.models.version import ContractVersion
from backend.app.routers.workspace import workspace_summary
from backend.app.services.bucket_service import calculate_bucket
from backend.app.services.document_storage import LocalDocumentStorage
from backend.seed import (
    SEED_CONTRACTS,
    SEED_SUPPLIERS,
    SEED_USERS,
    seed_demo_data,
)


class DemoSeedTests(unittest.IsolatedAsyncioTestCase):
    def test_seed_contracts_match_documented_bucket_distribution(self) -> None:
        as_of = date(2026, 11, 28)
        buckets = Counter(
            calculate_bucket(
                SimpleNamespace(
                    status=contract.status,
                    expiry_date=contract.expiry_date,
                    notice_deadline=(
                        contract.expiry_date - timedelta(days=contract.notice_period_days)
                    ),
                ),
                as_of,
            )
            for contract in SEED_CONTRACTS
        )

        self.assertEqual(buckets["DUE_SOON"], 3)
        self.assertEqual(buckets["AT_RISK"], 1)
        self.assertEqual(buckets["EXPIRED"], 1)
        self.assertEqual(buckets[None], 1)

    async def test_seed_is_repeatable_and_matches_fixture_sizes(self) -> None:
        session_maker = async_sessionmaker(get_engine(), expire_on_commit=False)
        with tempfile.TemporaryDirectory() as directory:
            storage = LocalDocumentStorage(Path(directory))
            async with session_maker() as session:
                try:
                    first = await seed_demo_data(
                        session,
                        "test-demo-seed-password",
                        storage,
                    )
                    second = await seed_demo_data(
                        session,
                        "test-demo-seed-password",
                        storage,
                    )

                    self.assertEqual(first, second)
                    self.assertEqual(
                        (
                            first.users,
                            first.suppliers,
                            first.contracts,
                            first.approvals,
                            first.versions,
                        ),
                        (8, 6, 6, 11, 8),
                    )
                    self.assertEqual(len(SEED_USERS), 8)
                    self.assertEqual(len(SEED_SUPPLIERS), 6)
                    self.assertEqual(len(SEED_CONTRACTS), 6)
                    self.assertEqual(
                        await session.scalar(
                            select(func.count())
                            .select_from(User)
                            .where(User.email.in_([user.email for user in SEED_USERS]))
                        ),
                        8,
                    )
                    self.assertEqual(
                        await session.scalar(
                            select(func.count())
                            .select_from(Supplier)
                            .where(
                                Supplier.supplier_code.in_(
                                    [supplier.code for supplier in SEED_SUPPLIERS]
                                )
                            )
                        ),
                        6,
                    )
                    contracts = await session.scalars(
                        select(Contract).where(
                            Contract.contract_ref.in_(
                                [contract.reference for contract in SEED_CONTRACTS]
                            )
                        )
                    )
                    contracts = contracts.all()
                    self.assertEqual(len(contracts), 6)
                    contract_ids = [contract.id for contract in contracts]
                    meera = await session.scalar(
                        select(User).where(User.email == "meera.iyer@northstar.test")
                    )
                    self.assertIsNotNone(meera)
                    self.assertTrue(
                        verify_password(
                            "test-demo-seed-password",
                            meera.password_hash,
                        )
                    )
                    with (
                        patch(
                            "backend.app.routers.workspace.business_today",
                            return_value=date(2026, 11, 28),
                        ),
                        patch(
                            "backend.app.routers.workspace.require_database_tables",
                        ),
                    ):
                        summary = await workspace_summary(session, meera)
                    self.assertEqual(
                        (summary.due_soon, summary.awaiting_me, summary.at_risk),
                        (3, 2, 1),
                    )
                    self.assertEqual(
                        await session.scalar(
                            select(func.count())
                            .select_from(ContractApproval)
                            .where(ContractApproval.contract_id.in_(contract_ids))
                        ),
                        11,
                    )
                    versions = await session.scalars(
                        select(ContractVersion).where(ContractVersion.contract_id.in_(contract_ids))
                    )
                    versions = versions.all()
                    self.assertEqual(len(versions), 8)
                    c1_id = next(
                        contract.id
                        for contract in contracts
                        if contract.contract_ref == "NS-2026-0001"
                    )
                    c1_versions = sorted(
                        (version for version in versions if version.contract_id == c1_id),
                        key=lambda version: version.version_no,
                    )
                    self.assertEqual(
                        [(version.version_no, version.version_status) for version in c1_versions],
                        [
                            (1, "SUPERSEDED"),
                            (2, "SUPERSEDED"),
                            (3, "APPROVED"),
                        ],
                    )
                    self.assertEqual(
                        await session.scalar(
                            select(func.count())
                            .select_from(AuditEvent)
                            .where(
                                AuditEvent.entity_id.in_([version.id for version in versions]),
                                AuditEvent.action == "VERSION_UPLOADED",
                            )
                        ),
                        8,
                    )
                    for version in versions:
                        file_path = storage.resolve_key(version.storage_key)
                        content = file_path.read_bytes()
                        self.assertEqual(version.size_bytes, len(content))
                        self.assertEqual(
                            version.sha256,
                            hashlib.sha256(content).hexdigest(),
                        )
                finally:
                    await session.rollback()

    async def test_seed_rejects_missing_or_oversized_passwords(self) -> None:
        session_maker = async_sessionmaker(get_engine(), expire_on_commit=False)
        async with session_maker() as session:
            with self.assertRaisesRegex(ValueError, "at least 12"):
                await seed_demo_data(session, "short")
            with self.assertRaisesRegex(ValueError, "72 UTF-8 bytes"):
                await seed_demo_data(session, "x" * 73)


if __name__ == "__main__":
    unittest.main()
