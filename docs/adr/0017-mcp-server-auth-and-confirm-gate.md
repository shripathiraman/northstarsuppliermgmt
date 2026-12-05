# ADR-0017: MCP server authentication, client attribution, and confirmation gate

- **Status:** Accepted
- **Date:** 2026-12-05
- **Spec:** [CC-10](../specs/CC-10-rag-and-mcp.md)

## Context
Northstar exposes contract intelligence and a renewal initiation helper to AI clients (Claude Desktop / Claude Code) via MCP without creating a second authorization path or allowing autonomous approvals/decisions.

## Decision
1. **API-only stdio server:** `backend/mcp_server/` runs over `stdio` using the official `mcp` Python SDK (`MCPServer`), authenticating via `POST /api/v1/auth/login` with `NORTHSTAR_EMAIL` / `NORTHSTAR_PASSWORD` and re-logging in once on `401`. It has zero direct database access.
2. **Client attribution:** Every request sends `X-Northstar-Client: mcp`, captured by `AuditClientMiddleware` into a request-scoped `ContextVar` so audit events record `client: "mcp"`.
3. **Confirm-gated action:** Only `start_renewal(contract_ref, reason, confirm=False)` can mutate state; without `confirm=True` it returns a preview only. With `confirm=True` it calls `POST /api/v1/review-cycles` (`purpose="RENEWAL"`) with `Idempotency-Key` and records `MCP_ACTION_CONFIRMED`. No MCP tool approves, signs, rejects, returns, decides, uploads, or changes supplier status.
