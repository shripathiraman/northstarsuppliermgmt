# ADR-0018: In-app Assistant – read-only tools, model routes only, browser-held conversation

- **Status:** Accepted
- **Date:** 2026-12-05
- **Spec:** [CC-11](../specs/CC-11-assistant-chatbot.md)

## Context
Users need a conversational assistant accessible from anywhere in Northstar that can handle follow-up questions across both documents (CC-10 RAG) and live contract/supplier/review/compliance data, without risking data leakage, prompt injection, or unauthorized mutations.

## Decision
1. **Browser-memory-only conversation:** Conversation history lives in React state per tab and clears on `"New chat"`, sign-out, or reload. No server-side chat table is created.
2. **Model routes only; server executes; UI renders:** When `ANSWER_PROVIDER=groq`, `GroqRouter` (`openai/gpt-oss-120b`) receives **only** the user's own questions (up to 6), the scope type (`contract` / `supplier` / `workspace`), and the tool catalogue. Tool results, database records, document text, and assistant answers are **never** sent to `GroqRouter`.
3. **In-process read-only tools:** All 6 data tools execute existing service/repository functions as `current_user`, reusing `visibility_predicate`, `document_visibility_predicate`, and PostgreSQL RLS.
4. **Deterministic fallback:** Any Groq error, timeout, 429, unknown tool, or invalid Pydantic argument falls back to `RulesRouter` (`router: "rules"`).
5. **Strict write refusal & audit:** Any request to modify data routes to `refuse` with a client-built deep link. Every turn audits `ASSISTANT_TURN` with route, router, tool name, argument **keys** (not values), result count, and `rewrite_used` — never question or answer text.
