from functools import lru_cache
from typing import Generator

from sqlalchemy import create_engine, inspect
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from backend.app.config import require_database_url, settings
from backend.app.errors import ApiError
from backend.app.schemas.errors import ErrorDetail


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


def require_database_tables(session: Session, *table_names: str) -> None:
    inspector = inspect(session.connection())
    missing = [
        table_name
        for table_name in table_names
        if not inspector.has_table(table_name, schema=settings.database_schema)
    ]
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
