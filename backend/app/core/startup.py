"""Startup checks that refuse unsafe runtime configuration (CC-14 D8)."""

from app.core.config import CoreSettings

MIN_JWT_SECRET_LENGTH = 32
_PLACEHOLDER_PREFIXES = ("replace-with", "change_me", "changeme")


class ConfigError(RuntimeError):
    """Raised when the runtime configuration is unsafe. Messages name settings, never values."""


def _is_placeholder(value: str) -> bool:
    return value.strip().lower().startswith(_PLACEHOLDER_PREFIXES)


def validate_runtime_settings(core: CoreSettings, *, jwt_secret_key: str) -> None:
    """Raise ConfigError listing every unsafe setting; return None when all are acceptable."""
    problems: list[str] = []

    if len(jwt_secret_key) < MIN_JWT_SECRET_LENGTH:
        problems.append(f"JWT_SECRET_KEY must be at least {MIN_JWT_SECRET_LENGTH} characters")
    if _is_placeholder(jwt_secret_key):
        problems.append("JWT_SECRET_KEY still holds the example placeholder")
    for env_name, value in (
        ("NORTHSTAR_APP_PASSWORD", core.northstar_app_password),
        ("SEED_USER_PASSWORD", core.seed_user_password),
    ):
        if value and _is_placeholder(value):
            problems.append(f"{env_name} still holds the example placeholder")
    if core.app_env == "production" and "*" in core.cors_origin_list:
        problems.append("CORS_ORIGINS must list explicit origins in production, not '*'")

    if problems:
        raise ConfigError("Unsafe configuration: " + "; ".join(problems) + ".")
