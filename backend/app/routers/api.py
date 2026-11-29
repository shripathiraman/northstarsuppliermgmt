from fastapi import APIRouter, Depends

from backend.app.auth.dependencies import get_current_user
from backend.app.routers.auth import (
    protected_router,
    users_router,
)
from backend.app.routers.auth import (
    public_router as public_auth_router,
)
from backend.app.routers.contracts import router as contracts_router
from backend.app.routers.suppliers import router as suppliers_router
from backend.app.routers.workspace import router as workspace_router

public_router = APIRouter(prefix="/api/v1")
router = APIRouter(
    prefix="/api/v1",
    dependencies=[Depends(get_current_user)],
)

public_router.include_router(public_auth_router)
router.include_router(protected_router)
router.include_router(users_router)
router.include_router(suppliers_router)
router.include_router(contracts_router)
router.include_router(workspace_router)
