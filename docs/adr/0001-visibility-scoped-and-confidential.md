# ADR-0001: SCOPED visibility by default, confidential contracts restricted

## Status
Accepted (2026-11-29)

## Context
Discovery says business owners see their own division, Procurement manages assigned records, reviewers see what
is routed to them, and confidential details need separate permission (Q58). HR, legal-advisory and
sensitive-pricing agreements are confidential: only relevant owners and specifically authorized reviewers may see
them, and search and AI answers must follow the same rule (Q59, Q68). "Procurement user should not see every
confidential contract" (Q68). Unauthorized confidential access is listed as a project failure (Q07).

MVP1 started with open visibility (`ALL`) while the rule was undecided; the scoped rule was built and tested in
parallel ([01-PRD.md](../01-PRD.md) BR-7).

## Decision
1. One server setting, `VISIBILITY_MODE` = `SCOPED` (the default, set in `backend/.env.example`) or `ALL`.
2. One SQL predicate, `visibility_predicate(user)` in `backend/app/contracts/repository.py`, is applied to every
   contract read, list, search, summary count, duplicate check and write lookup.
3. Under **SCOPED** a user sees contracts they own, approve, hold the next action on, or created.
   `PROCUREMENT` additionally sees every **non-confidential** contract.
4. Under **ALL** every signed-in user sees every non-confidential contract.
5. **Confidential** contracts (`contracts.confidential = true`) are visible only to the owner, next-action owner,
   assigned approvers and creator – in both modes. Procurement does **not** bypass this.
6. `ADMIN` sees all contracts, including confidential ones.
7. A contract the user may not see returns `404 CONTRACT_NOT_FOUND` (not 403, so existence is not leaked) and
   writes a `PERMISSION_DENIED` audit event. The client cannot change the mode (`?visibility=` is ignored).

## Consequences
- RAG and MCP, when built, must reuse `visibility_predicate` so answers, file names and summaries never leak
  (Q59, Q68, Q73).
- Division-level visibility (Q58 "business owner sees contracts for their division") is **not** implemented –
  contracts have no division. Open decision OD-2 in [00](../00-Discovery-and-Problem.md#6-open-decisions).
- The code fallback in `backend/app/auth/config.py` is `ALL` when the variable is missing, so every deployment must
  set `VISIBILITY_MODE=SCOPED` explicitly (OD-9).
- Proven by AC-1.4–1.6, AC-1.13–1.18, AC-4.19, AC-8.55 and `backend/tests/test_auth_and_visibility.py`,
  `backend/tests/test_confidential_contracts.py`.

## Source
Q07, Q58, Q59, Q68, Q73; PRD BR-7 and Open Questions (decided: SCOPED by default, confidential restricted to Admin,
owner, creator and assigned approvers); D5 change, commit `8bd9fd1`.
