"""CC-15 T4 - OpenAPI declares the error envelope (AC-24.22)."""

import pytest

from app.main import app

ERROR_REF = "#/components/schemas/ErrorResponse"


@pytest.fixture(scope="module")
def spec() -> dict:
    return app.openapi()


def _responses(spec: dict, path: str, method: str) -> dict:
    return spec["paths"][f"/api/v1{path}"][method]["responses"]


def _is_envelope(response: dict) -> bool:
    return response["content"]["application/json"]["schema"] == {"$ref": ERROR_REF}


def test_ac_24_22_update_declares_auth_not_found_and_concurrency_errors(spec):
    responses = _responses(spec, "/contracts/{contract_id}", "patch")
    for status in ("401", "403", "404", "409", "422", "428"):
        assert status in responses, status
    for status in ("401", "403", "404", "409", "428"):
        assert _is_envelope(responses[status]), status


def test_ac_24_22_login_declares_rate_limit_but_not_auth(spec):
    responses = _responses(spec, "/auth/login", "post")
    assert _is_envelope(responses["429"])
    assert "401" in responses  # wrong credentials
    assert "403" not in responses


def test_ac_24_22_llm_endpoints_declare_rate_limit(spec):
    assert _is_envelope(_responses(spec, "/assistant/turn", "post")["429"])
    assert _is_envelope(_responses(spec, "/rag/query", "post")["429"])


def test_ac_24_22_reads_do_not_declare_concurrency_errors(spec):
    responses = _responses(spec, "/contracts/{contract_id}", "get")
    assert _is_envelope(responses["404"])
    assert "428" not in responses
    assert "429" not in responses


def test_ac_24_22_validation_error_uses_the_envelope(spec):
    """Our handler rewrites FastAPI's 422 into the envelope, so the spec must say so too."""
    assert _is_envelope(_responses(spec, "/contracts/{contract_id}", "patch")["422"])
