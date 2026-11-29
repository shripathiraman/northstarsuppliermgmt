# CC-05 – Contract knowledge search (RAG) and MCP tools

> **Status:** Draft — awaiting product owner approval (decisions K1–K5 in §3 need confirmation)
>
> **Run in Claude Code:** "Read docs/specs/CC-05-rag-and-mcp.md and follow it." Skills: spec-driven-development →
> planning-and-task-breakdown → incremental-implementation + test-driven-development; fastapi-best-practices and
> api-and-interface-design for T0–T5; **security-and-hardening for every task** (permission filter is the core
> requirement); frontend-ui-engineering + ui-ux-pro-max + accessibility-engineering for T6;
> code-review-and-quality before each commit; documentation-and-adrs for T8.
> **Depends on:** CC-04 T1/T4 for the MCP tools `start_renewal` and `list_due_renewals` (RAG itself is independent).

## 0. Delivery status

| ID | Status | Commit | Notes |
|---|---|---|---|
| T0 | Pending | — | pgvector: Docker image, migration, `document_chunks` table |
| T1 | Pending | — | Richer synthetic documents (clauses) + policy documents |
| T2 | Pending | — | Ingestion: extract → chunk → embed on upload + backfill script |
| T3 | Pending | — | Retrieval with the visibility filter + `POST /rag/query` with citations |
| T4 | Pending | — | MCP server (stdio) calling the REST API as the signed-in user |
| T5 | Pending | — | MCP tools + confirmation gate + audit of tool calls |
| T6 | Pending | — | UI: "Ask about this contract" panel with citations |
| T7 | Pending | — | Negative / leakage tests (API, RAG, MCP) |
| T8 | Pending | — | Docs, ADR-0012/0013, ACs, demo script |

**Demo slice:** T0–T3 (extractive answers), T4–T5 with three tools, T6, T7.

## 1. Why

- Learner brief §4–§5: the working application must include **RAG from authorised documents** and **at least
  one useful MCP tool**; assessment: "grounded document retrieval and a meaningful MCP tool" and "denied actions
  remain denied".
- Week 8 brief slide 7: Contract + policy PDFs → chunk + embed → **pgvector + permission filter** → answer with
  **exact source and version**; MCP tools `get_contract`, `list_due_renewals`, `create_review_task`; FastAPI
  checks role + rules; "AI never approves, signs or renews"; "same access rules for UI, API, RAG and MCP".
  Slide 10 demo: "Notice period? → Contract v3 · §Notice", and the check "blocks restricted access, including
  RAG and MCP".
- Discovery: most asked questions (Q66), trusted sources = signed agreement, amendments, policy, delegation
  matrix, clause templates (Q67), answers only from documents the user may see, no leaking text, summaries or
  file names (Q68), file + clause/page + version, say when not found (Q69), assistant reads and reports, person
  confirms anything that changes (Q72), same access as the user, audit tool calls (Q73).

## 2. Scope

| ID | Item | In scope |
|---|---|---|
| K-S1 | Chunk + embed every contract version (PDF/DOCX) and seeded policy documents | ✅ |
| K-S2 | Retrieval restricted by `visibility_predicate` **inside the SQL query** | ✅ |
| K-S3 | Answers with citations (contract ref, file name, version no, page / section) or "not found" | ✅ |
| K-S4 | MCP server with read tools and one confirm-gated action tool | ✅ |
| K-S5 | Audit of RAG queries and MCP tool calls | ✅ |
| – | Version comparison summaries (Q71 "summarise changes") | ❌ backlog |
| – | AI approving, deciding, signing, sending notices | ❌ never |

## 3. Decisions – to confirm before build

| ID | Question | Recommended | Why |
|---|---|---|---|
| **K1** | Embedding model | **fastembed `BAAI/bge-small-en-v1.5` (384 dims)**, runs locally on CPU, no API key. Needs a one-time model download (~70 MB) on first run. | Free, local, deterministic for tests. Fallback for tests: a fake embedder via `dependency_overrides`. |
| **K2** | Answer generation | **Extractive by default**: return the best-matching passages verbatim with citations. Optional LLM summary only if `ANTHROPIC_API_KEY` is set, constrained to retrieved chunks, must cite, must say "not found" otherwise. | Works offline; zero hallucination risk for the demo; brief requires citations, not prose. |
| **K3** | Database | Switch the Docker image to **`pgvector/pgvector:pg17`** (same Postgres 17, adds the extension). Every teammate recreates the container once. | pgvector is named in the brief; standard image lacks it. |
| **K4** | Which versions are searched by default | Current **approved/signed** version per contract (Q50, Q55); reviewers of a contract may also search its current draft. Policy documents visible to all signed-in users. | Avoid answers from superseded drafts – the October incident (Q19). |
| **K5** | MCP authentication | MCP server signs in through the API as a configured user (`NORTHSTAR_API_URL`, `NORTHSTAR_EMAIL`, password from env) and forwards the bearer token on every call; no direct DB access. | One authorization barrier for UI, API, RAG and MCP (slide 7, Q73). |

Dependencies to add (approval needed per `CLAUDE.md`): `pgvector` (Python), `fastembed`, `pypdf`
(python-docx is already used by `seed.py`), `mcp` (official Python SDK). Optional: `anthropic` for K2.

## 4. Tasks

