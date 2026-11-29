"""Core application and database configuration."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent.parent


class CoreSettings(BaseSettings):
    """Core runtime and database settings."""

    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Northstar Contract Management – MVP1 API"
    app_version: str = "1.0.0"
    api_v1_prefix: str = "/api/v1"

    # Database (configured via backend/.env or environment variables)
    admin_database_url: str
    database_url: str
    northstar_app_password: str = ""
    db_schema: str = "northstar"
    seed_user_password: str = ""


@lru_cache
def get_core_settings() -> CoreSettings:
    """Return cached core settings instance."""
    return CoreSettings()
