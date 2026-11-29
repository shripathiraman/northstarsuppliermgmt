from backend.app.routers.api import public_router
from backend.app.routers.api import router as api_router
from backend.app.routers.health import router as health_router

__all__ = ["api_router", "health_router", "public_router"]
