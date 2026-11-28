"""FastAPI application entrypoint."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.errors import register_exception_handlers
from app.routers import admin_users, approvers, auth, contracts, suppliers, versions, workspace


def create_app() -> FastAPI:
    """Build and configure the FastAPI application."""
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        docs_url="/docs",
        redoc_url="/redoc",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["ETag", "Idempotency-Replayed"],
    )

    register_exception_handlers(app)

    @app.get("/health", tags=["Health"])
    def health() -> dict[str, str]:
        return {"status": "ok"}

    prefix = settings.api_v1_prefix
    app.include_router(auth.router, prefix=prefix)
    app.include_router(admin_users.router, prefix=prefix)
    app.include_router(workspace.router, prefix=prefix)
    app.include_router(suppliers.router, prefix=prefix)
    app.include_router(contracts.router, prefix=prefix)
    app.include_router(versions.router, prefix=prefix)
    app.include_router(approvers.router, prefix=prefix)

    return app


app = create_app()
