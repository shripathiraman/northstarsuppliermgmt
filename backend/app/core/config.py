"""Core application and database configuration."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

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

    # Runtime (CC-14)
    app_env: Literal["development", "test", "production"] = "development"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    log_level: str = "INFO"
    log_format: Literal["text", "json"] = "text"

    @property
    def cors_origin_list(self) -> list[str]:
        """CORS_ORIGINS as a list (comma-separated, blanks ignored)."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_core_settings() -> CoreSettings:
    """Return cached core settings instance."""
    return CoreSettings()
