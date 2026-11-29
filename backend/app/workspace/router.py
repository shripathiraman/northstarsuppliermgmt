"""Workspace summary route."""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user
from app.contracts.buckets import business_today
from app.contracts.repository import get_workspace_summary
from app.contracts.schemas import WorkspaceSummaryOut
from app.core.database import get_db
from app.users.models import User

router = APIRouter(prefix="/workspace", tags=["Workspace"])


@router.get("/summary", response_model=WorkspaceSummaryOut)
async def workspace_summary(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> WorkspaceSummaryOut:
    """Return Due soon, Awaiting me, and At risk tile counts for the signed-in user."""
    today = business_today()
    counts = await get_workspace_summary(db, current_user, today)
    return WorkspaceSummaryOut(as_of=today, **counts)
