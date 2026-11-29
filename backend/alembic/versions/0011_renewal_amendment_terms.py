"""Add amendment/resubmit fields to renewal_cases.

Revision ID: 0011_renewal_amendment_terms
Revises: 0010_renewal_cases_reviews
Create Date: 2026-11-29
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0011_renewal_amendment_terms"
down_revision: str | Sequence[str] | None = "0010_renewal_cases_reviews"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "northstar"


def upgrade() -> None:
    op.add_column("renewal_cases", sa.Column("resubmit_note", sa.Text(), nullable=True), schema=SCHEMA)
    op.add_column("renewal_cases", sa.Column("proposed_value", sa.Numeric(14, 2), nullable=True), schema=SCHEMA)
    op.add_column("renewal_cases", sa.Column("proposed_currency", sa.String(3), nullable=True), schema=SCHEMA)
    op.add_column("renewal_cases", sa.Column("proposed_expiry_date", sa.Date(), nullable=True), schema=SCHEMA)
    op.add_column("renewal_cases", sa.Column("proposed_notice_period_days", sa.Integer(), nullable=True), schema=SCHEMA)
    op.add_column("renewal_cases", sa.Column("returned_at_version_no", sa.Integer(), nullable=True), schema=SCHEMA)


def downgrade() -> None:
    op.drop_column("renewal_cases", "returned_at_version_no", schema=SCHEMA)
    op.drop_column("renewal_cases", "proposed_notice_period_days", schema=SCHEMA)
    op.drop_column("renewal_cases", "proposed_expiry_date", schema=SCHEMA)
    op.drop_column("renewal_cases", "proposed_currency", schema=SCHEMA)
    op.drop_column("renewal_cases", "proposed_value", schema=SCHEMA)
    op.drop_column("renewal_cases", "resubmit_note", schema=SCHEMA)
