"""Dashboard routes (CC-12). Read-only portfolio overview."""

from fastapi import APIRouter

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])
