# ADR-0016: PostgreSQL Row-Level Security on `document_chunks`

- **Status:** Accepted
- **Date:** 2026-12-05
- **Spec:** [CC-10](../specs/CC-10-rag-and-mcp.md)

## Context
Application-level SQL predicates (`visibility_predicate`, `document_visibility_predicate`) protect RAG queries, but defense-in-depth requires enforcing the same authorization rules at the PostgreSQL row level so any direct query as `northstar_app` cannot read unauthorized chunks.

## Decision
1. Migration `0017_document_chunks_rls.py` enables and forces Row-Level Security (`ENABLE` + `FORCE ROW LEVEL SECURITY`) on `northstar.document_chunks`.
2. A `STABLE SECURITY DEFINER` function `northstar.can_read_document_chunk(...)` reads transaction-local `app.user_id` and `app.visibility_mode` (set via `set_config(..., true)` at the start of the retrieval transaction) and mirrors `visibility_predicate` and `document_visibility_predicate`.
3. Unset, empty, or unknown `app.user_id` returns `false` (zero rows). `northstar_app` has no `BYPASSRLS` privilege and cannot alter or disable RLS on `document_chunks`.
4. Ingestion uses Core `INSERT` without `RETURNING` so background/seed ingestion does not trigger `SELECT` RLS checks while `SELECT` remains strictly enforced.
