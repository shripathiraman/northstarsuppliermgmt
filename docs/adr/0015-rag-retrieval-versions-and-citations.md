# ADR-0015: RAG retrieval, version selection, and grounded citations

- **Status:** Accepted
- **Date:** 2026-12-05
- **Spec:** [CC-10](../specs/CC-10-rag-and-mcp.md)

## Context
Users need to ask natural-language questions across contract agreements, attachments, supplier compliance documents, and the policy library, receiving answers grounded in exact versioned clauses without leaking restricted documents or superseded versions.

## Decision
1. **Vector store & graceful fallback:** Use PostgreSQL `pgvector` (`pgvector/pgvector:pg17`, 384-dim `vector(384)` with HNSW cosine index). Migration `0016` creates the `vector` extension conditionally (`pg_available_extensions`); if absent, retrieval automatically runs in `keyword` mode using `pg_trgm`.
2. **Local embeddings:** Use `fastembed` (`BAAI/bge-small-en-v1.5`, 384 dims, CPU, cached under `backend/.cache/fastembed`) behind an `Embedder` protocol (`passage_embed` / `query_embed`). Document text never leaves the machine for embeddings.
3. **Hybrid retrieval:** Combine vector cosine top-20 and `pg_trgm` + token keyword top-20 via Reciprocal Rank Fusion (RRF) → top 5, gated by a minimum relevance threshold.
4. **Version selection (K5):** For agreements, search only the signed version if any, else the approved version, else the latest draft (`SIGNED` / `APPROVED` / `DRAFT`); superseded versions are excluded. For managed documents, search only current versions of `ACTIVE` documents (`ARCHIVED` excluded).
5. **Answer generation & confidentiality guard:** Extractive answers by default; optional Groq generation (`ANSWER_PROVIDER=groq`) strictly validates `[n]` citations and **never sends chunks from confidential contracts** to Groq (`reason: "confidential_source"`).
6. **Non-leakage & audit:** Permission predicates run inside SQL (`visibility_predicate` and `document_visibility_predicate`). Absent and unauthorized documents return the identical `"This is not in the documents you can access."` response. `RAG_QUERY` audits length, count, chunk IDs, mode, and `answer_kind` — never the question text.
