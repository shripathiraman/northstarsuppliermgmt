"""Async SQLAlchemy engine, declarative base, and session dependency."""

from collections.abc import AsyncGenerator

from sqlalchemy import MetaData
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.core.config import get_core_settings

NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    """Base ORM class for all Northstar tables."""

    metadata = MetaData(schema="northstar", naming_convention=NAMING_CONVENTION)


settings = get_core_settings()

engine = create_async_engine(
    settings.database_url,
    pool_pre_ping=True,
    connect_args={"options": f"-csearch_path={settings.db_schema},public"},
)

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
    expire_on_commit=False,
    class_=AsyncSession,
)


async def get_db() -> AsyncGenerator[AsyncSession]:
    """Yield an async database session and ensure it closes after the request."""
    async with AsyncSessionLocal() as db:
        yield db


def escape_like(term: str) -> str:
    """Escape SQL LIKE wildcards so user search terms are treated literally."""
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
