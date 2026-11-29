import os
import re
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")


@dataclass(frozen=True)
class Settings:
    database_url: str
    database_schema: str
    jwt_secret_key: str
    jwt_access_token_expire_minutes: int
    visibility_mode: str
    business_timezone: str
    document_storage_path: Path

    @property
    def database_connect_args(self) -> dict[str, str]:
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", self.database_schema):
            raise ValueError("DATABASE_SCHEMA must be a valid PostgreSQL identifier")
        return {"options": f'-csearch_path="{self.database_schema}"'}


def load_settings() -> Settings:
    visibility_mode = os.getenv("VISIBILITY_MODE", "ALL").upper()
    if visibility_mode not in {"ALL", "SCOPED"}:
        raise ValueError("VISIBILITY_MODE must be ALL or SCOPED")

    token_expiry = int(os.getenv("JWT_ACCESS_TOKEN_EXPIRE_MINUTES", "60"))
    if token_expiry <= 0:
        raise ValueError("JWT_ACCESS_TOKEN_EXPIRE_MINUTES must be positive")

    document_storage_path = Path(os.getenv("DOCUMENT_STORAGE_PATH", "storage"))
    if not document_storage_path.is_absolute():
        document_storage_path = PROJECT_ROOT / document_storage_path

    return Settings(
        database_url=os.getenv("DATABASE_URL", ""),
        database_schema=os.getenv("DATABASE_SCHEMA", "NorthStar"),
        jwt_secret_key=os.getenv("JWT_SECRET_KEY", ""),
        jwt_access_token_expire_minutes=token_expiry,
        visibility_mode=visibility_mode,
        business_timezone=os.getenv("BUSINESS_TIMEZONE", "Europe/Luxembourg"),
        document_storage_path=document_storage_path.resolve(),
    )


def require_database_url() -> str:
    if not settings.database_url:
        raise RuntimeError("DATABASE_URL must be configured in the project-root .env file")
    return settings.database_url


def require_jwt_secret_key() -> str:
    if not settings.jwt_secret_key:
        raise RuntimeError("JWT_SECRET_KEY must be configured in the project-root .env file")
    return settings.jwt_secret_key


settings = load_settings()
