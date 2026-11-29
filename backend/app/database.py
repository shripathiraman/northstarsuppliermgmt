from collections.abc import AsyncIterator
from functools import lru_cache

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from backend.app.config import require_database_url, settings


@lru_cache(maxsize=1)
def get_engine() -> AsyncEngine:
    return create_async_engine(
        require_database_url(),
        connect_args=settings.database_connect_args,
        pool_pre_ping=True,
    )


async def get_db_session() -> AsyncIterator[AsyncSession]:
    session_maker = async_sessionmaker(get_engine(), expire_on_commit=False)
    session = session_maker()
    try:
        yield session
    except Exception:
        await session.rollback()
        raise
    finally:
        await session.close()
