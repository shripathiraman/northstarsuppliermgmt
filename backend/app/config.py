import re
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env", override=False)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = ""
    database_schema: str = "NorthStar"
    jwt_secret_key: str = ""
    jwt_access_token_expire_minutes: int = 60
    visibility_mode: Literal["ALL", "SCOPED"] = "ALL"
    business_timezone: str = "Europe/Luxembourg"
    environment: Literal["local", "staging", "production"] = "production"
    document_storage_path: Path = Path("storage")

    def model_post_init(self, __context: object) -> None:
        if self.jwt_access_token_expire_minutes <= 0:
            raise ValueError("JWT_ACCESS_TOKEN_EXPIRE_MINUTES must be positive")

    @field_validator("document_storage_path")
    @classmethod
    def resolve_document_storage_path(cls, value: Path) -> Path:
        if not value.is_absolute():
            value = PROJECT_ROOT / value
        return value.resolve()

    @property
    def database_connect_args(self) -> dict[str, str]:
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", self.database_schema):
            raise ValueError("DATABASE_SCHEMA must be a valid PostgreSQL identifier")
        return {"options": f'-csearch_path="{self.database_schema}"'}


def load_settings() -> Settings:
    return Settings()


def require_database_url() -> str:
    if not settings.database_url:
        raise RuntimeError("DATABASE_URL must be configured in the project-root .env file")
    return settings.database_url


def require_jwt_secret_key() -> str:
    if not settings.jwt_secret_key:
        raise RuntimeError("JWT_SECRET_KEY must be configured in the project-root .env file")
    return settings.jwt_secret_key


settings = load_settings()
