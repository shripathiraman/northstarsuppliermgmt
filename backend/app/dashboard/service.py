"""Dashboard service (CC-12): composes visibility-safe repository aggregates."""

from datetime import date

from sqlalchemy.ext.asyncio import AsyncSession

from app.contracts.repository import (
    get_dashboard_counts,
    get_live_value_by_currency,
    get_workspace_summary,
    list_needs_action,
)
from app.dashboard.schemas import DashboardKpisOut, DashboardSummaryOut, NeedsActionItemOut
from app.users.models import User

NEEDS_ACTION_LIMIT = 8


async def get_dashboard_summary(db: AsyncSession, user: User, today: date) -> DashboardSummaryOut:
    """Build the Portfolio overview for `user` as of `today`.

    At risk and Awaiting me come from the Workspace tile query so the numbers always agree.
    Read-only: no audit event (CC-12 D6).
    """
    tiles = await get_workspace_summary(db, user, today)
    counts = await get_dashboard_counts(db, user, today)
    live_value = await get_live_value_by_currency(db, user, today)
    items, total = await list_needs_action(db, user, today, NEEDS_ACTION_LIMIT)

    return DashboardSummaryOut(
        as_of=today,
        kpis=DashboardKpisOut(
            live_value=live_value,
            at_risk=tiles["at_risk"],
            awaiting_me=tiles["awaiting_me"],
            **counts,
        ),
        needs_action=[NeedsActionItemOut.model_validate(item) for item in items],
        needs_action_total=total,
    )
