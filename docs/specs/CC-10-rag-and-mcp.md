# CC-10 – Contract knowledge assistant (RAG with citations) and MCP tools

> **Status:** Draft – awaiting product owner approval (decisions K1–K7 in §3; K1, K2 and K5 add dependencies)
>
> **Supersedes:** [CC-05](CC-05-rag-and-mcp.md) (its migration/ADR numbers clash and it builds on the CC-04 renewal model replaced by CC-06).
> **Follows:** `CLAUDE.md` workflow (`spec-driven-development` → `planning-and-task-breakdown` → `incremental-implementation` + `test-driven-development`; `api-and-interface-design`, `fastapi-best-practices`; **`security-and-hardening` for every task** – this spec adds a new read path to all documents; `frontend-ui-engineering`, `ui-ux-pro-max`, `accessibility-engineering` for UI).
> **Depends on:** CC-08 (`document_texts` already holds page/section text for every agreement version and managed document; `pg_trgm` already enabled).
> **Demo deadline:** 4 Dec 2026 – build budget ~3 hours. Cut order in §9.
> **First commit:** commit this approved spec file before starting T0.

---

## 0. Delivery status

| ID | Status | Commit | Notes |
|---|---|---|---|
| T0 | Not started | | |
| T1 | Not started | | |
| T2 | Not started | | |
| T3 | Not started | | |
| T4 | Not started | | |
| T5 | Not started | | |
| T6 | Not started | | |
| T7 | Not started | | |
| T8 | Not started | | |

**Deviations from this spec** – none yet.
**Verification** – to fill in.

---

## 1. Why

- **Learner brief §4–§5:** the application must include **RAG from authorised documents** and **at least one useful MCP tool**; assessment: "grounded document retrieval and a meaningful MCP tool", "denied actions remain denied".
- **Week 8 brief slide 7:** contract + policy PDFs → chunk + embed → **pgvector + permission filter** → answer with **exact source and version**; MCP tools such as `get_contract`, `list_due_renewals`, `create_review_task`; "AI never approves, signs or renews"; "same access rules for UI, API, RAG and MCP". Slide 10: "Notice period? → Contract v3 · §Notice"; check "blocks restricted access, including RAG and MCP".
- **Discovery:** Q66 most-asked questions (expiry/notice, price and payment, liability/data, who approved which version); Q67 trusted sources (agreements + amendments, policy, clause templates, supplier compliance – all stored since CC-08); Q68 answers only from documents the user may see – no leaking text, summaries or file names; Q69 cite file, clause/page and version, say when not found; Q70–Q72 AI suggests, people decide, a person confirms anything that changes; Q73 assistant has exactly the user's access, tool calls audited; Q80 demo must show a **cited clause**.
- **Q19 / Q37:** the October incident – Legal read an old version. Answers must come from the right version and say which one.

## 2. Scope

| ID | Item | In |
|---|---|---|
| K-S1 | Chunk + embed all extracted text (agreements, attachments, supplier documents, library) into `document_chunks` | ✅ |
| K-S2 | Retrieval with the permission filter **inside the SQL**, reusing `visibility_predicate` and `document_visibility_predicate` | ✅ |
| K-S3 | Answer with numbered citations (document, owner, version + status, page/section, snippet) or an explicit "not found" | ✅ |
| K-S4 | "Ask Northstar" page + "Ask about this contract" panel on the contract page | ✅ |
| K-S5 | MCP server (stdio) with 5 read tools + 1 confirm-gated action tool, calling the REST API as the signed-in user | ✅ |
| K-S6 | Audit of RAG queries and of every API call made through MCP | ✅ |
| K-S7 | Golden question set (8 questions) with expected citations – a small eval run in pytest | ✅ |
| – | Version-comparison summaries ("what changed between v2 and v3") | ❌ backlog |
| – | Chat history / multi-turn memory | ❌ backlog |
| – | OCR of scanned PDFs | ❌ backlog (CC-08) |
| – | Any tool or answer that approves, returns, rejects, decides a renewal, records notice, signs, uploads, or changes supplier status | ❌ **never** (Q49, Q70, brief) |

## 3. Decisions – to confirm before build

