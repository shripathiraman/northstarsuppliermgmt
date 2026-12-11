"""CC-14 T8: security headers and literal keyword matching (AC-24.18 to AC-24.20)."""

import httpx
from httpx import ASGITransport

from app.core.config import get_core_settings
from app.knowledge.repository import _extract_query_tokens
from app.main import create_app

API_CSP = "default-src 'none'; frame-ancestors 'none'"


async def test_ac_24_18_api_responses_carry_security_headers(client: httpx.AsyncClient, auth_headers):
    for resp in (
        await client.get("/health"),
        await client.get("/api/v1/auth/me", headers=auth_headers("meera.iyer@northstar.test")),
        await client.get("/api/v1/auth/me"),  # 401 error envelope too
    ):
        assert resp.headers["x-content-type-options"] == "nosniff"
        assert resp.headers["x-frame-options"] == "DENY"
        assert resp.headers["referrer-policy"] == "no-referrer"
        assert resp.headers["content-security-policy"] == API_CSP


async def test_ac_24_18_swagger_pages_have_no_api_csp(client: httpx.AsyncClient):
    for path in ("/docs", "/redoc"):
        resp = await client.get(path)
        assert resp.status_code == 200
        assert "content-security-policy" not in resp.headers
        assert resp.headers["x-content-type-options"] == "nosniff"


async def test_ac_24_19_no_hsts_outside_production(client: httpx.AsyncClient):
    resp = await client.get("/health")
    assert "strict-transport-security" not in resp.headers


async def test_ac_24_19_hsts_in_production(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    get_core_settings.cache_clear()
    try:
        prod_app = create_app()
    finally:
        get_core_settings.cache_clear()
    async with httpx.AsyncClient(transport=ASGITransport(app=prod_app), base_url="http://test") as ac:
        resp = await ac.get("/health")
    assert resp.headers["strict-transport-security"] == "max-age=31536000; includeSubDomains"


def test_ac_24_20_keyword_tokens_never_carry_like_wildcards():
    tokens = _extract_query_tokens("100% liability_cap for %% and __ under_score?")
    assert tokens
    assert not any(("%" in t) or ("_" in t) for t in tokens)
