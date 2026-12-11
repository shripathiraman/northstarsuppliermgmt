"""Scheduler settings (CC-14 D5)."""

from datetime import time
from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core.config import BACKEND_DIR


class SchedulerSettings(BaseSettings):
    """Daily job: off by default in dev and tests, on in the Docker image."""

    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    scheduler_enabled: bool = False
    # Local time in BUSINESS_TIMEZONE, HH:MM.
    scheduler_run_at: time = time(6, 0)
    # Active PROCUREMENT or ADMIN user recorded as the actor of scheduled runs.
    scheduler_actor_email: str = ""

    @field_validator("scheduler_run_at", mode="before")
    @classmethod
    def _parse_hh_mm(cls, value: object) -> object:
        if isinstance(value, str) and value.count(":") == 1:
            hours, minutes = value.split(":")
            return time(int(hours), int(minutes))
        return value


@lru_cache
def get_scheduler_settings() -> SchedulerSettings:
    """Return cached scheduler settings."""
    return SchedulerSettings()
