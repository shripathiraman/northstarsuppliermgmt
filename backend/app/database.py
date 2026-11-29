from collections.abc import AsyncIterator
from functools import lru_cache

from sqlalchemy import inspect
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import Session as SyncSession

from backend.app.config import require_database_url, settings
from backend.app.errors import ApiError
from backend.app.schemas.errors import ErrorDetail


@lru_cache(maxsize=1)
def get_engine() -> AsyncEngine:
    return create_async_engine(
        require_database_url(),
        connect_args=settings.database_connect_args,
        pool_pre_ping=True,
    )


@lru_cache(maxsize=1)
def get_sessionmaker() -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(get_engine(), expire_on_commit=False)


async def get_db_session() -> AsyncIterator[AsyncSession]:
    session = get_sessionmaker()()
    try:
        yield session
    except Exception:
        await session.rollback()
        raise
    finally:
        await session.close()


async def require_database_tables(
    session: AsyncSession,
    *table_names: str,
) -> None:
    def find_missing_tables(sync_session: SyncSession) -> list[str]:
        inspector = inspect(sync_session.connection())
        return [
            table_name
            for table_name in table_names
            if not inspector.has_table(table_name, schema=settings.database_schema)
        ]

    missing = await session.run_sync(find_missing_tables)
    if missing:
        raise ApiError(
            503,
            "DATABASE_SCHEMA_INCOMPLETE",
            "Required workspace database tables have not been created.",
            [
                ErrorDetail(
                    field="database_schema",
                    issue=f'Missing table "{settings.database_schema}"."{table_name}".',
                )
                for table_name in missing
            ],
        )
