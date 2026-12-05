# CC-10 – Contract knowledge assistant (RAG with citations) and MCP tools

> **Status:** Approved (5 Dec 2026) – Implemented (T0–T8 complete). Rev 2 adopts the Hugging Face embedding model and the patterns of the Testleaf Week 7 **Chunking Lab** and **Security Lab**.
>
> **Supersedes:** [CC-05](CC-05-rag-and-mcp.md) (its migration/ADR numbers clash and it builds on the CC-04 renewal model replaced by CC-06).
> **Reference labs (patterns adopted, code not copied):** Chunking Lab (`chunking_lab.py` – fixed, recursive, structure-aware, semantic) and Security Lab (`common.py`, `schema.sql`, `search.py`, `test_security.py` – fastembed + pgvector + PostgreSQL Row-Level Security with a `SECURITY DEFINER` check and per-transaction `set_config('app.user_id', …)`). The lab `.env` credentials are classroom defaults and must not be copied into this repo.
> **Follows:** `CLAUDE.md` workflow (`spec-driven-development` → `planning-and-task-breakdown` → `incremental-implementation` + `test-driven-development`; `api-and-interface-design`, `fastapi-best-practices`; **`security-and-hardening` for every task** – this spec adds a new read path to all documents; `frontend-ui-engineering`, `ui-ux-pro-max`, `accessibility-engineering` for UI).
> **Depends on:** CC-08 (`document_texts` already holds page/section text for every agreement version and managed document; `pg_trgm` already enabled).
> **Demo date:** 6 Dec 2026. Build budget ~4 hours incl. the RLS barrier. Cut order in §9.
> **First commit:** commit this approved spec file before starting T0.

---

## 0. Delivery status

| ID | Status | Commit | Notes |
|---|---|---|---|
| T0 | Done | `ff0f6d4` | `0016_document_chunks_and_rag`, `DocumentChunk`, `AuditClientMiddleware`, `pgvector`/`fastembed`/`mcp` |
| T1 | Done | `a74f69a` | `knowledge/config.py`, `chunk.py`, `embed.py`, `ingest.py`, `ingest_all.py`, seed corpus updates |
| T2 | Done | `0a4d395` | Hybrid/keyword SQL retrieval, `POST /api/v1/rag/query`, `RAG_QUERY` audit |
| T3 | Done | `6cf5861` | `0017_document_chunks_rls`, `can_read_document_chunk`, RLS parity & Security Lab tests |
| T4 | Done | `7be9d9a` | Leakage, K5 version, and 8-question golden eval tests |
| T4b | Done | `7be9d9a` | `GroqAnswerGenerator` with confidential-source & citation validation guards |
| T5 | Done | `f941191` | Stdio MCP server (`backend/mcp_server/`) with 5 read tools + 401 re-login |
| T6 | Done | `f941191` | Confirm-gated `start_renewal` tool + `MCP_ACTION_CONFIRMED` audit |
| T7 | Done | `fb8d61d` | `AskNorthstarPage` (`/ask`), contract-scoped `AskPanel`, citation `DocumentViewer`, Vitest |
| T8 | Done | `aa8f393` | ADRs 0015–0017, regenerated `openapi.yaml`, MCP docs, test evidence, CHANGELOG |

