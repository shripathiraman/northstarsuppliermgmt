"""Northstar stdio MCP server exposing 5 read tools and 1 confirm-gated renewal tool (CC-10 T5/T6)."""

import uuid
from typing import Any

from mcp.server.mcpserver import MCPServer

from mcp_server.client import NorthstarApiClient, NorthstarApiError

mcp = MCPServer("northstar")
_default_client: NorthstarApiClient | None = None


def get_api_client() -> NorthstarApiClient:
    """Return the shared NorthstarApiClient (overridable in tests via set_api_client)."""
    global _default_client
    if _default_client is None:
        _default_client = NorthstarApiClient()
    return _default_client


def set_api_client(client: NorthstarApiClient | None) -> None:
    """Override the shared NorthstarApiClient (used by unit/integration tests)."""
    global _default_client
    _default_client = client


async def _resolve_contract_id(client: NorthstarApiClient, contract_ref: str) -> dict[str, Any]:
    ref_norm = contract_ref.strip()
    listing = await client.request("GET", "/contracts", params={"q": ref_norm, "page_size": 20})
    items = listing.get("items", []) if isinstance(listing, dict) else []
    exact = next(
        (i for i in items if str(i.get("contract_ref", "")).upper() == ref_norm.upper()),
        None,
    )
    match = exact or (items[0] if len(items) == 1 else None)
    if match is None:
        raise NorthstarApiError(
            404,
            "CONTRACT_NOT_FOUND",
            f"Contract {contract_ref!r} was not found or is not visible.",
        )
    return await client.request("GET", f"/contracts/{match['id']}")


@mcp.tool()
async def get_contract(contract_ref: str) -> dict[str, Any]:
    """Read-only: fetch key terms, owner, dates, notice deadline, status, version, and cycle for a contract."""
    api = get_api_client()
    detail = await _resolve_contract_id(api, contract_ref)
    versions = detail.get("versions") or []
    active_ver = (
        next((v for v in versions if v.get("is_signed")), None)
        or next((v for v in versions if v.get("version_status") == "APPROVED"), None)
        or (versions[0] if versions else None)
    )
    return {
        "id": detail.get("id"),
        "contract_ref": detail.get("contract_ref"),
        "title": detail.get("title"),
        "supplier_name": (detail.get("supplier") or {}).get("name"),
        "owner_name": (detail.get("owner") or {}).get("full_name"),
        "status": detail.get("status"),
        "start_date": detail.get("start_date"),
        "expiry_date": detail.get("expiry_date"),
        "notice_deadline": detail.get("notice_deadline"),
        "notice_period_days": detail.get("notice_period_days"),
        "value": detail.get("value"),
        "currency": detail.get("currency"),
        "auto_renewal": detail.get("auto_renewal"),
        "current_version": (
            {
                "version_no": active_ver.get("version_no"),
                "version_status": "SIGNED"
                if active_ver.get("is_signed")
                else active_ver.get("version_status"),
                "file_name": active_ver.get("file_name"),
            }
            if active_ver
            else None
        ),
        "open_review_cycle": detail.get("current_review_cycle"),
    }


@mcp.tool()
async def list_due_renewals(days: int = 90) -> list[dict[str, Any]]:
    """Read-only: list visible contracts whose notice deadline falls within the next N days."""
    api = get_api_client()
    return await api.request("GET", "/review-cycles/due", params={"days": days})


@mcp.tool()
async def list_my_pending_reviews() -> dict[str, Any]:
    """Read-only: list contracts where the signed-in user holds the active review step."""
    api = get_api_client()
    return await api.request("GET", "/contracts", params={"bucket": "AWAITING_ME"})


@mcp.tool()
async def get_supplier(supplier_code_or_name: str) -> dict[str, Any]:
    """Read-only: fetch supplier status, risk, compliance flags, visible contracts, and live value."""
    api = get_api_client()
    q = supplier_code_or_name.strip()
    listing = await api.request("GET", "/suppliers", params={"q": q, "page_size": 20})
    items = listing.get("items", []) if isinstance(listing, dict) else []
    exact = next(
        (
            i
            for i in items
            if str(i.get("supplier_code", "")).upper() == q.upper()
            or str(i.get("name", "")).lower() == q.lower()
        ),
        None,
    )
    match = exact or (items[0] if len(items) == 1 else None)
    if match is None:
        raise NorthstarApiError(
            404,
            "SUPPLIER_NOT_FOUND",
            f"Supplier {supplier_code_or_name!r} was not found.",
        )
    return await api.request("GET", f"/suppliers/{match['id']}/overview")


@mcp.tool()
async def search_contract_documents(
    question: str,
    contract_ref: str | None = None,
) -> dict[str, Any]:
    """Read-only: ask a grounded question over authorized documents and return cited passages."""
    api = get_api_client()
    payload: dict[str, Any] = {"question": question}
    if contract_ref:
        detail = await _resolve_contract_id(api, contract_ref)
        payload["contract_id"] = detail["id"]
    return await api.request("POST", "/rag/query", json_body=payload)


@mcp.tool()
async def start_renewal(
    contract_ref: str,
    reason: str,
    confirm: bool = False,
    idempotency_key: str | None = None,
) -> dict[str, Any]:
    """Confirm-gated action: opens an OPEN draft renewal cycle only after confirm=True; cannot approve, submit, or decide."""
    api = get_api_client()
    detail = await _resolve_contract_id(api, contract_ref)
    contract_id = detail["id"]

    if not confirm:
        return {
            "confirmed": False,
            "preview": (
                f"Preview only — no changes made. Would open an OPEN draft RENEWAL review cycle "
                f"for {detail['contract_ref']} ({detail['title']}) with reason: {reason!r}. "
                "Re-run with confirm=True to create the draft cycle."
            ),
            "contract_id": contract_id,
            "contract_ref": detail["contract_ref"],
        }

    idem_key = idempotency_key or str(uuid.uuid4())
    cycle = await api.request(
        "POST",
        "/review-cycles",
        json_body={
            "contract_id": contract_id,
            "purpose": "RENEWAL",
            "change_summary": reason,
        },
        extra_headers={"Idempotency-Key": idem_key},
    )
    return {
        "confirmed": True,
        "cycle_id": cycle.get("id"),
        "status": cycle.get("status"),
        "purpose": cycle.get("purpose"),
        "contract_ref": detail["contract_ref"],
        "message": f"Open in Northstar: {api.app_url}/contracts/{contract_id}",
    }


def main() -> None:
    """Run the Northstar MCP server over stdio."""
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
