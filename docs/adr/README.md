# Architecture and business decision records

| ADR | Decision | Status |
|---|---|---|
| [0001](0001-visibility-scoped-and-confidential.md) | SCOPED visibility by default; confidential contracts hidden from unassigned users incl. Procurement; Admin sees all | Accepted |
| [0002](0002-edit-rules-after-approval.md) | After approval only working details change (`AMENDMENT_REQUIRED`); date/commercial edits before approval reset reviews | Accepted |
| [0003](0003-effective-date-editable-after-approval.md) | `effective_date` stays editable after approval (deviation from decision A) | Accepted |
| [0004](0004-confidential-unset-admin-only.md) | Only Admin may remove the confidential flag | Accepted |
| [0005](0005-duplicate-warning-not-block.md) | Possible duplicate contracts produce a warning, not a block | Accepted |
| [0006](0006-erp-optional-simulated-master.md) | ERP is the supplier master, optional and simulated in MVP1 | Accepted |
| [0007](0007-acceptance-criteria-single-source.md) | Acceptance criteria live only in `03`; tests carry AC IDs | Accepted |
| [0008](0008-optimistic-locking-and-idempotency.md) | `If-Match` required on updates; `Idempotency-Key` on creates | Accepted |
| [0009](0009-legacy-sharepoint-link-reference-only.md) | Legacy SharePoint link is a labelled reference, not the controlled copy | Accepted |
| [0010](0010-notifications-in-app-and-simulated-email.md) | In-app notifications + simulated email log; 90/60/30 reminders once, Monday escalation to Procurement & Admin | Accepted |
| [0011](0011-renewal-workflow-model.md) | Separate `renewal_cases`/`renewal_reviews` tables; version-bound reviews, mandatory return reason (R2), and controlled `RENEW` expiry update | Superseded by ADR-0012 |
| [0012](0012-unified-review-cycle.md) | Unified `ReviewCycle` model (`INITIAL_APPROVAL`, `AMENDMENT`, `RENEWAL`), sequential routing, required-role entry gate, selective return loop, Admin block + audited delegation | Accepted |
| [0013](0013-supplier-lifecycle-and-blocking-rules.md) | Supplier lifecycle (`ONBOARDING` → `ACTIVE`, `ACTIVE` ⇄ `BLOCKED`, `ACTIVE` ⇄ `INACTIVE`); only `ACTIVE` suppliers get new contracts; `BLOCKED` blocks amendment and renewal cycles and `RENEW`; no deactivation with live contracts | Accepted |
| [0014](0014-document-model-visibility-and-archive.md) | Managed documents (`documents`, `document_versions`, `document_files`) for contract attachments, supplier compliance and the library, next to unchanged `contract_versions`; visibility in SQL; expiry reminders; archive instead of delete; text extraction | Accepted |
| [0015](0015-rag-retrieval-versions-and-citations.md) | Hybrid pgvector + pg_trgm RAG, K5 version selection, local FastEmbed, optional Groq with confidentiality guard | Accepted |
| [0016](0016-document-chunks-row-level-security.md) | PostgreSQL Row-Level Security (`FORCE RLS`) on `document_chunks` mirroring application visibility | Accepted |
| [0017](0017-mcp-server-auth-and-confirm-gate.md) | Stdio MCP server via REST API only, `X-Northstar-Client: mcp` audit attribution, `start_renewal` confirm gate | Accepted |
| [0018](0018-in-app-assistant-read-only-tools-and-routing.md) | In-app Northstar Assistant: browser-held conversation, Groq routes only, read-only tools, deterministic fallback | Accepted |
| [0019](0019-portfolio-overview-dashboard.md) | Portfolio overview: read-only current-state figures through `visibility_predicate`, live value per currency, Notice ≤ 90 days display-only, no audit/migration | Accepted |
| [0020](0020-operational-hardening.md) | Operational hardening: in-process rate limits and daily scheduler (advisory lock), failed sign-ins in the security log, startup refuses unsafe config, gitleaks with a Groq rule | Accepted |

New ADR: copy [0000-template.md](0000-template.md).