**Deviations from this spec** – `GROQ_MODEL` default updated to `openai/gpt-oss-120b` (`llama-3.3-70b-versatile` retired by Groq); `HF_HUB_DISABLE_XET=1` defaulted in `FastEmbedEmbedder` to avoid Windows `hf_xet` download stalls; `northstar.delete_version_chunks` `SECURITY DEFINER` helper added in `0017` so `ingest_version` can replace chunks under `FORCE ROW LEVEL SECURITY` without loosening `SELECT` policies.
**Verification** – Fresh DB (`0001`–`0017` + `seed.py` with `BAAI/bge-small-en-v1.5`, `EXTRACTED: 22`, `INDEXED: 22`):
- Backend Ruff: `ruff check app tests seed.py scripts mcp_server` → 0 errors.
- Backend Pytest (`-m "not slow"`): **144 passed, 0 failed**.
- Real-model Golden Eval (`-m slow`, `BAAI/bge-small-en-v1.5`): **4 passed** (`structure_recursive/hybrid`: `hit@1=7/8, hit@5=7/8`; `structure_recursive/keyword`: `hit@1=7/8, hit@5=7/8`; `fixed/hybrid`: `hit@1=7/8, hit@5=7/8`; `fixed/keyword`: `hit@1=7/8, hit@5=7/8`).
- Frontend: `npm run typecheck`, `npm run lint` (0 errors, 0 warnings), `npm test -- --run` (**22 files, 116 passed**), `npm run build` clean.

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
| K-S7 | Golden question set (8 questions) with expected citations – a small eval run in pytest, reported per chunking strategy (K8) | ✅ |
| K-S8 | **Database-enforced second barrier:** PostgreSQL Row-Level Security on `document_chunks` (Security Lab pattern) in addition to the application filter | ✅ |
| – | Semantic chunking (Chunking Lab method 4) | ❌ – see K8 |
| – | Hosted embedding APIs (Hugging Face Inference API, OpenAI) | ❌ – see K2 |
| – | Multi-tenant `tenant_id` (Security Lab) | ❌ – Northstar is single-tenant |
| – | Version-comparison summaries ("what changed between v2 and v3") | ❌ backlog |
| – | Chat history / multi-turn memory | ❌ backlog |
| – | OCR of scanned PDFs | ❌ backlog (CC-08) |
| – | Any tool or answer that approves, returns, rejects, decides a renewal, records notice, signs, uploads, or changes supplier status | ❌ **never** (Q49, Q70, brief) |

## 3. Decisions – to confirm before build

**Product owner answers, 5 Dec 2026:** K2 – embeddings run on the local machine (Hugging Face model via fastembed), not a hosted API. K4 – generated answers through **Groq** (key available) instead of Anthropic. K9 – database-level permissions approved as recommended. Dependencies – add what is required (`pgvector`, `fastembed`, `mcp`); nothing else. K1, K3, K5–K8, K10 – as recommended. Port 5433 (checked 5 Dec): container `fde-pgvector`, image `pgvector/pgvector:pg17` – K1 image is already in place; **T0 must not recreate or replace the container**, only run the migration.

