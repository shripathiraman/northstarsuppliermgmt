"""FastAPI dependencies for the documents domain."""

import uuid

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user
from app.core.database import get_db
from app.documents.models import Document
from app.documents.repository import require_visible_document
from app.users.models import User


async def valid_visible_document(
    document_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Document:
    """Resolve a visible document by ID or record PERMISSION_DENIED and raise 404."""
    return await require_visible_document(
        db,
        current_user,
        document_id,
        path=request.url.path,
        method=request.method,
    )
