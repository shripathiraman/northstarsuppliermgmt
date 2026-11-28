"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Runtime settings for Northstar MVP1 backend."""

    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Northstar Contract Management – MVP1 API"
    app_version: str = "1.0.0"
    api_v1_prefix: str = "/api/v1"

    # Database
    admin_database_url: str = "postgresql+psycopg://fde:fde123@localhost:5433/postgres"
    database_url: str = "postgresql+psycopg://northstar_app:northstar_app_dev@localhost:5433/postgres"
    northstar_app_password: str = "northstar_app_dev"
    db_schema: str = "northstar"

    # Security & Auth
    visibility_mode: Literal["ALL", "SCOPED"] = "ALL"
    jwt_secret_key: str = "northstar-mvp1-dev-secret-change-in-prod-32bytes"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 15

    # Business & Storage
    business_timezone: str = "Europe/Luxembourg"
    storage_path: str = "./storage"
    max_upload_bytes: int = 20 * 1024 * 1024

    @property
    def jwt_expire_seconds(self) -> int:
        return self.jwt_expire_minutes * 60

    @property
    def resolved_storage_path(self) -> Path:
        path = Path(self.storage_path)
        if not path.is_absolute():
            return (BACKEND_DIR / path).resolve()
        return path


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
