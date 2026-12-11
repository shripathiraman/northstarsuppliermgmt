"""Unit & integration tests for Northstar MCP server read tools and auth (CC-10 T5, AC-21.x)."""

import httpx
import pytest

from mcp_server.client import NorthstarApiClient, NorthstarApiError
from mcp_server.server import (
    get_contract,
    get_supplier,
    list_due_renewals,
    list_my_pending_reviews,
    mcp,
    search_contract_documents,
    set_api_client,
)


async def test_ac_21_tool_list_contains_exact_six_safe_tools() -> None:
    tools = await mcp.list_tools()
    names = {t.name for t in tools}
    assert names == {
        "get_contract",
        "list_due_renewals",
        "list_my_pending_reviews",
        "get_supplier",
        "search_contract_documents",
        "start_renewal",
    }
    forbidden = ("approve", "sign", "reject", "return", "decide", "upload", "status")
    for name in names:
        assert not any(bad in name for bad in forbidden)


_MOCK_ROUTES: dict[str, dict] = {
    "/api/v1/contracts/c1-id": {
        "id": "c1-id",
        "contract_ref": "NS-2026-0001",
        "title": "Apex Support Renewal",
        "supplier": {"name": "Apex IT Services"},
        "owner": {"full_name": "Meera Iyer"},
        "status": "IN_REVIEW",
        "versions": [{"version_no": 3, "version_status": "DRAFT", "is_signed": False, "file_name": "v3.pdf"}],
    },
    "/api/v1/review-cycles/due": [{"contract_ref": "NS-2026-0001", "days_remaining": 40}],
    "/api/v1/suppliers": {"items": [{"id": "s1-id", "supplier_code": "SUP-0001", "name": "Apex IT Services"}]},
    "/api/v1/suppliers/s1-id/overview": {"supplier": {"name": "Apex IT Services"}, "contracts": []},
    "/api/v1/rag/query": {"found": True, "mode": "hybrid", "answer": "90 days [1]", "answer_kind": "extractive", "citations": []},
}


async def test_ac_21_read_tools_send_mcp_header_and_relogin_once_on_401() -> None:
    seen_headers: list[str | None] = []
    login_calls = 0
    contracts_calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal login_calls, contracts_calls
        seen_headers.append(request.headers.get("X-Northstar-Client"))

        if request.url.path == "/api/v1/auth/login":
            login_calls += 1
            return httpx.Response(200, json={"access_token": f"tok-{login_calls}"})

        if request.url.path == "/api/v1/contracts":
            contracts_calls += 1
            if contracts_calls == 1:
                return httpx.Response(401, json={"error": {"code": "UNAUTHORIZED", "message": "Expired"}})
            if request.url.params.get("bucket") == "AWAITING_ME":
                return httpx.Response(200, json={"items": [{"contract_ref": "NS-2026-0001"}]})
            return httpx.Response(200, json={"items": [{"id": "c1-id", "contract_ref": "NS-2026-0001"}]})

        if request.url.path in _MOCK_ROUTES:
            return httpx.Response(200, json=_MOCK_ROUTES[request.url.path])

        return httpx.Response(404, json={"error": {"code": "NOT_FOUND", "message": "Not found"}})

    api = NorthstarApiClient(
        base_url="http://test/api/v1",
        email="meera.iyer@northstar.test",
        password="secret",
        transport=httpx.MockTransport(handler),
    )
    set_api_client(api)
    try:
        c = await get_contract("NS-2026-0001")
        assert c["contract_ref"] == "NS-2026-0001"
        assert c["current_version"]["version_no"] == 3
        assert login_calls == 2  # initial login + 1 re-login after 401

        due = await list_due_renewals(90)
        assert len(due) == 1

        pending = await list_my_pending_reviews()
        assert pending["items"][0]["contract_ref"] == "NS-2026-0001"

        sup = await get_supplier("SUP-0001")
        assert sup["supplier"]["name"] == "Apex IT Services"

        rag = await search_contract_documents("What is the notice period?", "NS-2026-0001")
        assert rag["found"] is True
        assert all(h == "mcp" for h in seen_headers)
    finally:
        set_api_client(None)


async def test_ac_21_wrong_credentials_raises_without_retry_loop() -> None:
    login_calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal login_calls
        login_calls += 1
        return httpx.Response(
            401,
            json={"error": {"code": "INVALID_CREDENTIALS", "message": "Invalid email or password."}},
        )

    api = NorthstarApiClient(
        base_url="http://test/api/v1",
        email="bad@northstar.test",
        password="wrong",
        transport=httpx.MockTransport(handler),
    )
    set_api_client(api)
    try:
        with pytest.raises(NorthstarApiError) as exc_info:
            await list_due_renewals(90)
        assert exc_info.value.code == "INVALID_CREDENTIALS"
        assert login_calls == 1
    finally:
        set_api_client(None)


async def test_ac_21_invisible_contract_returns_contract_not_found() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/v1/auth/login":
            return httpx.Response(200, json={"access_token": "tok"})
        if request.url.path == "/api/v1/contracts":
            return httpx.Response(200, json={"items": []})
        return httpx.Response(404, json={"error": {"code": "CONTRACT_NOT_FOUND", "message": "Contract not found."}})

    api = NorthstarApiClient(
        base_url="http://test/api/v1",
        email="daniel.weber@northstar.test",
        password="pw",
        transport=httpx.MockTransport(handler),
    )
    set_api_client(api)
    try:
        with pytest.raises(NorthstarApiError) as exc_info:
            await get_contract("NS-2026-0007")
        assert exc_info.value.code == "CONTRACT_NOT_FOUND"
    finally:
        set_api_client(None)
