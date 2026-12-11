"""Dashboard routes (CC-12). Read-only portfolio overview."""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user
from app.contracts.buckets import business_today
from app.core.database import get_db
from app.dashboard.schemas import DashboardSummaryOut
from app.dashboard.service import get_dashboard_summary
from app.users.models import User

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@router.get("/summary", response_model=DashboardSummaryOut)
async def dashboard_summary(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DashboardSummaryOut:
    """Portfolio overview KPIs and Needs action list for the signed-in user's visible contracts."""
    return await get_dashboard_summary(db, current_user, business_today())