| ID | Question | Recommended | Why |
|---|---|---|---|
| **K1** | Vector store | **pgvector**: switch the Docker image to `pgvector/pgvector:pg17` (same PostgreSQL 17, same data volume, extension added). Migration creates the extension **only if available** (`pg_available_extensions`); if not, the app runs in keyword mode (K3) instead of failing. Python dependency `pgvector` (SQLAlchemy type). | Named in the brief. The availability check means a failed container swap tonight degrades the demo instead of breaking it. |
| **K2** | Embeddings | **`fastembed` with `BAAI/bge-small-en-v1.5`** (384 dimensions, CPU, no API key, ~70 MB model downloaded once on first run, cached under `backend/.cache/fastembed`, git-ignored). Behind an `Embedder` protocol; tests use a deterministic fake embedder via `dependency_overrides`. | Free, local, offline after first download, no client data leaves the machine. |
| **K3** | Retrieval | **Hybrid:** vector cosine similarity (top 20) + trigram/keyword score on the same chunks (`pg_trgm`, already enabled), merged with reciprocal-rank fusion → top 5. `RAG_MODE=hybrid|keyword` (auto-falls back to `keyword` when the vector column or model is missing). Minimum score threshold → `found: false`. | Contract questions mix meaning ("how much notice?") and exact terms ("§7", "ISO 27001"); hybrid handles both. The fallback keeps the demo alive. |
| **K4** | Answer generation | **Extractive by default:** a short answer made of the best-matching passage(s) verbatim, with citation numbers. **Optional generated answer** when `ANTHROPIC_API_KEY` is set (dependency `anthropic`): the model receives only the retrieved chunks, must cite `[n]` for every sentence, must reply "Not in the documents you can access." when they do not answer it; the server drops any answer containing a citation number that was not retrieved. | Works offline with zero hallucination risk; the generated mode is better for a client demo if you have a key. |
| **K5** | Which versions are searched | Agreements: the **signed version if any, else the approved version, else the latest draft** – always labelled `SIGNED` / `APPROVED` / `DRAFT` on the citation. Superseded agreement versions are **not** searched. Managed documents: current version of `ACTIVE` documents only (archived excluded, M6). Supplier documents per M3; library to all. | Prevents the October incident (Q19) and still answers for contracts still in drafting – visibly marked. |
| **K6** | MCP authentication and transport | **stdio** server (`backend/mcp_server/`, official `mcp` Python SDK – dependency) for Claude Desktop / Claude Code. Signs in through `POST /auth/login` with `NORTHSTAR_EMAIL` / `NORTHSTAR_PASSWORD` from its env (never committed), re-logs in on 401 (JWT is 15 min), sends `X-Northstar-Client: mcp` on every call. **No direct database access.** | One authorization barrier for UI, API, RAG and MCP (slide 7, Q73). The MCP server can do nothing the same user cannot do in the UI. |
| **K7** | MCP action tool | One action: **`start_renewal(contract_ref, reason, confirm=false)`** – without `confirm=true` returns a preview of exactly what will happen and changes nothing; with `confirm=true` calls `POST /review-cycles` (`purpose=RENEWAL`), which only opens an `OPEN` draft cycle – reviewers, submission and decisions stay with people in the UI. | Brief's `create_review_task`; Q72 "a person confirms before anything is changed"; cannot approve or decide anything. |

**Dependencies to approve (CLAUDE.md):** `pgvector`, `fastembed`, `mcp`; optional `anthropic`. Docker image change per K1.

ADRs to add: **ADR-0015 RAG retrieval, versions and citations** (K1–K5), **ADR-0016 MCP server, authentication and confirmation gate** (K6–K7).

## 4. Data model, API & UI contract

### 4.1 Migration `0016_document_chunks_and_rag.py`

