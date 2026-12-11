"""CC-14 T3: runtime configuration and startup validation (AC-24.1 to AC-24.3)."""

import httpx
import pytest

from app.core.config import CoreSettings
from app.core.startup import ConfigError, validate_runtime_settings

GOOD_SECRET = "x" * 40


def _core(**overrides) -> CoreSettings:
    values = {
        "admin_database_url": "postgresql+psycopg://admin@localhost/db",
        "database_url": "postgresql+psycopg://app@localhost/db",
        "northstar_app_password": "a-real-app-password",
        "seed_user_password": "Northstar#2026",
    }
    values.update(overrides)
    return CoreSettings(_env_file=None, **values)


def test_ac_24_1_valid_settings_pass():
    validate_runtime_settings(_core(), jwt_secret_key=GOOD_SECRET)


def test_ac_24_1_short_jwt_secret_is_refused_without_leaking_value():
    with pytest.raises(ConfigError) as exc:
        validate_runtime_settings(_core(), jwt_secret_key="short-secret")
    assert "JWT_SECRET_KEY" in str(exc.value)
    assert "short-secret" not in str(exc.value)


@pytest.mark.parametrize(
    ("field", "env_name"),
    [
        ("northstar_app_password", "NORTHSTAR_APP_PASSWORD"),
        ("seed_user_password", "SEED_USER_PASSWORD"),
    ],
)
def test_ac_24_1_placeholder_secrets_are_refused(field, env_name):
    placeholder = "replace-with-a-strong-value"
    with pytest.raises(ConfigError) as exc:
        validate_runtime_settings(_core(**{field: placeholder}), jwt_secret_key=GOOD_SECRET)
    assert env_name in str(exc.value)
    assert placeholder not in str(exc.value)


def test_ac_24_1_placeholder_jwt_secret_is_refused():
    with pytest.raises(ConfigError, match="JWT_SECRET_KEY"):
        validate_runtime_settings(
            _core(), jwt_secret_key="replace-with-a-long-random-string-of-48-characters"
        )


def test_ac_24_2_cors_origins_are_parsed_from_a_comma_list():
    core = _core(cors_origins=" https://a.example ,https://b.example,, ")
    assert core.cors_origin_list == ["https://a.example", "https://b.example"]


def test_ac_24_2_default_cors_origins_are_the_local_dev_server():
    assert _core().cors_origin_list == ["http://localhost:5173", "http://127.0.0.1:5173"]


async def test_ac_24_2_cors_allows_only_configured_origins(client: httpx.AsyncClient):
    allowed = await client.get("/health", headers={"Origin": "http://localhost:5173"})
    assert allowed.headers.get("access-control-allow-origin") == "http://localhost:5173"

    denied = await client.get("/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in denied.headers


def test_ac_24_3_wildcard_origin_is_refused_in_production():
    with pytest.raises(ConfigError, match="CORS_ORIGINS"):
        validate_runtime_settings(
            _core(app_env="production", cors_origins="*"), jwt_secret_key=GOOD_SECRET
        )


def test_ac_24_3_wildcard_origin_is_allowed_outside_production():
    validate_runtime_settings(_core(app_env="development", cors_origins="*"), jwt_secret_key=GOOD_SECRET)
