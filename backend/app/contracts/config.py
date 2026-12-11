"""Contract domain configuration."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent.parent


class ContractSettings(BaseSettings):
    """Business clock and document upload settings."""

    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    business_timezone: str = "Europe/Luxembourg"
    max_upload_bytes: int = 20 * 1024 * 1024


@lru_cache
def get_contract_settings() -> ContractSettings:
    """Return cached contract settings instance."""
    return ContractSettings()
