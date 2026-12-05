# Northstar MCP Server Setup (`stdio`)

The Northstar MCP server (`backend/mcp_server/server.py`) exposes **5 read-only tools** and **1 confirm-gated action tool** over `stdio` for Claude Desktop or Claude Code. It authenticates against `POST /api/v1/auth/login` with the configured user's credentials, sends `X-Northstar-Client: mcp` on every call, and has **no direct database access** — every permission rule, RLS policy, and audit event applies identically to the UI.

## Available Tools

| Tool | Mode | Description |
|---|---|---|
| `get_contract(contract_ref)` | Read-only | Key terms, owner, dates, notice deadline, status, active version, open review cycle |
| `list_due_renewals(days=90)` | Read-only | Contracts with notice deadlines in the next N days and their cycle state |
| `list_my_pending_reviews()` | Read-only | Contracts where the signed-in user holds the active review step |
| `get_supplier(supplier_code_or_name)` | Read-only | Supplier status, risk, compliance flags, visible contracts, and live value |
| `search_contract_documents(question, contract_ref=None)` | Read-only | Grounded RAG query over authorized documents with numbered citations |
| `start_renewal(contract_ref, reason, confirm=False)` | Confirm-gated | Returns a preview when `confirm=False`; opens an `OPEN` draft `RENEWAL` cycle only when `confirm=True` |

> **Safety guardrail:** No MCP tool approves, returns, rejects, decides, signs, uploads, or changes supplier status.

## Setup (Claude Desktop / Claude Code)

1. Copy `docs/mcp/claude_desktop_config.example.json` into your local Claude Desktop config (`%APPDATA%\Claude\claude_desktop_config.json` on Windows) or `.mcp.json` (git-ignored).
2. Replace `NORTHSTAR_EMAIL` and `NORTHSTAR_PASSWORD` with the target user's credentials (never commit secrets).
3. Ensure the Northstar backend is running (`npm run backend` or `npm start`).
4. Restart Claude Desktop and verify the `northstar` server lists the 6 tools above.
