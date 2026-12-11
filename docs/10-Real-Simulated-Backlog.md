# 10 – Real, simulated and backlog

The brief asks each team to "explain which features are real, which are simulated and which remain on the backlog"
(learner brief §4). Discovery set the line: "Contract records, dates, approvals and permissions must really work";
"Simulate ERP supplier feed, emails and signature service"; "Test users can stand in for corporate SSO" (Q81).

State as of 11 Dec 2026 (CC-18). Update this page whenever something moves between the tables.

## Real – built, persisted in PostgreSQL, enforced by the API and tested

| Capability | What works | Source | Evidence |
|---|---|---|---|
| Contract records | Create (`DRAFT`), read, edit with after-approval rules, generated `NS-YYYY-nnnn`, `uplift`, `auto_renewal` | Q53, Q60, Q81 | AC-8.x, [ADR-0002](adr/0002-edit-rules-after-approval.md) |
| Key dates and notice deadline | Generated `notice_deadline`; Due soon / At risk / Expired buckets; Europe/Luxembourg "today" | Q51, Q52, Q32 | AC-2.6–2.11 |
| Owner and next action | Named owner, next action text/owner/due on every contract | Q02, Q45 | AC-5.1–5.3 |
| Document versions | PDF/DOCX upload, immutable versions, one approved version, earlier versions viewable, SHA-256 | Q50, Q23 | AC-6.x, AC-9.x |
| Unified ReviewCycle workflow (CC-06) | One `ReviewCycle` model across `INITIAL_APPROVAL`, `AMENDMENT`, and `RENEWAL`: explicit `Submit for review` entry gate, required-role evaluation (`LEGAL` always; `FINANCE` > `FINANCE_REVIEW_THRESHOLD`; `SECURITY` for IT/Software/Cloud), default notice-buffer due dates, sequential step execution (`Awaiting me` only on active `IN_REVIEW` step), Reviewer screen (diff card, key-terms card, role checklists, `Approve` / `Return` + category + reason / `Reject`, current-round `Recorded:` banner), selective return-resubmit loop, Admin decision block (`403 ADMIN_CANNOT_APPROVE`) + audited delegation, signed-copy auto-activation (`ACTIVE`), amendment auto-apply, renewal outcome (`RENEW`/`RENEGOTIATE`/`TERMINATE` + notice proof), 2-day pre-due reminders & <=14d/overdue escalations | Q15–Q16, Q26–Q27, Q46–Q49, Q71, CC-06 | AC-16.1–16.44, [ADR-0012](adr/0012-unified-review-cycle.md) |
| Lifecycle guards | APPROVED / SIGNED / ACTIVE need completed reviews, approved version, signed copy, effective date | Q65, Q49 | `test_q65_contract_status_signed_and_active_preconditions` |
| No self-approval | Owner cannot be a reviewer or become one; renewal final decision excludes reviewers and Admin | Q49, BR-11 | [09 §3](09-Test-Evidence.md#3-the-four-pass--fail-checks-week-8-brief-slide-10) |
| Visibility | `SCOPED` by default; 404 for invisible contracts; same predicate for lists, counts, search, duplicate check | Q58, Q73 | [ADR-0001](adr/0001-visibility-scoped-and-confidential.md) |
| Confidential contracts | Hidden from unassigned users incl. Procurement; only Admin removes the flag | Q59, Q68 | [ADR-0004](adr/0004-confidential-unset-admin-only.md) |
| Audit | Append-only events for every write, delegation, cycle round event, login, document view and failed permission attempt | Q61, Q60 | `test_audit_events_append_only_in_db`, `test_failed_permission_attempts_403_and_404_are_audited` |
| Concurrency and retries | `If-Match` (428/409), `Idempotency-Key` replay | Q62, Q63, Q64 | [ADR-0008](adr/0008-optimistic-locking-and-idempotency.md) |
| Duplicate warning | Same supplier + type / similar title, warn and record acknowledgement | Q14, Q34 | [ADR-0005](adr/0005-duplicate-warning-not-block.md) |
| Supplier management | Register, edit, deactivate; ISO country; duplicate name+country blocked | Q53, Q34 | AC-7.x |
| Resume unfinished setup | Setup incomplete badge, Continue setup, Back without second create | Q64 | AC-8.50–8.62 |
| Role-based access | Procurement/Admin write; Admin-only user management; Admin blocked from review decisions | Q60, Q57 | AC-11.x, AC-1.x, AC-16.5 |
| In-app notifications and renewal alerts (CC-03 + CC-06) | Header bell with unread badge; sequential submission, return/reject, delegation notifications; 90/60/30-day reminders; 2-day pre-due step reminders; <=14d/overdue cycle escalations; Monday escalations; visibility-scoped | Q76, OD-6 | AC-12.1–12.9, AC-16.28–16.32, [ADR-0010](adr/0010-notifications-in-app-and-simulated-email.md) |
| Workspace | Tiles, list, search, detail, View source, "Renewal open" badge | Q75, Q71 | AC-2.x–6.x, AC-13.15 |
| RAG – clause search with citations (CC-10) | Hybrid `pgvector` + `pg_trgm` retrieval, PostgreSQL `FORCE RLS` + SQL `visibility_predicate`, K5 version selection, extractive answers by default and Groq-generated answers when `ANSWER_PROVIDER=groq` (confidential sources never sent) | Q66–Q69, Q80, Q81 | AC-20.1–20.18, [ADR-0015](adr/0015-rag-retrieval-versions-and-citations.md), ADR-0016 |
| MCP tools (CC-10) | stdio MCP server (`backend/mcp_server/`) via the REST API only: 5 read tools + confirm-gated `start_renewal`; `X-Northstar-Client: mcp` audit | Q71–Q73, Q81 | AC-21.x, ADR-0017 |
| Northstar Assistant chatbot (CC-11) | Floating panel + `/ask` view, browser-held conversation, `GroqRouter` follow-up rewrite with `RulesRouter` fallback, 6 in-process read-only tools, write requests refused | Q70–Q74, Q77 | AC-22.1–22.15, [ADR-0018](adr/0018-in-app-assistant-read-only-tools-and-routing.md) |
| Supplier code / ERP ID in contract search | Search matches `SUP-nnnn` and ERP reference (CC-07, OD-4) | Q75 | AC-17.7 |
| Supplier lifecycle, risk rating and Supplier 360 (CC-07) | `ONBOARDING` / `ACTIVE` / `BLOCKED` / `INACTIVE`, risk rating, Supplier 360 page; blocked suppliers stop renewals and amendments | Q06, Q20 | AC-18.x, ADR-0013 |
| Contract page, filters, sort, CSV export, amendment register (CC-07) | `/contracts/:id` with stepper and tabs; header **Start renewal** for At risk / Due soon contracts | Q74, Q75, Q80 | AC-17.1–17.9 |
| Portfolio overview dashboard (CC-12 Phase 1) | `/overview`: live value per currency, Active, Notice ≤ 90 days, At risk, Awaiting me, In review, top-8 Needs action; all through `visibility_predicate` | Q32, Q73, Q74 | AC-23.1–23.16, ADR-0019 |
| My reviews queue (CC-18) | `/my-reviews` opens the signed-in user's active review steps and returns to the queue after contract detail; uses the existing visibility-safe Awaiting me bucket | US-25 | AC-25.1 |
| Document management and text extraction (CC-08) | Contract attachments, supplier compliance, library, versioning, archive, PDF/DOCX text extraction | Q13, Q22, Q23, Q34, Q51, Q61, Q67 | AC-19.x, ADR-0014 |
| Test baseline | 245 backend + 133 frontend automated tests recorded 5 Dec 2026 (CC-15); CC-18 regression tests pending | Q81 | [09](09-Test-Evidence.md) |

## Simulated – stands in for a real system

| Capability | How it is simulated | What the real version needs | Source |
|---|---|---|---|
| ERP supplier master | `MockErpAdapter` over `backend/data/erp_suppliers.json`; `ERP_MOCK_FAIL=true` simulates an outage | Real ERP adapter behind the same protocol; sync (OD-5) | Q55, Q56, Q81, [ADR-0006](adr/0006-erp-optional-simulated-master.md) |
| Corporate sign-in (SSO) | Seeded test users with email + password, 15-minute JWT | Corporate identity provider; roles from IT | Q57, Q81 |
| Documents | Synthetic PDF/DOCX generated by `seed.py`; uploads stored in PostgreSQL | Object storage; SharePoint during transition (legacy link only – [ADR-0009](adr/0009-legacy-sharepoint-link-reference-only.md)) | Q56, Q81 |
| Email | Every notification also writes a `SIMULATED` row to `email_log` (recipient, subject, preview, dedupe key) shown on the Email log page; no SMTP | SMTP / mail service behind the `notifications` service boundary; delivery status | Q81, Q76, [ADR-0010](adr/0010-notifications-in-app-and-simulated-email.md) |
| Reminder scheduler | **Real since CC-14:** a daily job runs reminders at `SCHEDULER_RUN_AT` (on in Docker, `SCHEDULER_ENABLED`), one runner via a Postgres advisory lock, catch-up after downtime; the `POST /notifications/run-reminders` button stays for Procurement/Admin re-runs. Still simulated: delivery (email is the `email_log` table) | A durable job queue and monitoring/alerting on missed runs | Q76, CC-03, CC-14 |
| Data | Synthetic suppliers, contracts and users; fixed "today" in tests | Migration of real records (out of v1 – Q79) | Q81, Q79 |

**Not even simulated yet**

| Capability | Today | Source |
|---|---|---|
| E-signature service | No signing step yet; a signed copy is uploaded manually with `is_signed=true`. **Planned:** a simulated signing step (product owner, 5 Dec 2026), in its own spec after CC-17 | Q24, Q81, CC-15 Q1 |
| Microsoft Teams notifications | Not built; in-app + simulated email only (CC-03, V2) | Q76, Q81 |

## Backlog – not built

| Item | Notes | Source |
|---|---|---|
| Notification preferences, mute and digests | Deferred to V2 of CC-03 | Q76 |
| Parallel multi-approver quorum | Deferred in V1 (sequential routing chosen in CC-06 D1) | CC-06 |
| Obligations and SLA tracking | Supplier duties and own commitments | Q35, Q37 |
| Certificate and insurance expiry dates | Extra tracked dates per contract | Q51, Q13 |
| Division-level visibility | Contracts have no division yet (OD-2) | Q58 |
| Supplier self-service portal | Out of scope for v1 | Q79 |
| Portfolio overview Phase 2 (CC-12) | Notice timeline, pipeline, review bottlenecks, supplier health – specified, not built | Q32, Q74 |
| Cycle-time, trend and historical reporting | Backlog – baselines are estimates today; needs snapshots | Q33, Q74, Q43 |
| OCR for scanned image-only PDFs | Backlog (`NO_TEXT` status surfaced) | CC-08 |
| Document redline / version compare | Backlog | CC-08 |
