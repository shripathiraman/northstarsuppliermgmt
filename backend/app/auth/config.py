"""Authentication and authorization configuration."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent.parent


class AuthSettings(BaseSettings):
    """JWT and visibility settings."""

    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    visibility_mode: Literal["ALL", "SCOPED"] = "SCOPED"
    jwt_secret_key: str
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 15

    @property
    def jwt_expire_seconds(self) -> int:
        return self.jwt_expire_minutes * 60


@lru_cache
def get_auth_settings() -> AuthSettings:
    """Return cached auth settings instance."""
    return AuthSettings()