| ID | Question | Recommended | Why |
|---|---|---|---|
| **K1** | Vector store | **pgvector**: switch Northstar's Docker image to **`pgvector/pgvector:pg17`** (same PostgreSQL 17, same data volume, extension added). **Not** the Security Lab's `pgvector/pgvector:pg16` container: a PG16 server cannot open Northstar's PG17 data directory, and both default to port `5433` with the same `fde` credentials – only one may run. Migration creates the extension **only if available** (`pg_available_extensions`); if not, the app runs in keyword mode (K3). Python dependency `pgvector` (0.5.x; cp313 wheel confirmed). | Named in the brief; same pattern as the Security Lab. The availability check degrades instead of breaking. |
| **K2** | Embeddings | **Hugging Face model `BAAI/bge-small-en-v1.5`, run locally with `fastembed`** (ONNX Runtime) – exactly as the Security Lab's `common.py`. 384 dimensions, CPU, no API key or Hugging Face token; weights downloaded once from the Hugging Face Hub (~70 MB) into `FASTEMBED_CACHE_PATH=backend/.cache/fastembed` (git-ignored); `HF_HUB_OFFLINE=1` after the first run. Model name from `EMBED_MODEL` (default above); startup check fails if the vector length ≠ 384 (lab `embed()` check). **Passages embedded with `passage_embed`, questions with `query_embed`** (adds the BGE query instruction – materially better recall for short questions). Vectors L2-normalised; cosine distance `<=>`. Behind an `Embedder` protocol; tests use a deterministic `FakeEmbedder`. **Not** `sentence-transformers` / `langchain-huggingface` (Chunking Lab semantic method): they pull PyTorch (~1–2 GB) for the same model and the same vectors. **Not** the hosted Hugging Face Inference API: it would send contract text off the machine (Q68) and need a token. Versions confirmed on PyPI for Python 3.13 / Windows: `fastembed` 0.9.x, `onnxruntime` 1.32 (cp313 win_amd64). | Same model the labs teach; lightest runtime; no client data leaves the machine; works offline. |
| **K3** | Retrieval | **Hybrid:** vector cosine similarity (top 20) + trigram/keyword score on the same chunks (`pg_trgm`, already enabled), merged with reciprocal-rank fusion → top 5. `RAG_MODE=hybrid|keyword` (auto-falls back to `keyword` when the vector column or model is missing). Minimum score threshold → `found: false`. | Contract questions mix meaning ("how much notice?") and exact terms ("§7", "ISO 27001"); hybrid handles both. The fallback keeps the demo alive. |
| **K4** | Answer generation | **Extractive by default:** a short answer made of the best-matching passage(s) verbatim, with citation numbers. **Generated answer via Groq** when `ANSWER_PROVIDER=groq` and `GROQ_API_KEY` are set in `backend/.env` (never committed): call Groq's OpenAI-compatible endpoint `https://api.groq.com/openai/v1/chat/completions` with the existing **`httpx`** client – **no new SDK**. Model from `GROQ_MODEL`, default **`openai/gpt-oss-120b`** (Groq's production replacement; `llama-3.3-70b-versatile` was shut down on 16 Aug 2026 – do not use it); `temperature=0`, low reasoning effort, read `message.content` only, 15 s timeout. The model receives only the retrieved, permission-filtered chunks, numbered; system prompt: answer only from them, cite `[n]` for every sentence, otherwise reply exactly "Not in the documents you can access.". The server rejects any answer citing a number that was not retrieved, or containing no citation, and returns the extractive answer instead (same on timeout, 429 or any error). **Chunks from confidential contracts are never sent to Groq** – if any top-5 chunk is confidential, the answer is extractive (`answer_kind: "extractive"`, `reason: "confidential_source"`). Response carries `answer_kind` (`extractive` | `generated`) and `model`. | Offline and hallucination-free by default; Groq gives a readable generated answer for the demo. Groq is a hosted US service, so document text leaves the machine – acceptable for synthetic demo data, recorded as a data-handling decision in ADR-0015; confidential sources stay local. |
| **K5** | Which versions are searched | Agreements: the **signed version if any, else the approved version, else the latest draft** – always labelled `SIGNED` / `APPROVED` / `DRAFT` on the citation. Superseded agreement versions are **not** searched. Managed documents: current version of `ACTIVE` documents only (archived excluded, M6). Supplier documents per M3; library to all. | Prevents the October incident (Q19) and still answers for contracts still in drafting – visibly marked. |
| **K6** | MCP authentication and transport | **stdio** server (`backend/mcp_server/`, official `mcp` Python SDK – dependency) for Claude Desktop / Claude Code. Signs in through `POST /auth/login` with `NORTHSTAR_EMAIL` / `NORTHSTAR_PASSWORD` from its env (never committed), re-logs in on 401 (JWT is 15 min), sends `X-Northstar-Client: mcp` on every call. **No direct database access.** | One authorization barrier for UI, API, RAG and MCP (slide 7, Q73). The MCP server can do nothing the same user cannot do in the UI. |
| **K7** | MCP action tool | One action: **`start_renewal(contract_ref, reason, confirm=false)`** – without `confirm=true` returns a preview of exactly what will happen and changes nothing; with `confirm=true` calls `POST /review-cycles` (`purpose=RENEWAL`), which only opens an `OPEN` draft cycle – reviewers, submission and decisions stay with people in the UI. | Brief's `create_review_task`; Q72 "a person confirms before anything is changed"; cannot approve or decide anything. |

