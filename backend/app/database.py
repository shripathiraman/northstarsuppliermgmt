from functools import lru_cache
from typing import Generator

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from backend.app.config import require_database_url, settings


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    return create_engine(
        require_database_url(),
        connect_args=settings.database_connect_args,
        pool_pre_ping=True,
    )


def get_db_session() -> Generator[Session, None, None]:
    session = Session(get_engine())
    try:
        yield session
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
