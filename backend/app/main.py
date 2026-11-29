from fastapi import FastAPI

from backend.app.config import settings
from backend.app.errors import register_exception_handlers
from backend.app.routers import api_router, health_router, public_router

app_configs: dict[str, object] = {
    "title": "Northstar Contract Workspace API",
    "version": "1.0.0",
}
if settings.environment == "production":
    app_configs.update(
        openapi_url=None,
        docs_url=None,
        redoc_url=None,
    )

app = FastAPI(**app_configs)

register_exception_handlers(app)
app.include_router(health_router)
app.include_router(public_router)
app.include_router(api_router)