- If `vector` is in `pg_available_extensions`: `CREATE EXTENSION IF NOT EXISTS vector`.
- Table `document_chunks`: `id`, `document_text_id` FK → `document_texts` (CASCADE), `source_kind`, `contract_version_id` NULL, `document_version_id` NULL (same CHECK as `document_texts`), `chunk_index`, `page_no` NULL, `section` NULL, `text` (≤ ~1,000 chars), `embedding vector(384)` NULL (column created only when the extension exists), `embedding_model` NULL, `created_at`. Indexes: HNSW cosine on `embedding` (when present); trigram GIN on `text`; FKs.
- `ingest_status` (`PENDING | INDEXED | FAILED | SKIPPED`) + `ingest_error` on `contract_versions` and `document_versions`.
- Audit actions: `RAG_QUERY`, `MCP_ACTION_CONFIRMED`. Audit `details` gain an optional `client` (`"mcp"` when the request carried `X-Northstar-Client: mcp`) – set from a request-scoped context variable by a small middleware, so every existing audit event written during an MCP-originated request is attributable without touching each call site.
- Grants: `northstar_app` SELECT/INSERT/DELETE on `document_chunks`.
- Downgrade drops the table and columns; leaves the extension (harmless, may be shared).

### 4.2 Ingestion (`backend/app/knowledge/`)

- `chunk.py`: from each `document_texts` segment, ~800-character chunks with 100-character overlap, never crossing a page/section boundary, keeping `page_no` and `section`.
- `embed.py`: `Embedder` protocol; `FastEmbedEmbedder` (K2); `FakeEmbedder` for tests.
- `ingest.py`: `ingest_version(source_kind, version_id)` – replaces that version's chunks (idempotent). Called at the **end of the CC-08 extraction background task**; failure sets `ingest_status=FAILED` and never affects the upload. Superseded versions keep their chunks (history) but are excluded at query time (K5).
- `backend/scripts/ingest_all.py`: backfill for seed data; `seed.py` ends with `extract_all` then `ingest_all`.

### 4.3 Retrieval and API

`POST /api/v1/rag/query` – body `{question (3–500 chars), contract_id?, supplier_id?}` (`StrictSchema`):

```json
{
  "found": true,
  "mode": "hybrid",
  "answer": "The notice period is 90 days before the expiry date [1].",
  "answer_kind": "extractive",
  "citations": [
    {"n": 1, "source_kind": "CONTRACT_VERSION", "contract_id": "…", "contract_ref": "NS-2026-0001",
     "document_id": null, "title": "Apex IT Services – Support Renewal (Agreement)",
     "owner_label": "Apex IT Services", "version_id": "…", "version_no": 3, "version_status": "SIGNED",
     "page_no": 2, "section": "§5 Notice", "snippet": "…", "score": 0.82}
  ]
}
```

- One SQL query per mode joining `document_chunks` → version → contract/document, with **`visibility_predicate(user)` / `document_visibility_predicate(user)` and the K5 version rule in the WHERE clause** (never filter in Python after retrieval).
- `contract_id` / `supplier_id` scope must itself be visible, else 404 (same body as unknown).
- `found: false` → `answer: "This is not in the documents you can access."`, `citations: []` – identical whether the answer exists in an invisible document or nowhere (Q68: no existence leak).
- Audit `RAG_QUERY`: `question_length`, `result_count`, returned chunk ids, mode, answer_kind, `client` – **not the question text**.
- Rate limit: none (out of scope; noted in ADR).

### 4.4 MCP server (`backend/mcp_server/`)

| Tool | Calls | Returns |
|---|---|---|
| `get_contract(contract_ref)` | `GET /contracts?q=` then `GET /contracts/{id}` | Key terms, owner, dates, notice deadline, status, current version + status, open review cycle |
| `list_due_renewals(days=90)` | `GET /review-cycles/due?days=` | Contracts with notice deadline in the window and their cycle state |
| `list_my_pending_reviews()` | `GET /contracts?bucket=AWAITING_ME` | Contracts where the user owns the active review step |
| `get_supplier(supplier_code_or_name)` | `GET /suppliers?q=` then `/suppliers/{id}/overview` | Status, risk, compliance flags, visible contracts, live value per currency |
| `search_contract_documents(question, contract_ref=None)` | `POST /rag/query` | Answer + citations exactly as the API returns them |
| `start_renewal(contract_ref, reason, confirm=False)` | preview only, or `POST /review-cycles` with `Idempotency-Key` | Preview text, or the created cycle id + "Open in Northstar: <url>" |

