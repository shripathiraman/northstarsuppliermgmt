from sqlalchemy import MetaData
from sqlalchemy.orm import DeclarativeBase

from backend.app.config import settings


class Base(DeclarativeBase):
    metadata = MetaData(schema=settings.database_schema)
