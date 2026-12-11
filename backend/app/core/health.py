"""Liveness and readiness probes (CC-14 D7). No authentication."""

import asyncio
import logging

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db

READY_TIMEOUT_SECONDS = 2.0

logger = logging.getLogger(__name__)
router = APIRouter(tags=["Health"])


@router.get("/health")
async def health() -> dict[str, str]:
    """Liveness: the process is up. Does not touch the database."""
    return {"status": "ok"}


@router.get("/health/ready", responses={503: {"description": "Database unavailable"}})
async def health_ready(db: AsyncSession = Depends(get_db)) -> JSONResponse:
    """Readiness: the database answers `SELECT 1` within 2 seconds."""
    try:
        await asyncio.wait_for(db.execute(text("SELECT 1")), timeout=READY_TIMEOUT_SECONDS)
    except (SQLAlchemyError, OSError, TimeoutError):
        logger.warning("Readiness check failed: database unavailable", exc_info=True)
        return JSONResponse(status_code=503, content={"status": "unavailable"})
    return JSONResponse(status_code=200, content={"status": "ready"})
