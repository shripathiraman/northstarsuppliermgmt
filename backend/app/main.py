"""FastAPI application entrypoint."""

import asyncio
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.assistant.router import router as assistant_router
from app.auth.config import get_auth_settings
from app.auth.router import router as auth_router
from app.contracts.config import get_contract_settings
from app.contracts.router import router as contracts_router
from app.contracts.versions_router import router as versions_router
from app.core.audit import AuditClientMiddleware
from app.core.config import get_core_settings
from app.core.database import AsyncSessionLocal
from app.core.exceptions import register_exception_handlers
from app.core.health import router as health_router
from app.core.observability import RequestIdMiddleware, configure_logging
from app.core.openapi_errors import declare_error_responses
from app.core.security_headers import SecurityHeadersMiddleware
from app.core.startup import ConfigError, validate_runtime_settings
from app.dashboard.router import router as dashboard_router
from app.documents.router import router as documents_router
from app.jobs.config import get_scheduler_settings
from app.jobs.scheduler import scheduler_loop
from app.knowledge.router import router as knowledge_router
from app.notifications.router import email_log_router
from app.notifications.router import router as notifications_router
from app.reviews.router import router as reviews_router
from app.suppliers.erp_router import router as erp_router
from app.suppliers.router import router as suppliers_router
from app.users.router import router as admin_users_router
from app.workspace.router import router as workspace_router

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Start the daily scheduler when SCHEDULER_ENABLED is true (CC-14 D5)."""
    scheduler_settings = get_scheduler_settings()
    task: asyncio.Task[None] | None = None
    if scheduler_settings.scheduler_enabled:
        task = asyncio.create_task(
            scheduler_loop(
                AsyncSessionLocal,
                scheduler_settings,
                get_contract_settings().business_timezone,
            ),
            name="northstar-daily-scheduler",
        )
    try:
        yield
    finally:
        if task is not None:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task


def create_app() -> FastAPI:
    """Build and configure the FastAPI application."""
    settings = get_core_settings()
    configure_logging(settings.log_level, settings.log_format)
    validate_runtime_settings(settings, jwt_secret_key=get_auth_settings().jwt_secret_key)
    scheduler_settings = get_scheduler_settings()
    if scheduler_settings.scheduler_enabled and not scheduler_settings.scheduler_actor_email.strip():
        raise ConfigError("SCHEDULER_ACTOR_EMAIL is required when SCHEDULER_ENABLED is true.")
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )

    app.add_middleware(AuditClientMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["ETag", "Idempotency-Replayed", "X-Request-ID", "Retry-After"],
    )
    app.add_middleware(SecurityHeadersMiddleware, hsts=settings.app_env == "production")
    # Added last = outermost of our middleware, so every response (incl. CORS preflight) gets an id.
    app.add_middleware(RequestIdMiddleware)

    register_exception_handlers(app)

    app.include_router(health_router)
    prefix = settings.api_v1_prefix
    app.include_router(auth_router, prefix=prefix)
    app.include_router(admin_users_router, prefix=prefix)
    app.include_router(workspace_router, prefix=prefix)
    app.include_router(dashboard_router, prefix=prefix)
    app.include_router(suppliers_router, prefix=prefix)
    app.include_router(erp_router, prefix=prefix)
    app.include_router(contracts_router, prefix=prefix)
    app.include_router(versions_router, prefix=prefix)
    app.include_router(reviews_router, prefix=prefix)
    app.include_router(notifications_router, prefix=prefix)
    app.include_router(email_log_router, prefix=prefix)
    app.include_router(documents_router, prefix=prefix)
    app.include_router(knowledge_router, prefix=prefix)
    app.include_router(assistant_router, prefix=prefix)
    declare_error_responses(app)

    return app


app = create_app()