- Every tool's description states its limits ("read-only", or "opens a draft renewal cycle only after confirm=true; cannot approve, submit or decide").
- API errors pass through unchanged (403, 404, 409, 422) as tool errors with the API `code` and message – no retries that could double an action.
- `docs/mcp/claude_desktop_config.example.json` and `docs/mcp/README.md` (setup for Claude Desktop and Claude Code, no secrets).

### 4.5 UI

- **Sidebar "Ask Northstar"** (`/ask`, all roles): question box with 4 suggested questions (Q66), answer card, numbered citation chips "Apex IT Services · Agreement v3 · Signed · §5 Notice · p.2"; chip opens `DocumentViewer` at that version (PDF opens at the page via `#page=n`). Mode badge "Hybrid" / "Keyword". "Not found" state with explanation "Only documents you can access are searched." Footer: "Answers quote your documents. Northstar's assistant never approves, signs or renews."
- **Contract page → "Ask about this contract"** (Overview tab card): same component scoped by `contract_id`.
- Answers render as text (no HTML from documents); `aria-live="polite"` for the answer region; citation chips are buttons with full accessible names; loading skeleton; keyboard-only flow.
- Design-system page `design-system/northstar/pages/ask.md`.

### 4.6 Seed and demo corpus

CC-08 seed already provides clause-bearing agreements and library documents. Add only what the golden set needs:
- C1 v2 (superseded) and v3 (signed) **differ in the notice clause** (60 vs 90 days) – proves K5.
- Delegation matrix contains the Finance threshold sentence ("above EUR 100,000 Finance review is mandatory").
- Confidential C7 attachment contains a distinctive phrase ("retainer fee of EUR 18,500 per month") – leakage fixture.

## 5. Tasks

- **T0 – Docker + migration + deps:** README/compose instructions for `pgvector/pgvector:pg17`; `0016_document_chunks_and_rag.py` (conditional extension); ORM; audit enums; `client` audit context middleware; add approved dependencies.
- **T1 – Chunking + embeddings + ingestion:** `knowledge/chunk.py`, `embed.py`, `ingest.py`; hook after extraction; `scripts/ingest_all.py`; seed additions (§4.6).
- **T2 – Retrieval + `/rag/query`:** hybrid + keyword modes, K5 version rule, visibility inside SQL, threshold, extractive answer, citations, audit.
- **T3 – Optional generated answer (K4):** `anthropic` client behind an `AnswerGenerator` protocol; citation validation; falls back to extractive on any error or missing key.
- **T4 – Leakage, version and golden tests:** §7 (mandatory before any UI).
- **T5 – MCP server + read tools:** login/re-login, client header, 5 read tools, error passthrough; unit tests with a mocked API (`httpx.MockTransport`).
- **T6 – `start_renewal` confirm gate:** preview/confirm, idempotency key, `MCP_ACTION_CONFIRMED` audit; tests.
- **T7 – UI:** Ask Northstar page, contract-scoped panel, citation chips → viewer, states, a11y.
- **T8 – Docs, OpenAPI, Postman & evidence:** ADR-0015, ADR-0016, `docs/03` (US-20 RAG, US-21 MCP), `docs/04` + regenerated openapi, `docs/05` (chunks, ER), `docs/06` (F-RAG, F-MCP flows), `docs/07` + design-system page, `docs/08` (knowledge package, MCP server diagram), `docs/09` (slide-10 checks incl. RAG/MCP denial), `docs/10` (RAG + MCP → Real; simulated: none; backlog: version compare, multi-turn), `docs/mcp/*`, Postman, README (pgvector image, model download, MCP setup, demo questions), CHANGELOG.

One commit per task: `feat(CC-10 Tn): …`, final `docs(CC-10 T8): …`.

## 6. Acceptance criteria to add – minimum