### T0 – pgvector
Docker/README change per K3. Migration `0011_document_chunks.py`: `CREATE EXTENSION IF NOT EXISTS vector`;
table `document_chunks` (id, source_type `CONTRACT_VERSION | POLICY`, contract_id nullable FK, version_id
nullable FK, policy_document_id nullable, chunk_index, page, section, text, embedding vector(384), created_at);
HNSW or IVFFlat index on embedding (cosine); grants to `northstar_app` (SELECT; INSERT/DELETE for ingestion).
Table `policy_documents` (id, title, file_name, version_label, content BYTEA, uploaded_at).

### T1 – Documents worth searching
Extend `seed.py` synthetic PDFs/DOCX with real clause text: §Term, §Notice / renewal (30/60/90 days,
auto-renew yes/no – Q52), §Price & payment terms (Q66), §Liability, §Data protection, §Termination. Make C1 v2
and v3 differ in the notice clause (so "which version?" matters – Q19). Seed 2 policy documents: "Procurement
SOP" and "Delegation matrix (synthetic)" (Q31, Q67).

### T2 – Ingestion
`backend/app/knowledge/` package: `extract.py` (pypdf per page; python-docx by heading), `chunk.py`
(~800 characters, 100 overlap, keep section headings like "§5 Notice"), `embed.py` (K1 behind an `Embedder`
protocol, injectable), `ingest.py`. Ingest on version upload (after commit; failure must not fail the upload –
log + mark `ingest_status`); backfill script `backend/scripts/ingest_all.py` for seed data.

### T3 – Retrieval and API
`POST /api/v1/rag/query` `{question, contract_id?}` → `{found, answer, citations: [{contract_ref, title,
file_name, version_no, version_status, page, section, snippet, score}]}`. SQL joins `document_chunks` →
`contracts` with **`visibility_predicate(user)`** and the K4 version rule, ordered by cosine distance,
top-k = 5, minimum similarity threshold → `found: false` and "This is not in the documents you can access."
Never return text, file names or counts from invisible contracts (Q68). Audit `RAG_QUERY` (question length,
returned chunk ids – not the question text if the contract is confidential). Rate-limit not required.

### T4 – MCP server
`backend/mcp_server/` using the official `mcp` SDK (FastMCP, stdio). Signs in per K5, uses `httpx` against the
REST API, sends header `X-Northstar-Client: mcp` so the API audit records the client. Provide `.mcp.json`
example for Claude Code / Claude Desktop in `docs/` (no secrets committed).

### T5 – MCP tools
Read: `get_contract(contract_ref)`, `list_due_renewals(days=60)` (CC-04 T4), `list_my_pending_reviews()`,
`search_contract_clauses(question, contract_ref=None)` (calls `/rag/query`, returns citations).
Action (confirm-gated): `start_renewal(contract_ref, reason, confirm=False)` – without `confirm=True` returns a
preview ("This will open a renewal case on NS-2026-0008 and notify …; call again with confirm=true"); with
confirm calls CC-04 T1. **No tools** for approve, return, decide, sign or notice (Q70, Q72). Every tool call
audited (`MCP_TOOL_CALLED` with tool name, user, contract ids).

### T6 – UI
Detail panel "Ask about this contract": question box, answer, citation chips (file · v3 · §Notice · page 2) that
open View source at that version; "not found" state; workspace-level "Search clauses" for all visible contracts.
Design-system page `knowledge.md`.

### T7 – Negative and leakage tests (the assessment's "denied actions remain denied")
- Daniel (Legal, SCOPED) asks about C5 / C7 content → `found: false`, no C5/C7 ref, title or file name anywhere in
  the response; same via MCP `search_contract_clauses` and `get_contract` (404).
- Meera asks about confidential C7 → nothing; Admin → cited answer.
- Superseded C1 v2 text is not returned by default (K4).
- `start_renewal` without confirm makes no change; with confirm as a user without rights → 403 passes through.
- Tool list contains no approve/decide/sign tool.

### T8 – Docs
ADR-0012 (RAG design K1–K4), ADR-0013 (MCP design K5, confirmation gate), `03` ACs (US-14 RAG, US-15 MCP), `04`
+ openapi, `05` (chunks, policy docs), `06` flows F13 RAG, F14 MCP, `07`, `08` architecture (knowledge package,
MCP server), `09` evidence incl. slide-10 checks now covered, `10` (RAG/MCP move to real), README setup
(pgvector image, model download, MCP config) and demo script, CHANGELOG.

## 5. Acceptance criteria to add (US-14 / US-15) – minimum

- AC-14.x: "What is the notice period?" on C1 returns the approved version's §Notice with file, version 3 and
  page; unknown question → "not found"; invisible / confidential contracts never leak (text, ref, title, file
  name); superseded version excluded by default; ingestion on upload; ingestion failure does not fail upload;
  query audited.
- AC-15.x: each tool returns only what the user can see; `start_renewal` preview vs confirm; forbidden user gets
  403 via MCP; no approve/decide/sign tools exist; tool calls audited with client = mcp.

## 6. Tests and definition of done
`backend/tests/test_rag.py`, `test_mcp_tools.py` (FastAPI via `ASGITransport`, fake embedder via
`dependency_overrides`), frontend `KnowledgePanel.test.tsx`. All `CLAUDE.md` commands green; one live demo run
documented in `09` (question, answer, citation; denied case).

## 7. Guardrails
- The permission filter runs in SQL before ranking – never filter after retrieval.
- MCP never touches the database directly and never holds broader rights than the signed-in user.
- No AI-made approvals, decisions, signatures or notices.
- Do not commit model files, API keys or the MCP user's password.
- Ask before: changing `visibility_predicate`, adding dependencies beyond §3, changing existing response shapes.
