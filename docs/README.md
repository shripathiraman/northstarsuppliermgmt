# Northstar documentation index

Start here to find a document, see who owns it, and know which one to update when something changes.
Each fact has **one** home. Other documents link to that home instead of copying the fact.

- Business context and the 81 discovery answers: [00-Discovery-and-Problem.md](00-Discovery-and-Problem.md)
- Business decisions: [adr/](adr/)
- Rules for Claude Code and teammates: [../CLAUDE.md](../CLAUDE.md)

## Documents

| Path | Purpose | Owner | Source of truth for | Update when |
|---|---|---|---|---|
| [../README.md](../README.md) | Setup, commands, demo walkthrough, Claude Code setup | Engineering | How to run the app and the tests; latest test counts | Commands, setup or demo steps change; after every merged change (test counts) |
| [../CLAUDE.md](../CLAUDE.md) | Instructions Claude Code reads before every task | Engineering | Workflow, coding rules, docs definition of done | A rule, command or folder changes |
| [../CHANGELOG.md](../CHANGELOG.md) | What changed, by release | Engineering | Change history in plain words | Every merged change |
| [00-Discovery-and-Problem.md](00-Discovery-and-Problem.md) | Problem, discovery method, summary of the 81 answers, open decisions | Procurement product owner | Problem statement, baselines and targets, open decisions | A discovery answer is confirmed or changed; an open decision is closed |
| [adr/](adr/) | Architecture and business decision records | Procurement product owner (business), Engineering (technical) | Why a rule is the way it is | A business or technical decision is made or reversed (new ADR; never edit an accepted one, supersede it) |
| [01-PRD.md](01-PRD.md) | Product requirements for MVP1 | Procurement product owner | Scope, business rules BR-1…BR-12, functional requirements | Scope or a business rule changes |
| [02-User-Stories.md](02-User-Stories.md) | User stories US-1…US-11 | Procurement product owner | Who needs what and why | A story is added or its intent changes (ACs go in `03`) |
| [03-Acceptance-Criteria.md](03-Acceptance-Criteria.md) | Given/When/Then criteria, seed baseline, coverage matrix | Procurement product owner | Done-ness. **The only place ACs live** ([ADR-0007](adr/0007-acceptance-criteria-single-source.md)) | Any new or changed behaviour |
| [04-API-Spec.md](04-API-Spec.md) | API narrative: endpoints, error codes, concurrency headers, examples | Engineering | Error-code catalogue and header rules | An endpoint, error code or header changes |
| [openapi.yaml](openapi.yaml) | Generated OpenAPI 3 contract | Engineering | Paths, schemas, status codes. **Generated – never edit by hand** | Any endpoint or schema change (run `backend/scripts/export_openapi.py`) |
| [05-Data-Model.md](05-Data-Model.md) | Tables, enums, Mermaid ER diagram, seed data | Engineering | Database schema and seed data | A table, column, enum, migration or seed row changes |
| [06-Flows.md](06-Flows.md) | User and system flows F1…F11 (Mermaid) | Engineering | Step order and decision points | A user flow is added or changed |
| [07-Screen-Designs.md](07-Screen-Designs.md) | Current screens with screenshots | Engineering | What each screen shows and where | A screen is added or changed |
| [08-Solution-Design.md](08-Solution-Design.md) | Architecture, components, modules | Engineering | Component and module boundaries | A component, module or integration is added |
| [09-Test-Evidence.md](09-Test-Evidence.md) | How to run tests, AC → test traceability, latest results | Engineering | Test evidence for the assessment | ACs or tests change; after each test run used as evidence |
| [10-Real-Simulated-Backlog.md](10-Real-Simulated-Backlog.md) | What is real, simulated or backlog | Procurement product owner | MVP boundaries | Something moves between real, simulated and backlog |
| [11-Environment-and-Runbook.md](11-Environment-and-Runbook.md) | Environment variables, how to run (local, Docker, cron), health checks, logs, common situations | Engineering / operations | Configuring and operating Northstar | A setting, run command, log event or limit changes |
| [specs/CC-14-production-hardening.md](specs/CC-14-production-hardening.md) | Change spec: CI, config, logging, rate limits, scheduler, security headers, Docker (audit Phase 1) | Engineering | Decisions D1–D13 and their delivery status | Only its Delivery status, once built |
| [specs/README.md](specs/README.md) | Spec template and lifecycle | Engineering | How a change spec is written | The spec process changes |
| [specs/CC-01-contract-maintenance.md](specs/CC-01-contract-maintenance.md) | Change spec: edit, upload new version, manage approvers, resume, duplicate warning, simulated ERP | Procurement product owner | Decisions A–D and their delivery status | Only its Delivery status, once built |
| [specs/CC-02-documentation-maintenance.md](specs/CC-02-documentation-maintenance.md) | Change spec: this documentation clean-up and Claude Code setup | Engineering | CC-02 tasks and delivery status | Only its Delivery status, once built |
| [specs/CC-03-notifications.md](specs/CC-03-notifications.md) | Change spec: in-app notifications, 90/60/30 reminders, Monday escalation, simulated email log | Procurement product owner | Decisions D1–D5 and their delivery status | Only its Delivery status, once built |
| [../design-system/northstar/MASTER.md](../design-system/northstar/MASTER.md) | Global design tokens and component rules (ui-ux-pro-max) | Engineering | Colours, type, spacing, components | A token or global component rule changes |
| [../design-system/northstar/pages/](../design-system/northstar/pages/) | Page rules that override MASTER | Engineering | Per-screen layout and behaviour | A screen is added or changed |
| [../postman/Northstar-MVP1.postman_collection.json](../postman/Northstar-MVP1.postman_collection.json) | API regression collection for Postman/Newman | Engineering | Scripted API checks | An endpoint, header or error code changes |
| [discovery/discovery-answers-81.txt](discovery/discovery-answers-81.txt) | Raw business-owner answers (Q01–Q81) | Procurement product owner | Discovery answers quoted as `Qnn` | Never edited; new answers go in a new file |
| [reference/](reference/) | Testleaf learner brief and Week 8 brief (PDF) | Procurement product owner | Assessment requirements ("the brief") | Never edited |
| [archive/](archive/) | Design history (pre-build mockups) | Engineering | Nothing current | Never edited |