| **K8** | Chunking strategy (Chunking Lab) | **Structure-aware first, recursive inside long sections.** CC-08 already stores text per PDF page / DOCX heading section (the lab's "structure" method, with the heading kept as `section` metadata). Each segment is split with a **recursive splitter** (separators `\n\n`, `\n`, `. `, ` `; **800 chars, 100 overlap**) only when longer than 800 chars; chunks never cross a page/section boundary. Implemented in-house (~40 lines, lab `recursive()` semantics) – **no `langchain-text-splitters` dependency**. `CHUNK_STRATEGY=structure_recursive` (default) or `fixed` (lab method 1, for comparison in the eval). **No semantic chunking:** needs PyTorch, boundaries are non-deterministic across model versions, and chunks have no maximum length (lab docstring) – bad for citations and tests. Each chunk stores `chunk_strategy`. | Clause headings ("§5 Notice") are the natural unit for contract citations (Q69); recursive splitting keeps long clauses readable; fixed-size gives the eval a baseline. |
| **K9** | Where permissions are enforced (Security Lab) | **Two barriers.** (1) Application: retrieval SQL keeps `visibility_predicate` / `document_visibility_predicate` + K5 in the WHERE clause (unchanged rule source). (2) **Database: RLS on `document_chunks` with `FORCE ROW LEVEL SECURITY`**, policy `FOR SELECT USING (northstar.may_read_chunk(id))`; `may_read_chunk` is `SECURITY DEFINER`, `STABLE`, `search_path` pinned, reads `current_setting('app.user_id', true)`, **looks up the user's role itself** (never trusts a role passed by the app), and implements the same rules (Admin all; confidential → owner / next-action owner / creator / reviewer; SCOPED vs ALL from `current_setting('app.visibility_mode')`; M3 financial statements; library to all; archived excluded). The RAG repository runs `SELECT set_config('app.user_id', :uid, true), set_config('app.visibility_mode', :mode, true)` at the start of the retrieval transaction (transaction-local, like lab `search.py`). Unknown or unset user → zero rows. Ingestion keeps working through separate `FOR INSERT` / `FOR DELETE` policies for `northstar_app`. A **parity test** asserts, for every seeded user × every chunk, that RLS and the application predicate agree. | The lab's takeaway: "cosine similarity never overrides permissions" must hold even if an application query forgets the filter. The duplicated rule is the cost; the parity test is the control. **Changes access enforcement → needs explicit approval per CLAUDE.md.** |
| **K10** | Evaluation | `tests/test_rag_golden.py`: 8 questions (Q66) with the expected source, version and section; reports **hit@1 and hit@5** per `CHUNK_STRATEGY` (fixed vs structure_recursive) and per mode (keyword vs hybrid); results written to `docs/09-Test-Evidence.md`. Plus the Security Lab checks as tests (AC-20.11–20.15). | Shows the mentor measured retrieval quality, not a single happy-path demo. |

**Dependencies to approve (CLAUDE.md):** `pgvector`, `fastembed` (brings `onnxruntime`, `huggingface-hub`, `tokenizers`), `mcp`. Groq is called through the existing `httpx` (no `groq` SDK). **Not added:** `anthropic`, `groq`, `sentence-transformers`, `torch`, `langchain-*`, `python-dotenv` (settings stay in `pydantic-settings`). Docker image change per K1.

ADRs to add: **ADR-0015 RAG retrieval, embeddings, chunking, versions and citations** (K1–K5, K8, K10), **ADR-0016 Row-Level Security as second permission barrier** (K9), **ADR-0017 MCP server, authentication and confirmation gate** (K6–K7).

## 4. Data model, API & UI contract

### 4.1 Migration `0016_document_chunks_and_rag.py`

- If `vector` is in `pg_available_extensions`: `CREATE EXTENSION IF NOT EXISTS vector`.
- Table `document_chunks`: `id`, `document_text_id` FK → `document_texts` (CASCADE), `source_kind`, `contract_version_id` NULL, `document_version_id` NULL (same CHECK as `document_texts`), `chunk_index`, `page_no` NULL, `section` NULL, `text` (≤ ~1,000 chars), `chunk_strategy` (`structure_recursive | fixed`), `embedding vector(384)` NULL (column created only when the extension exists), `embedding_model` NULL, `created_at`. UNIQUE (`document_text_id`, `chunk_strategy`, `chunk_index`). Indexes: HNSW cosine (`vector_cosine_ops`) on `embedding` (when present); trigram GIN on `text`; FKs.
- **Row-Level Security (K9):** function `northstar.may_read_chunk(chunk_id uuid) RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, northstar`, owned by the migration (admin) role, `REVOKE ALL … FROM PUBLIC`, `GRANT EXECUTE … TO northstar_app`. `ALTER TABLE northstar.document_chunks ENABLE ROW LEVEL SECURITY; … FORCE ROW LEVEL SECURITY;` policies: `chunks_select FOR SELECT TO northstar_app USING (northstar.may_read_chunk(id))`, `chunks_insert FOR INSERT TO northstar_app WITH CHECK (true)`, `chunks_delete FOR DELETE TO northstar_app USING (true)`. `northstar_app` keeps **no** direct grant that bypasses RLS (`BYPASSRLS` never set). Downgrade drops policies, function and RLS.
- `ingest_status` (`PENDING | INDEXED | FAILED | SKIPPED`) + `ingest_error` on `contract_versions` and `document_versions`.
- Audit actions: `RAG_QUERY`, `MCP_ACTION_CONFIRMED`. Audit `details` gain an optional `client` (`"mcp"` when the request carried `X-Northstar-Client: mcp`) – set from a request-scoped context variable by a small middleware, so every existing audit event written during an MCP-originated request is attributable without touching each call site.
- Grants: `northstar_app` SELECT/INSERT/DELETE on `document_chunks`.
- Downgrade drops the table and columns; leaves the extension (harmless, may be shared).

### 4.2 Ingestion (`backend/app/knowledge/`)

- `chunk.py` (K8): `structure_recursive` – segment kept whole if ≤ 800 chars, else recursive split (`\n\n` → `\n` → `. ` → ` ` → hard cut) to ≤ 800 chars with 100-char overlap; `fixed` – 800/100 sliding window (lab `fixed_size`). Never crosses a `document_texts` segment, so `page_no` and `section` are always exact. Pure functions, unit-tested on the Chunking Lab's `sample_policy.md`-style input (own fixture, not the lab file).
- `embed.py` (K2): `Embedder` protocol with `embed_passages(list[str])` and `embed_query(str)`; `FastEmbedEmbedder` (`fastembed.TextEmbedding(model_name=EMBED_MODEL, cache_dir=FASTEMBED_CACHE_PATH)`, `passage_embed` / `query_embed`, batch 32, 384-dim check, lazy singleton so the API starts without loading the model); `FakeEmbedder` (hash-based, deterministic) for tests. Settings in `app/knowledge/config.py` (`pydantic-settings`): `EMBED_MODEL`, `FASTEMBED_CACHE_PATH`, `RAG_MODE`, `CHUNK_STRATEGY`, `RAG_MIN_SCORE`.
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

- The retrieval transaction starts with `set_config('app.user_id', …, true)` and `set_config('app.visibility_mode', …, true)` (K9), then runs one SQL query per mode joining `document_chunks` → version → contract/document, with **`visibility_predicate(user)` / `document_visibility_predicate(user)` and the K5 version rule in the WHERE clause** (never filter in Python after retrieval). RLS filters the same rows again inside PostgreSQL.
- Query vector from `embed_query`; filter `chunk_strategy = CHUNK_STRATEGY`.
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

- **T0 – Migration + deps:** container `fde-pgvector` (`pgvector/pgvector:pg17`) already serves 5433 – document it in the README, do not touch Docker; `0016_document_chunks_and_rag.py` (conditional extension, table, indexes – RLS comes in T3); ORM; audit enums; `client` audit context middleware; add approved dependencies; `.cache/` in `.gitignore`.
- **T1 – Chunking + embeddings + ingestion:** `knowledge/config.py`, `chunk.py` (both strategies), `embed.py`, `ingest.py`; hook after extraction; `scripts/ingest_all.py` (`--strategy all` builds both strategies for the eval); seed additions (§4.6). First run downloads the Hugging Face model; document the expected one-time delay.
- **T2 – Retrieval + `/rag/query`:** hybrid + keyword modes, `query_embed`, K5 version rule, visibility inside SQL, threshold, extractive answer, citations, audit.
- **T3 – Row-Level Security (K9):** migration `0017_document_chunks_rls.py` (function, policies, FORCE RLS, grants); `set_config` in the retrieval transaction; RLS tests incl. the parity test and the Security Lab checks (AC-20.11–20.15). Separate migration so it can be reverted alone.
- **T4 – Leakage, version and golden tests (K10):** §7 (mandatory before any UI); write hit@1 / hit@5 per strategy and mode into `docs/09`.
- **T4b – Optional generated answer (K4):** `GroqAnswerGenerator` (httpx) behind an `AnswerGenerator` protocol; settings `ANSWER_PROVIDER`, `GROQ_API_KEY`, `GROQ_MODEL`; citation validation; confidential-source rule; falls back to extractive on any error, timeout, 429 or missing key. Tests use `httpx.MockTransport` – no network in pytest.
- **T5 – MCP server + read tools:** login/re-login, client header, 5 read tools, error passthrough; unit tests with a mocked API (`httpx.MockTransport`).
- **T6 – `start_renewal` confirm gate:** preview/confirm, idempotency key, `MCP_ACTION_CONFIRMED` audit; tests.
- **T7 – UI:** Ask Northstar page, contract-scoped panel, citation chips → viewer, states, a11y.
- **T8 – Docs, OpenAPI, Postman & evidence:** ADR-0015, ADR-0016 (RLS), ADR-0017 (MCP), `docs/03` (US-20 RAG, US-21 MCP), `docs/04` + regenerated openapi, `docs/05` (chunks, ER), `docs/06` (F-RAG, F-MCP flows), `docs/07` + design-system page, `docs/08` (knowledge package, MCP server diagram), `docs/09` (slide-10 checks incl. RAG/MCP denial), `docs/10` (RAG + MCP → Real; simulated: none; backlog: version compare, multi-turn), `docs/mcp/*`, Postman, README (pgvector image, model download, MCP setup, demo questions), CHANGELOG.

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
- Generated mode (when enabled): an answer citing a number not in `citations`, or with no citation, is rejected and the extractive answer is returned instead.
- Generated mode: when any retrieved chunk belongs to a confidential contract, no request is sent to Groq (asserted with `MockTransport`: zero calls) and the answer is extractive with `reason: "confidential_source"`.
- Groq timeout / 429 / 5xx → extractive answer, HTTP 200, no error shown to the user beyond `answer_kind: "extractive"`.

*Database barrier (K9) – the Security Lab checks, as Northstar tests:*
- AC-20.11 With `app.user_id` = Meera, `SELECT … FROM document_chunks` **with no WHERE clause** as `northstar_app` returns no chunk of confidential C7; with Admin it does.
- AC-20.12 Unknown or unset `app.user_id` → zero rows.
- AC-20.13 Revocation: remove Daniel's reviewer step on C7 → his next query sees no C7 chunk; restore → he sees them again (lab "revoke / restore" check).
- AC-20.14 Library chunks are visible to every known user (lab "shared with all" check); the Vertex financial statement only to Procurement, Finance, Admin.
- AC-20.15 Parity: for every seeded user × every chunk, RLS result = application predicate result (zero mismatches).
- AC-20.16 `northstar_app` cannot execute DDL on, or disable RLS for, `document_chunks` (permission error).
- AC-20.17 Query embeddings use `query_embed`, passages `passage_embed`; model output length ≠ 384 → startup error with a clear message.
- AC-20.18 Golden set: hit@5 ≥ 7/8 for `structure_recursive` in hybrid mode; hit@1 and hit@5 for both strategies and both modes are reported in `docs/09`.

**US-21 MCP tools (`AC-21.x`)**
- Tool list contains exactly the six tools of §4.4; none approves, returns, rejects, decides, signs, uploads or changes status.
- `get_contract` for a contract the MCP user cannot see → tool error with API code `CONTRACT_NOT_FOUND`; the API audit shows `PERMISSION_DENIED` with `client: "mcp"`.
- `search_contract_documents` returns the same citations as the UI for the same user and question.
- `start_renewal` without `confirm` → preview, no cycle created, no audit write; with `confirm=true` → one `OPEN` RENEWAL cycle, `REVIEW_CYCLE_CREATED` + `MCP_ACTION_CONFIRMED` audited with `client: "mcp"`; repeat call with the same idempotency key → same cycle, no duplicate.
- `start_renewal` as a user without rights → the API's 403 passes through unchanged; on a contract with a BLOCKED supplier → 422 `SUPPLIER_BLOCKED` passes through.
- Expired token → one re-login, then success; wrong credentials → clear tool error, no retry loop.

## 7. Tests and definition of done

- Backend: `tests/test_rag_query.py`, `tests/test_rag_leakage.py` (**mandatory, written first**), `tests/test_rag_versions.py`, `tests/test_rag_golden.py` (8 questions → expected source + version; runs with `FakeEmbedder` in keyword+vector mode; a `@pytest.mark.slow` variant uses the real Hugging Face model when cached and produces the K10 report), `tests/test_rag_rls.py` (AC-20.11–20.16; connects as `northstar_app`, sets `app.user_id` itself), `tests/test_chunking.py` (both strategies; boundaries, overlap, section/page preserved), `tests/test_ingest.py`, `tests/test_mcp_tools.py` (mocked API), `tests/test_mcp_confirm_gate.py` (`test_ac_20_<n>_…`, `test_ac_21_<n>_…`).
- Frontend: `AskNorthstar.test.tsx` (`it("AC-20.<n> …")`).
- Commands: `ruff check app tests seed.py scripts mcp_server`, `alembic upgrade head` + `downgrade -1` + `upgrade head`, fresh seed + `extract_all` + `ingest_all`, `pytest -v`, `npm run typecheck`, `npm run lint`, `npm test`, `npm run build`.
- Manual check: run the golden questions in the UI and in Claude Desktop via MCP as Meera and as Daniel; 375–1440 px; keyboard-only; dark mode.
- Docs: every item in `CLAUDE.md` Definition of Done (T8).

## 8. Guardrails

- **Always:** permission filter and K5 version rule inside the retrieval SQL; identical not-found response for "invisible" and "absent"; MCP only through the REST API with the user's own token; previews before any change; audit without question text.
- **Ask first:** any dependency beyond K1/K2/K6; any change to `visibility_predicate`, `document_visibility_predicate`, audit or concurrency rules; adding any MCP tool that writes.
- **Never:** grant `northstar_app` `BYPASSRLS` or table ownership of `document_chunks`; copy the labs' `.env` credentials or data files into the repo; add PyTorch, `sentence-transformers` or LangChain; send document text to a hosted embedding service; let RAG or MCP approve, return, reject, decide, sign, upload, record notice or change supplier status; send document text to an external model unless `ANSWER_PROVIDER=groq` is explicitly configured, and never chunks from confidential contracts (ADR-0015 data-handling decision); commit `GROQ_API_KEY`; log questions, answers or tokens; commit MCP credentials.

## 9. If time runs out before the demo (cut in this order)

1. T4b Groq generated answers – demo the extractive answer (still cited).
2. Contract-scoped "Ask about this contract" panel – the Ask page covers it.
3. `get_supplier` and `list_my_pending_reviews` MCP tools.
4. The `fixed` strategy comparison in the eval (keep `structure_recursive` only).
5. Vector mode – run `RAG_MODE=keyword` (still grounded and cited; say "semantic search switches on with pgvector").
6. RLS (T3) – only if the demo date forces it; the application filter still protects every query; record it in `docs/10` as Backlog with the reason.
**Never cut:** application permission filter + leakage tests, citations with version status, not-found behaviour, `search_contract_documents` + `get_contract` + `list_due_renewals` MCP tools, `start_renewal` confirm gate.
