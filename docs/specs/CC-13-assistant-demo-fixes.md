# CC-13 – Assistant demo fixes: correct contract card, clause routing, scoped suggestions

> **Status:** Approved (5 Dec 2026) – product owner approved fixes A–D in chat.
>
> **Follows:** `CLAUDE.md` workflow (`spec-driven-development` → `planning-and-task-breakdown` → `incremental-implementation` + `test-driven-development`; `frontend-ui-engineering` and `accessibility-engineering` for T1/T3).
> **Amends:** CC-11 (Northstar Assistant, US-22). No API response shape, migration, dependency, `visibility_predicate`, audit or concurrency rule changes.

## 1. Problems (seen in the app, 5 Dec 2026)

1. The assistant's contract card shows `Owner: –` and `Expiry: –` for every contract. The card reads `owner_name` and `expiry_date`, but `get_contract` returns `ContractListItemOut`, which has neither field.
2. "What is the notice period for NS-2026-0001?" returns only a contract card, not an answer. With Groq on, the AI router picks `get_contract`. `RulesRouter` already sends clause questions (notice period, liability, termination …) to `search_documents`.
3. Suggested prompts are a fixed list; inside a contract-scoped panel (e.g. NS-2026-0008) they still suggest NS-2026-0001.
4. One Vitest test (`WorkspacePage` first test) times out at the default 1 s wait in a full parallel run; it passes alone in ~0.3 s.

## 2. Decisions

- **D1 (A)** The card shows only fields the tool returns: supplier, status, notice deadline, days to notice. Owner and expiry are not added to the API (that would change the response shape).
- **D2 (B)** If the Groq router chooses `get_contract` and the question matches the existing clause hint (`_DOC_CLAUSE_HINT_RE`), the decision is rewritten to `search_documents(question=<standalone question>)`, keeping `router: "groq"`. The `get_contract` and `search_documents` tool descriptions say which one to use for clause questions. Rules routing is unchanged.
- **D3 (C)** With a contract scope, suggestions name the scoped contract ref ("What is the notice period for <ref>?", "What does <ref> say about termination?", plus "What is awaiting my review?"). Without a contract scope the current list stays, unchanged.
- **D4 (D)** That one `findByText` gets `{ timeout: 5000 }`. No assertion is removed or weakened.

## 3. Acceptance criteria (added to US-22)

- **AC-22.16 [UI] (P)** The contract card shows Supplier, Status, Notice deadline and Days to notice from the `get_contract` result; it never shows placeholder Owner/Expiry fields.
- **AC-22.17 [API] (P)** When `GroqRouter` picks `get_contract` for a clause question (e.g. "What is the notice period for NS-2026-0001?"), the turn routes to `search_documents` with the standalone question; a plain lookup ("Show contract NS-2026-0001") still routes to `get_contract`.
- **AC-22.18 [UI] (P)** With a contract scope chip active, suggested prompts name that contract's ref and none names another contract.
- **AC-22.19 [UI] (P)** Without a scope, the existing four suggestions are shown.

## 4. Tasks

| ID | Task | Test first |
|---|---|---|
| T1 | Contract card fields (D1) | `Assistant.test.tsx` AC-22.16 |
| T2 | Groq clause-question override + tool descriptions (D2) | `test_assistant_groq_router.py` AC-22.17 |
| T3 | Scope-aware suggestions (D3) | `Assistant.test.tsx` AC-22.18, AC-22.19 |
| T4 | Slow-test timeout (D4) | full `npm test` green |
| T5 | Docs: ACs + matrix, 07, `pages/ask.md`, 09, CHANGELOG, README counts, delivery status | – |

## 5. Out of scope

- Owner/expiry on the card (needs an API shape change).
- The "first click on Ask about this contract did not open the panel" report: not reproduced and no cause found in code (the button only sets `open=true`; there is no outside-click handler). Tracked as a note, not fixed.

## 0. Delivery status

| ID | Status | Commit | Notes |
|---|---|---|---|
| T1 | Done | `f5201ff` | AC-22.16 test red (no "Active"), then card fixed; status via `formatContractStatus`, date via `formatDate`. |
| T2 | Done | `071386e` | AC-22.17 clause test red, plain-lookup test green before and after. `_DOC_CLAUSE_HINT_RE` renamed `DOC_CLAUSE_HINT_RE` so `router_groq` can import it. |
| T3 | Done | `b9c12a8` | AC-22.18 red, AC-22.19 green before and after. `contractScopedPrompts(ref)`; panel passes the chip label for contract scope only. |
| T4 | Done | `f8cd5fc` | See deviation below. |
| T5 | Done | `docs(CC-13 T5)` commit | 03 (AC-22.16–22.19 + US-22 matrix row), 07 (S18), `pages/ask.md`, 09, CHANGELOG, README counts. |

**Deviations from this spec**
- T4: a single `findByText` timeout (D4) was not enough. With it, a different `WorkspacePage` test timed out at the default 1 s; that also happened without any CC-13 change. `asyncUtilTimeout` is raised to 5000 ms for all tests in `src/test/setup.ts` instead. No assertion was removed or weakened; two consecutive full runs passed.
- No change to `docs/openapi.yaml`, 04, Postman, 05, 06, 08 or 10: no endpoint, schema, table, flow or module changed. Tool descriptions are only sent to Groq.

**Verification** (5 Dec 2026)
- `ruff check app tests seed.py scripts mcp_server` ✅ · `pytest` ✅ 186 passed (184 + 2) · `npm run typecheck` ✅ · `npm run lint` ✅ · `npm test` ✅ 135 passed / 24 files (132 + 3), twice in a row · `npm run build` ✅.
