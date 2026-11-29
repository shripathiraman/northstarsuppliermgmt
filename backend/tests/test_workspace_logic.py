import unittest
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.dialects import postgresql

from backend.app.auth.visibility import visible_contracts
from backend.app.models.contract import Contract
from backend.app.models.user import User
from backend.app.schemas.workspace import ApprovalListRequest
from backend.app.services import bucket_service
from backend.app.services.bucket_service import (
    bucket_expression,
    business_today,
    calculate_bucket,
)
from backend.app.services.workspace_service import awaiting_me_expression


class WorkspaceLogicTests(unittest.TestCase):
    def test_timezone_aware_business_date_uses_luxembourg_calendar(self) -> None:
        class FixedDateTime:
            @staticmethod
            def now(tz=None):
                return datetime(2026, 11, 28, 23, 30, tzinfo=timezone.utc).astimezone(tz)

        with patch.object(bucket_service, "datetime", FixedDateTime):
            self.assertEqual(business_today(), date(2026, 11, 29))

    def test_bucket_boundaries_and_expired_contracts(self) -> None:
        as_of = date(2026, 11, 28)

        def contract(days_to_notice: int, expiry: date | None = None, status: str = "ACTIVE"):
            return SimpleNamespace(
                status=status,
                expiry_date=expiry or as_of + timedelta(days=120),
                notice_deadline=as_of + timedelta(days=days_to_notice),
            )

        self.assertEqual(calculate_bucket(contract(30), as_of), "AT_RISK")
        self.assertEqual(calculate_bucket(contract(31), as_of), "DUE_SOON")
        self.assertEqual(calculate_bucket(contract(90), as_of), "DUE_SOON")
        self.assertIsNone(calculate_bucket(contract(91), as_of))
        self.assertEqual(calculate_bucket(contract(-5), as_of), "AT_RISK")
        self.assertEqual(
            calculate_bucket(contract(10, expiry=as_of - timedelta(days=1)), as_of),
            "EXPIRED",
        )
        self.assertEqual(calculate_bucket(contract(10, status="TERMINATED"), as_of), "EXPIRED")

    def test_sql_bucket_and_awaiting_expressions_compile_for_postgres(self) -> None:
        as_of = date(2026, 11, 28)
        bucket_sql = str(
            select(bucket_expression(as_of)).compile(
                dialect=postgresql.dialect(),
                compile_kwargs={"literal_binds": True},
            )
        )
        awaiting_sql = str(
            select(awaiting_me_expression(uuid4())).compile(
                dialect=postgresql.dialect(),
                compile_kwargs={"literal_binds": True},
            )
        )

        self.assertIn("AT_RISK", bucket_sql)
        self.assertIn("DUE_SOON", bucket_sql)
        self.assertIn("contract_approvals", awaiting_sql)
        self.assertIn("IN_REVIEW", awaiting_sql)

    def test_scoped_visibility_uses_owner_next_action_and_approvals(self) -> None:
        user = User(
            id=uuid4(),
            email="reviewer@northstar.test",
            full_name="Reviewer",
            role="LEGAL",
            active=True,
        )
        scoped_settings = SimpleNamespace(
            visibility_mode="SCOPED",
            database_schema="NorthStar",
        )
        with patch("backend.app.auth.visibility.settings", scoped_settings):
            statement = select(Contract.id).where(
                visible_contracts(user, Contract.__table__)
            )
        compiled = str(
            statement.compile(
                dialect=postgresql.dialect(),
                compile_kwargs={"literal_binds": True},
            )
        )

        self.assertIn("owner_user_id", compiled)
        self.assertIn("next_action_owner_id", compiled)
        self.assertIn("contract_approvals", compiled)

    def test_approver_input_rejects_unknown_fields_and_accepts_empty_replacement(self) -> None:
        self.assertEqual(ApprovalListRequest(approvers=[]).approvers, [])
        with self.assertRaises(ValueError):
            ApprovalListRequest.model_validate(
                {"approvers": [], "unexpected": True}
            )


if __name__ == "__main__":
    unittest.main()
