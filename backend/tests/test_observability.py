"""CC-14 T4: request IDs, logged unhandled errors, readiness probe (AC-24.4 to AC-24.7)."""

import json
import logging
import re

import httpx
import pytest
from httpx import ASGITransport
from sqlalchemy.exc import OperationalError

from app.core.database import get_db
from app.core.observability import JsonFormatter
from app.main import app, create_app


async def test_ac_24_4_every_response_has_a_generated_request_id(client: httpx.AsyncClient):
    resp = await client.get("/health")
    assert re.fullmatch(r"[0-9a-f]{32}", resp.headers["x-request-id"])


async def test_ac_24_4_valid_incoming_request_id_is_echoed(client: httpx.AsyncClient):
    resp = await client.get("/health", headers={"X-Request-ID": "demo-trace-0001"})
    assert resp.headers["x-request-id"] == "demo-trace-0001"


async def test_ac_24_4_invalid_incoming_request_id_is_replaced(client: httpx.AsyncClient):
    resp = await client.get("/health", headers={"X-Request-ID": "bad id\r\n<script>"})
    assert re.fullmatch(r"[0-9a-f]{32}", resp.headers["x-request-id"])


async def test_ac_24_4_request_id_is_on_error_responses(client: httpx.AsyncClient):
    resp = await client.get("/api/v1/auth/me", headers={"X-Request-ID": "trace-unauth-01"})
    assert resp.status_code == 401
    assert resp.headers["x-request-id"] == "trace-unauth-01"


async def test_ac_24_5_unhandled_error_is_logged_with_request_id(caplog: pytest.LogCaptureFixture):
    boom_app = create_app()

    @boom_app.get("/boom")
    async def boom() -> None:
        raise RuntimeError("kaboom")

    transport = ASGITransport(app=boom_app, raise_app_exceptions=False)
    with caplog.at_level(logging.ERROR, logger="app.core.exceptions"):
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as ac:
            resp = await ac.get("/boom", headers={"X-Request-ID": "trace-boom-0001"})

    assert resp.status_code == 500
    assert resp.json() == {
        "error": {"code": "INTERNAL_ERROR", "message": "An unexpected error occurred.", "details": []}
    }
    assert resp.headers["x-request-id"] == "trace-boom-0001"
    errors = [r for r in caplog.records if r.levelno == logging.ERROR]
    assert len(errors) == 1
    assert errors[0].request_id == "trace-boom-0001"
    assert errors[0].exc_info is not None
    assert "kaboom" not in resp.text


def test_ac_24_5_json_formatter_includes_request_id_and_traceback():
    try:
        raise ValueError("bad")
    except ValueError:
        import sys

        record = logging.LogRecord("x", logging.ERROR, __file__, 1, "failed %s", ("op",), sys.exc_info())
    record.request_id = "trace-json-0001"
    payload = json.loads(JsonFormatter().format(record))
    assert payload["level"] == "ERROR"
    assert payload["message"] == "failed op"
    assert payload["request_id"] == "trace-json-0001"
    assert "ValueError: bad" in payload["exc_info"]


async def test_ac_24_6_ready_when_database_answers(client: httpx.AsyncClient):
    resp = await client.get("/health/ready")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ready"}


class _DeadSession:
    async def execute(self, *_args, **_kwargs):
        raise OperationalError("SELECT 1", {}, ConnectionRefusedError("down"))


async def test_ac_24_7_unavailable_when_database_does_not_answer():
    async def _dead_db():
        yield _DeadSession()

    app.dependency_overrides[get_db] = _dead_db
    try:
        async with httpx.AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            resp = await ac.get("/health/ready")
    finally:
        app.dependency_overrides.clear()
    assert resp.status_code == 503
    assert resp.json() == {"status": "unavailable"}
