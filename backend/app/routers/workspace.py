"""Workspace summary route."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.repositories.contract_repository import get_workspace_summary
from app.schemas.contract import WorkspaceSummaryOut
from app.services.bucket_service import business_today

router = APIRouter(prefix="/workspace", tags=["Workspace"])


@router.get("/summary", response_model=WorkspaceSummaryOut)
def workspace_summary(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> WorkspaceSummaryOut:
    """Return Due soon, Awaiting me, and At risk tile counts for the signed-in user."""
    today = business_today()
    counts = get_workspace_summary(db, current_user, today)
    return WorkspaceSummaryOut(as_of=today, **counts)