## Change → docs to update

This is the definition of done from [CLAUDE.md](../CLAUDE.md). A change is not finished until every matching row is done.

| Change | Update |
|---|---|
| New/changed behaviour | `docs/03-Acceptance-Criteria.md` (new AC IDs + coverage matrix) and tests named after them |
| Endpoint, schema or error code | regenerate `docs/openapi.yaml`; `docs/04-API-Spec.md` tables; Postman collection |
| Table/column/migration | `docs/05-Data-Model.md` (Mermaid ER + seed tables) |
| New user flow | `docs/06-Flows.md` (Mermaid) |
| New/changed screen | `docs/07-Screen-Designs.md` + `design-system/northstar/pages/<page>.md` |
| Component/module added | `docs/08-Solution-Design.md` |
| Business decision | new ADR in `docs/adr/` (documentation-and-adrs) |
| Real/simulated/backlog shifts | `docs/10-Real-Simulated-Backlog.md` |
| Any merged change | `CHANGELOG.md`; test counts in README; `docs/09-Test-Evidence.md` if ACs changed |

## Brief checklist (Testleaf learner brief §5 "Your final GitHub submission")

| Brief asks for | Where | State |
|---|---|---|
| Discovery questions, answers, open decisions and the documented problem statement | [00-Discovery-and-Problem.md](00-Discovery-and-Problem.md), [discovery/](discovery/), [adr/](adr/) | Done |
| Agreed MVP boundaries, an architecture diagram, database schema and API design | [01-PRD.md](01-PRD.md), [10-Real-Simulated-Backlog.md](10-Real-Simulated-Backlog.md), [08-Solution-Design.md](08-Solution-Design.md), [05-Data-Model.md](05-Data-Model.md), [04-API-Spec.md](04-API-Spec.md), [openapi.yaml](openapi.yaml) | Done |
| Working application: frontend, backend, persisted data, RAG and an MCP integration | `frontend/`, `backend/`, PostgreSQL | Frontend, backend and data done; **RAG and MCP not built yet** (see [10](10-Real-Simulated-Backlog.md)) |
| Testing evidence: functional flows, an unauthorized-access case, failed-action handling and a reliable approval path | [09-Test-Evidence.md](09-Test-Evidence.md) | Done |
| README for local setup and a concise end-to-end demo walkthrough | [../README.md](../README.md) | Done |
