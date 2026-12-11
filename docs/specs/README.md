# Change specs

Every change to behaviour, data or documentation structure starts as a spec in this folder
(skill: **spec-driven-development**). Code starts only after the product owner approves the spec.

## Index

| Spec | What it changes | Status | ADRs |
|---|---|---|---|
| [CC-01](CC-01-contract-maintenance.md) | Contract maintenance: edit with after-approval rules, upload new version, manage approvers, resume setup, duplicate warning, simulated ERP | Built | 0002–0006, 0008 |
| [CC-02](CC-02-documentation-maintenance.md) | Documentation clean-up and Claude Code setup | Built | 0007 |
| [CC-03](CC-03-notifications.md) | In-app notifications, 90/60/30 reminders, Monday escalation, simulated email log | Built | 0010 |
| [CC-04](../archive/specs/CC-04-renewal-workflow-and-review-ui.md) | Renewal workflow and review UI | **Superseded** by CC-06 (archived) | 0011 |
| [CC-06](CC-06-unified-review-cycle.md) | Unified ReviewCycle: initial approval, amendment, renewal | Built | 0012 |
| [CC-07](CC-07-contract-page-and-supplier-360.md) | Contract page, filters and export, Supplier 360 and supplier lifecycle | Built | 0013 |
| [CC-08](CC-08-document-management.md) | Document management (attachments, compliance, library) and text extraction | Built | 0014 |
| [CC-10](CC-10-rag-and-mcp.md) | RAG clause search with citations, MCP server | Built | 0015–0017 |
| [CC-11](CC-11-assistant-chatbot.md) | Northstar Assistant chatbot | Built | 0018 |
| [CC-12](CC-12-portfolio-dashboard.md) | Portfolio overview dashboard (Phase 1) | Built | 0019 |
| [CC-13](CC-13-assistant-demo-fixes.md) | Assistant demo fixes | Built | – |
| [CC-14](CC-14-production-hardening.md) | Production hardening, audit Phase 1: CI, Docker, config, logging, rate limits, scheduler, security headers | Built (T1, key revocation, open) | 0020 |
| [CC-15](CC-15-audit-phase2-cleanup.md) | Audit Phase 2 cleanup: docs, indexes, dead code, user lookup | Built | – |
| [CC-18](CC-18-supplier-values-and-review-queue.md) | Supplier value accuracy, compact supplier register, readable dashboard KPIs, My reviews queue | Built; regression tests pending | – |
| CC-16 | Audit Phase 2: split `WorkspacePage` with React Router, split `reviews/service.py` | Not written yet | – |
| CC-17 | Audit Phase 2: in-house Postgres job queue for extraction and embedding | Not written yet | – |

CC-05 and CC-09 were never used.

## Naming

`CC-<nn>-<slug>.md` – two-digit running number, short kebab-case slug.
Examples: [CC-01-contract-maintenance.md](CC-01-contract-maintenance.md),
[CC-02-documentation-maintenance.md](CC-02-documentation-maintenance.md).

## Lifecycle

| Status | Meaning | Who moves it |
|---|---|---|
| **Draft** | Being written; may change freely | Author |
| **Approved** | Product owner agreed scope and decisions; build may start. Record the date in the header | Procurement product owner |
| **Built** | All tasks committed; Delivery status filled in | Engineering |
| **Verified** | Tests green, docs updated per the definition of done, review done | Engineering, checked by the product owner |

After **Approved**, only the **Delivery status** section is edited. A change of scope is a new spec
(or an explicit, dated amendment approved by the product owner).

## Required sections

| Section | Content |
|---|---|
| **Why** | The problem, with discovery answers (`Qnn`) or brief references |
| **Scope** | Table of task / item IDs, in or out of scope; explicit out-of-scope list |
| **Decisions** | Business decisions made by the product owner (each becomes or cites an ADR in [../adr/](../adr/)) |
| **Tasks** | `T0…Tn`, each small and independently testable (skill: planning-and-task-breakdown); one commit per task |
| **ACs** | New acceptance criteria with IDs to add to [../03-Acceptance-Criteria.md](../03-Acceptance-Criteria.md) – ACs live only there |
| **Tests / DoD** | Commands that must pass; test names carry the AC ID; docs to update (see [../README.md](../README.md#change--docs-to-update)) |
| **Guardrails** | What must not change; when to stop and ask |
| **Delivery status** | Per-task status, commit hash, deviations, verification results – filled in at the end |

## Template

```markdown
# CC-<nn> – <title>

> **Status:** Draft | Approved by <owner> on <date> | Built | Verified

## 0. Delivery status
| ID | Status | Commit | Notes |
|---|---|---|---|

**Deviations from this spec** – …
**Verification** – ruff, pytest, typecheck, lint, vitest results with counts.

## 1. Why
## 2. Scope
## 3. Decisions
## 4. Tasks
## 5. Acceptance criteria to add
## 6. Tests and definition of done
## 7. Guardrails
```

## Example

[CC-01-contract-maintenance.md](CC-01-contract-maintenance.md) is the reference example: Delivery status at the
top (§0) with deviations and verification, Why with `Qnn` citations, decisions A–B in §3
(recorded as [ADR-0002](../adr/0002-edit-rules-after-approval.md),
[ADR-0004](../adr/0004-confidential-unset-admin-only.md)), task list T0–T3, AC ranges, tests and guardrails.