**US-20 Grounded answers with citations (`AC-20.x`)**
- "What is the notice period for the Apex IT support contract?" (as Meera) → answer cites NS-2026-0001 **v3 · SIGNED · §Notice**; v2 text ("60 days") never appears.
- Every citation carries title, owner label, version number + status, page or section, snippet.
- Question with no supporting text → `found: false`, the standard sentence, no citations.
- Daniel (Legal, SCOPED) asks for the Lexis retainer fee → identical `found: false` response as a nonsense question; no C7 ref, title, file name or snippet anywhere in the body.
- Legal user asks about the Vertex financial statement → not found; Finance user → cited answer (M3).
- Archived document text never returned (M6).
- `contract_id` scope of an invisible contract → 404 with the standard body, `PERMISSION_DENIED` audited.
- `RAG_QUERY` audit has length/count/chunk ids and no question text.
- Keyword mode (vector column absent or embedder unavailable) still returns cited answers; response shows `mode: "keyword"`.
- Generated mode (when enabled): an answer citing a number not in `citations` is rejected and the extractive answer is returned instead.

**US-21 MCP tools (`AC-21.x`)**
- Tool list contains exactly the six tools of §4.4; none approves, returns, rejects, decides, signs, uploads or changes status.
- `get_contract` for a contract the MCP user cannot see → tool error with API code `CONTRACT_NOT_FOUND`; the API audit shows `PERMISSION_DENIED` with `client: "mcp"`.
- `search_contract_documents` returns the same citations as the UI for the same user and question.
- `start_renewal` without `confirm` → preview, no cycle created, no audit write; with `confirm=true` → one `OPEN` RENEWAL cycle, `REVIEW_CYCLE_CREATED` + `MCP_ACTION_CONFIRMED` audited with `client: "mcp"`; repeat call with the same idempotency key → same cycle, no duplicate.
- `start_renewal` as a user without rights → the API's 403 passes through unchanged; on a contract with a BLOCKED supplier → 422 `SUPPLIER_BLOCKED` passes through.
- Expired token → one re-login, then success; wrong credentials → clear tool error, no retry loop.

## 7. Tests and definition of done

- Backend: `tests/test_rag_query.py`, `tests/test_rag_leakage.py` (**mandatory, written first**), `tests/test_rag_versions.py`, `tests/test_rag_golden.py` (8 questions → expected source + version; runs with `FakeEmbedder` in keyword+vector mode; a `@pytest.mark.slow` variant uses the real model when cached), `tests/test_ingest.py`, `tests/test_mcp_tools.py` (mocked API), `tests/test_mcp_confirm_gate.py` (`test_ac_20_<n>_…`, `test_ac_21_<n>_…`).
- Frontend: `AskNorthstar.test.tsx` (`it("AC-20.<n> …")`).
- Commands: `ruff check app tests seed.py scripts mcp_server`, `alembic upgrade head` + `downgrade -1` + `upgrade head`, fresh seed + `extract_all` + `ingest_all`, `pytest -v`, `npm run typecheck`, `npm run lint`, `npm test`, `npm run build`.
- Manual check: run the golden questions in the UI and in Claude Desktop via MCP as Meera and as Daniel; 375–1440 px; keyboard-only; dark mode.
- Docs: every item in `CLAUDE.md` Definition of Done (T8).

## 8. Guardrails

- **Always:** permission filter and K5 version rule inside the retrieval SQL; identical not-found response for "invisible" and "absent"; MCP only through the REST API with the user's own token; previews before any change; audit without question text.
- **Ask first:** any dependency beyond K1/K2/K6 (+ optional `anthropic`); any change to `visibility_predicate`, `document_visibility_predicate`, audit or concurrency rules; adding any MCP tool that writes.
- **Never:** let RAG or MCP approve, return, reject, decide, sign, upload, record notice or change supplier status; send document text to an external model unless `ANTHROPIC_API_KEY` is explicitly configured (document this in ADR-0015 as a data-handling decision); log questions, answers or tokens; commit MCP credentials.

## 9. If time runs out before the demo (cut in this order)

1. T3 generated answers – demo the extractive answer (still cited).
2. Contract-scoped "Ask about this contract" panel – the Ask page covers it.
3. `get_supplier` and `list_my_pending_reviews` MCP tools.
4. Vector mode – run `RAG_MODE=keyword` (still grounded and cited; say "semantic search switches on with pgvector").
**Never cut:** permission filter + leakage tests, citations with version status, not-found behaviour, `search_contract_documents` + `get_contract` + `list_due_renewals` MCP tools, `start_renewal` confirm gate.
