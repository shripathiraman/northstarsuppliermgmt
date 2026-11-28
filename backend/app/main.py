from fastapi import FastAPI

from backend.app.errors import register_exception_handlers
from backend.app.routers import api_router, health_router, public_router

app = FastAPI(
    title="Northstar Contract Workspace API",
    version="1.0.0",
)

register_exception_handlers(app)
app.include_router(health_router)
app.include_router(public_router)
app.include_router(api_router)
