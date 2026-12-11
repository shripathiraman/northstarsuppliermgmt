"""CC-14 T5/T6: login and LLM rate limits, failed-login security log (AC-24.8 to AC-24.13)."""

import logging

import httpx
import pytest
from freezegun import freeze_time

from app.auth.security import DUMMY_PASSWORD_HASH
from app.core.rate_limit import RateLimiter, RateLimitSettings, get_rate_limit_settings
from app.main import app

PASSWORD = "Northstar#2026"
MEERA = "meera.iyer@northstar.test"
OTHER = "nina.patel@northstar.test"


async def _login(client: httpx.AsyncClient, email: str, password: str = PASSWORD):
    return await client.post("/api/v1/auth/login", json={"email": email, "password": password})


def test_ac_24_8_defaults_match_the_spec():
    s = RateLimitSettings(_env_file=None)
    assert (s.login_attempts_per_minute, s.llm_requests_per_minute, s.llm_requests_per_day) == (5, 10, 200)


async def test_ac_24_8_sixth_login_for_one_email_is_limited_even_with_right_password(client):
    for _ in range(5):
        assert (await _login(client, MEERA, "wrong-password")).status_code == 401
    resp = await _login(client, MEERA)
    assert resp.status_code == 429
    assert resp.json()["error"]["code"] == "RATE_LIMITED"
    assert 0 < int(resp.headers["retry-after"]) <= 60


async def test_ac_24_9_sixth_login_from_one_ip_is_limited_across_emails(client):
    emails = [f"user{i}@northstar.test" for i in range(5)]
    for email in emails:
        assert (await _login(client, email, "wrong")).status_code == 401
    resp = await _login(client, MEERA)
    assert resp.status_code == 429


async def test_ac_24_10_login_works_again_after_the_window():
    # Own clock so time can move: the autouse fixture freezes 09:00:00 UTC.
    from app.core.rate_limit import get_rate_limiter

    limiter = get_rate_limiter()
    with freeze_time("2026-11-28 09:00:00+00:00") as frozen:
        for _ in range(5):
            assert limiter.hit("login-email:x", limit=5, window_seconds=60) is None
        assert limiter.hit("login-email:x", limit=5, window_seconds=60) is not None
        frozen.tick(61)
        assert limiter.hit("login-email:x", limit=5, window_seconds=60) is None


async def test_ac_24_10_login_succeeds_after_window_end_to_end(client):
    with freeze_time("2026-11-28 09:00:00+00:00") as frozen:
        for _ in range(5):
            await _login(client, MEERA, "wrong")
        assert (await _login(client, MEERA)).status_code == 429
        frozen.tick(61)
        assert (await _login(client, MEERA)).status_code == 200


async def test_ac_24_11_failed_login_is_security_logged_without_password(client, caplog):
    with caplog.at_level(logging.WARNING, logger="app.security"):
        await _login(client, MEERA, "Sup3r-Secret-Guess")
    records = [r for r in caplog.records if r.name == "app.security"]
    assert len(records) == 1
    assert records[0].levelno == logging.WARNING
    assert records[0].event == "LOGIN_FAILED"
    assert records[0].email == MEERA
    assert records[0].client_ip
    assert "Sup3r-Secret-Guess" not in caplog.text


def test_ac_24_11_unknown_email_still_runs_a_bcrypt_check():
    # D4: the dummy hash is a real bcrypt hash, so a missing user costs the same as a wrong password.
    import bcrypt

    assert DUMMY_PASSWORD_HASH.startswith("$2b$12$")
    assert bcrypt.checkpw(b"anything", DUMMY_PASSWORD_HASH.encode()) is False


@pytest.fixture()
def small_llm_limits():
    app.dependency_overrides[get_rate_limit_settings] = lambda: RateLimitSettings(
        _env_file=None, llm_requests_per_minute=2, llm_requests_per_day=3
    )
    yield
    app.dependency_overrides.pop(get_rate_limit_settings, None)


async def _turn(client, headers):
    return await client.post(
        "/api/v1/assistant/turn", json={"questions": ["What is awaiting my review?"]}, headers=headers
    )


async def test_ac_24_12_per_minute_llm_limit_is_per_user(client, auth_headers, small_llm_limits):
    meera = auth_headers(MEERA)
    assert (await _turn(client, meera)).status_code == 200
    assert (await _turn(client, meera)).status_code == 200
    limited = await _turn(client, meera)
    assert limited.status_code == 429
    assert limited.json()["error"]["code"] == "RATE_LIMITED"
    assert int(limited.headers["retry-after"]) > 0

    assert (await _turn(client, auth_headers(OTHER))).status_code == 200


async def test_ac_24_12_rag_query_shares_the_llm_limit(client, auth_headers, small_llm_limits):
    meera = auth_headers(MEERA)
    await _turn(client, meera)
    await _turn(client, meera)
    resp = await client.post("/api/v1/rag/query", json={"question": "notice period?"}, headers=meera)
    assert resp.status_code == 429


async def test_ac_24_13_daily_llm_cap_resets_next_business_day(client, auth_headers, small_llm_limits):
    meera = auth_headers(MEERA)
    with freeze_time("2026-11-28 09:00:00+00:00") as frozen:
        for _ in range(3):
            assert (await _turn(client, meera)).status_code == 200
            frozen.tick(61)  # stay under the per-minute limit
        capped = await _turn(client, meera)
        assert capped.status_code == 429
        assert int(capped.headers["retry-after"]) > 60

        frozen.move_to("2026-11-29 08:00:00+00:00")  # next day in Europe/Luxembourg
        assert (await _turn(client, auth_headers(MEERA))).status_code == 200


def test_limiter_does_not_record_rejected_hits():
    limiter = RateLimiter()
    with freeze_time("2026-11-28 09:00:00+00:00") as frozen:
        assert limiter.hit("k", limit=1, window_seconds=10) is None
        frozen.tick(5)
        assert limiter.hit("k", limit=1, window_seconds=10) is not None
        frozen.tick(6)  # 11 s after the only recorded hit
        assert limiter.hit("k", limit=1, window_seconds=10) is None
