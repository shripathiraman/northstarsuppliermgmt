# 09 – Test evidence

Evidence for the assessment ("Testing evidence: functional flows, an unauthorized-access case, failed-action handling
and a reliable approval path" – learner brief §5; "four pass / fail checks" – Week 8 brief slide 10).
Acceptance criteria are in [03-Acceptance-Criteria.md](03-Acceptance-Criteria.md); test names carry the AC ID
([ADR-0007](adr/0007-acceptance-criteria-single-source.md)).

## 1. Latest run

This recorded run predates CC-18 (supplier value alignment, My reviews queue and layout changes). CC-18 regression tests and responsive UI checks remain pending; do not treat the counts below as verification of CC-18.

Run on **5 Dec 2026** (CC-15 audit Phase 2 cleanup, branch `feature/cc-15-audit-phase2-cleanup`), migrations up to `0019_contract_supplier_and_audit_entity_indexes` (upgrade → downgrade -1 → upgrade checked). The CC-15 run used the local development database; the clean-database run below is from CC-14 and is repeated by CI on every push.

Previous run (CC-14): **5 Dec 2026** (CC-14 production hardening, branch `feature/cc-14-production-hardening`), migrations up to `0018_assistant_turn_audit` (CC-14 adds none). The backend suite also passed on a **clean database** (fresh pgvector container → `alembic upgrade head` → `seed.py` → pytest), the same steps CI runs.

| Suite | Command | Result |
|---|---|---|
| Backend lint | `.\.venv\Scripts\ruff.exe check app tests seed.py scripts mcp_server` | ✅ All checks passed |
| Backend full suite | `..\.venv\Scripts\python.exe -m pytest -v` | ✅ **245 passed**, 0 failed (235 + 10 for CC-15) |
| Backend CC-15 suite | `..\.venv\Scripts\python.exe -m pytest tests/test_schema_indexes.py tests/test_openapi_errors.py tests/test_users_admin.py -v` | ✅ **14 passed** (AC-24.21 ×3, AC-24.22 ×5, AC-11.16, AC-11.17 and 4 existing user-admin tests; all new ones red first) |
| OpenAPI drift | `scripts\export_openapi.py` to a temp file, compared with `docs/openapi.yaml` | ✅ no drift |
| Backend CC-14 suite | `..\.venv\Scripts\python.exe -m pytest tests/test_hardening_config.py tests/test_observability.py tests/test_rate_limits.py tests/test_daily_job.py tests/test_security_headers.py -v` | ✅ **49 passed** (AC-24.1–24.20) |
| Docker stack | `docker compose up --build` (isolated project, clean volumes) | ✅ db, migrate, api, web healthy; sign-in through nginx; SPA deep link; API and SPA headers; scheduler catch-up run logged as JSON; sign-in limit keyed on the client IP behind nginx |
| Secret scan | `gitleaks git` with `.gitleaks.toml` + `.gitleaksignore`, full history | ❌ **1 finding, expected:** Groq key in `2fe11cd` stays reported until the key is revoked and the fingerprint is accepted (ADR-0020) |
| Backend CC-12 suite | `..\.venv\Scripts\python.exe -m pytest tests/test_dashboard_summary.py -v` | ✅ **21 passed** (AC-23.2–23.11, 23.14; leakage AC-23.4/23.5 written first and mutation-checked: removing `visibility_predicate` from the live-value or Needs action query makes them fail) |
| Backend CC-11 suite | `.\.venv\Scripts\python.exe -m pytest tests/test_assistant_*.py -v` | ✅ **17 passed**, 0 failed (leakage, tools, rules router, Groq router incl. AC-22.17 clause override, `/assistant/turn`) |
| Backend real-model golden eval | `.\.venv\Scripts\python.exe -m pytest tests/test_rag_golden.py -v -s` | ✅ **8 passed** (4 `FakeEmbedder` + 4 real `BAAI/bge-small-en-v1.5`) |
| Frontend typecheck | `cd frontend && npm run typecheck` | ✅ clean |
| Frontend lint | `cd frontend && npm run lint` | ✅ 0 errors, 0 warnings |
| Frontend tests | `cd frontend && npm test -- --run` | ✅ **133 passed**, 0 failed (23 files; CC-15 removed `AskNorthstar.test.tsx` with the retired Ask panel (2 tests, AC-20.1/20.3 UI half, superseded by US-22) and added the department label check to `it("AC-16.42 …")`) |
| Frontend prod build | `cd frontend && npm run build` | ✅ clean (one 976 kB chunk, unchanged; CC-16 splits it) |

### CC-10 Golden Set Evaluation (`AC-20.18`, `test_rag_golden.py`, real `BAAI/bge-small-en-v1.5`)

| Strategy | Mode | `hit@1` | `hit@5` | Threshold | Result |
|---|---|---|---|---|---|
| `structure_recursive` | `hybrid` | `7/8` | `7/8` | `hit@5 >= 7/8` | ✅ Passed |
| `structure_recursive` | `keyword` | `7/8` | `7/8` | `hit@5 >= 6/8` | ✅ Passed |
| `fixed` | `hybrid` | `7/8` | `7/8` | `hit@5 >= 6/8` | ✅ Passed |
| `fixed` | `keyword` | `7/8` | `7/8` | `hit@5 >= 6/8` | ✅ Passed |

## 2. How to run the tests

**Backend** (needs PostgreSQL with the `northstar` schema migrated and seeded – see the [README](../README.md)):

```powershell
cd backend
..\.venv\Scripts\ruff.exe check app tests seed.py scripts
..\.venv\Scripts\alembic.exe upgrade head
..\.venv\Scripts\python.exe -m pytest -v
```

Each test runs in a rolled-back transaction (seed data is never changed) with the clock frozen at
2026-11-28 10:00 CET (`backend/tests/conftest.py`).

**Frontend:**

```powershell
cd frontend
npm run typecheck
npm run lint
npm test
```

**Postman / Newman** – start the API first (`npm start` or `npm run backend` at the repo root). The collection creates
suppliers and contracts, so use a disposable or freshly seeded database:

```powershell
npx newman run postman/Northstar-MVP1.postman_collection.json
```

Every PATCH/PUT request reads the current `ETag` in a pre-request script and sends `If-Match`.

## 3. The four pass / fail checks (Week 8 brief, slide 10)

| Check | Result | Proven by |
|---|---|---|
| **Blocks self-approval** | ✅ Pass | `backend/tests/test_versions_approvers_audit.py::test_approvers_put_self_approval_duplicate_and_rbac` (owner in the approver list → `422 SELF_APPROVAL_NOT_ALLOWED`); `test_approvers_replace_removes_visibility_and_rejects_invalid_inputs` (`DONE`/`RETURNED` cannot be set on someone's behalf through `PUT`); `backend/tests/test_contract_edit_rules.py::test_ac_8_39_owner_cannot_be_changed_to_an_approver`; UI: `frontend/src/test/ContractMaintenance.test.tsx` "AC-10.29 does not offer the contract owner as an approver" |
| **Blocks restricted access, including RAG and MCP** | ✅ Pass (UI, API, RAG, PostgreSQL RLS, and MCP) | `backend/tests/test_confidential_contracts.py`, `backend/tests/test_rag_leakage.py` (confidential C7 & financial statements blocked identically to absent queries), `backend/tests/test_rag_rls.py` (`AC-20.11`–`AC-20.16`: `FORCE ROW LEVEL SECURITY` on `document_chunks`, 0 parity mismatches), `backend/tests/test_mcp_tools.py` & `test_mcp_confirm_gate.py` (`X-Northstar-Client: mcp`, `CONTRACT_NOT_FOUND` / `SUPPLIER_BLOCKED` passthrough, `confirm=True` gate) |
| **Keeps earlier document versions** | ✅ Pass | `backend/tests/test_versions_approvers_audit.py::test_version_upload_supersede_and_view_source` (next version number, earlier versions unchanged, previous approved → `SUPERSEDED`, files still viewable); `test_version_upload_holds_contract_row_lock` (concurrent uploads get distinct numbers); `test_audit_events_append_only_in_db`; UI: `frontend/src/test/DocumentViewer.test.tsx`, `frontend/src/test/WorkspacePage.test.tsx` (version history, Superseded banner) |
| **Handles rejection or missing evidence safely** | ✅ Pass | Rejection: `backend/tests/test_versions_approvers_audit.py::test_q61_approvers_put_preserves_decisions_ids_and_audits_full_diff` (`RETURNED` decision recorded with note, version and previous status); `test_q49_new_draft_resets_approvals_and_signed_upload_requires_approval` (new draft resets reviews; signed copy before approval → `422 SIGNED_COPY_REQUIRES_APPROVAL`). Missing evidence: `backend/tests/test_suppliers_and_contracts.py::test_q65_contract_status_signed_and_active_preconditions` (`REVIEWS_INCOMPLETE`, `SIGNED_COPY_REQUIRED`, `EFFECTIVE_DATE_REQUIRED`, `EFFECTIVE_DATE_IN_FUTURE`). Failed action and retry: `backend/tests/test_concurrency_and_idempotency.py` (stale `If-Match` → 409, `DOCUMENT_CHANGED`, idempotent retry after failure); `test_ac_7_27_erp_outage_returns_503` |

## 4. Traceability – AC → test

Generated on 29 Nov 2026 from the test reports by searching test names for `test_ac_<story>_<n>` (pytest) and
`AC-<story>.<n>` at the start of Vitest titles. **77 of 168 tests** are traced (39 pytest, 38 Vitest), covering 60 AC IDs (CC-03 added AC-12.1–12.9). Status is from the run in §1.

| AC | Test | Layer | Status |
|---|---|---|---|
| AC-7.22 | `backend/tests/test_setup_duplicates_erp.py::test_ac_7_22_erp_search_marks_registered_suppliers` | API (pytest) | pass |
| AC-7.23 | `backend/tests/test_setup_duplicates_erp.py::test_ac_7_23_supplier_from_erp_is_verified` | API (pytest) | pass |
| AC-7.24 | `backend/tests/test_setup_duplicates_erp.py::test_ac_7_24_manual_supplier_without_erp_is_unverified` | API (pytest) | pass |
| AC-7.25 | `backend/tests/test_setup_duplicates_erp.py::test_ac_7_25_erp_reference_must_exist` | API (pytest) | pass |
| AC-7.26 | `backend/tests/test_setup_duplicates_erp.py::test_ac_7_26_name_and_country_must_match_erp` | API (pytest) | pass |
| AC-7.27 | `backend/tests/test_setup_duplicates_erp.py::test_ac_7_27_erp_outage_returns_503` | API (pytest) | pass |
| AC-7.28 | `backend/tests/test_setup_duplicates_erp.py::test_ac_7_28_erp_lookup_is_procurement_and_admin_only` | API (pytest) | pass |
| AC-7.29 | `frontend/src/test/BacklogFeatures.test.tsx` › "AC-7.29 fills the supplier form from an ERP record" | UI (Vitest) | pass |
| AC-7.30 | `frontend/src/test/BacklogFeatures.test.tsx` › "AC-7.30 shows the ERP outage with Retry and still allows manual entry" | UI (Vitest) | pass |
| AC-7.31 | `frontend/src/test/BacklogFeatures.test.tsx` › "AC-7.31 labels suppliers without an ERP reference as Unverified" | UI (Vitest) | pass |
| AC-8.35 | `backend/tests/test_contract_edit_rules.py::test_ac_8_35_title_change_in_review_keeps_completed_reviews` | API (pytest) | pass |
| AC-8.36 | `backend/tests/test_contract_edit_rules.py::test_ac_8_36_expiry_change_in_review_resets_completed_reviews` | API (pytest) | pass |
| AC-8.36b | `backend/tests/test_contract_edit_rules.py::test_ac_8_36b_unchanged_date_value_does_not_reset_reviews` | API (pytest) | pass |
| AC-8.37 | `backend/tests/test_contract_edit_rules.py::test_ac_8_37_approved_contract_value_change_requires_amendment` | API (pytest) | pass |
| AC-8.37b | `backend/tests/test_contract_edit_rules.py::test_ac_8_37b_active_contract_expiry_change_requires_amendment` | API (pytest) | pass |
| AC-8.38 | `backend/tests/test_contract_edit_rules.py::test_ac_8_38_active_contract_next_action_is_editable` | API (pytest) | pass |
| AC-8.39 | `backend/tests/test_contract_edit_rules.py::test_ac_8_39_owner_cannot_be_changed_to_an_approver` | API (pytest) | pass |
| AC-8.40 | `backend/tests/test_contract_edit_rules.py::test_ac_8_40_procurement_cannot_remove_confidential_flag` | API (pytest) | pass |
| AC-8.41 | `backend/tests/test_contract_edit_rules.py::test_ac_8_41_admin_can_remove_confidential_flag` | API (pytest) | pass |
| AC-8.42 | `backend/tests/test_contract_edit_rules.py::test_ac_8_42_procurement_can_set_confidential_flag` | API (pytest) | pass |
| AC-8.43 | `frontend/src/test/ContractMaintenance.test.tsx` › "AC-8.43 shows Edit and Upload new version only when the user may write" | UI (Vitest) | pass |
| AC-8.44 | `frontend/src/test/ContractMaintenance.test.tsx` › "AC-8.44 sends only the changed fields with the contract version" | UI (Vitest) | pass |
| AC-8.45 | `frontend/src/test/ContractMaintenance.test.tsx` › "AC-8.45 locks dates and commercial terms on an approved contract" | UI (Vitest) | pass |
| AC-8.46 | `frontend/src/test/ContractMaintenance.test.tsx` › "AC-8.46 only an Admin can untick Confidential" | UI (Vitest) | pass |
| AC-8.47 | `frontend/src/test/ContractMaintenance.test.tsx` › "AC-8.47 asks for confirmation before resetting completed reviews" | UI (Vitest) | pass |
| AC-8.48 | `frontend/src/test/ContractMaintenance.test.tsx` › "AC-8.48 shows a reload prompt on a stale version and keeps the typed values" | UI (Vitest) | pass |
| AC-8.49 | `frontend/src/test/ContractMaintenance.test.tsx` › "AC-8.49 blocks saving with an invalid date range and sends nothing" | UI (Vitest) | pass |
| AC-8.50 | `backend/tests/test_setup_duplicates_erp.py::test_ac_8_50_new_contract_without_document_or_approvers_is_setup_incomplete` | API (pytest) | pass |
| AC-8.51 | `backend/tests/test_setup_duplicates_erp.py::test_ac_8_51_complete_or_active_contracts_are_not_setup_incomplete` | API (pytest) | pass |
| AC-8.52 | `backend/tests/test_setup_duplicates_erp.py::test_ac_8_52_duplicate_check_finds_same_supplier_and_type` | API (pytest) | pass |
| AC-8.53 | `backend/tests/test_setup_duplicates_erp.py::test_ac_8_53_duplicate_check_finds_similar_title_with_other_type` | API (pytest) | pass |
| AC-8.54 | `backend/tests/test_setup_duplicates_erp.py::test_ac_8_54_duplicate_check_ignores_expired_contracts` | API (pytest) | pass |
| AC-8.55 | `backend/tests/test_setup_duplicates_erp.py::test_ac_8_55_duplicate_check_never_reveals_confidential_contracts` | API (pytest) | pass |
| AC-8.56 | `backend/tests/test_setup_duplicates_erp.py::test_ac_8_56_duplicate_acknowledgement_is_audited` | API (pytest) | pass |
| AC-8.57 | `backend/tests/test_setup_duplicates_erp.py::test_ac_8_57_duplicate_check_is_procurement_and_admin_only` | API (pytest) | pass |
| AC-8.58 | `frontend/src/test/BacklogFeatures.test.tsx` › "AC-8.58 shows Continue setup only for an incomplete contract" | UI (Vitest) | pass |
| AC-8.59 | `frontend/src/test/BacklogFeatures.test.tsx` › "AC-8.59 marks incomplete contracts in the list" | UI (Vitest) | pass |
| AC-8.60 | `frontend/src/test/BacklogFeatures.test.tsx` › "AC-8.60 resuming without a document opens the upload step with no Back to step 1" | UI (Vitest) | pass |
| AC-8.61 | `frontend/src/test/BacklogFeatures.test.tsx` › "AC-8.61 resuming with a document opens the approvers step with existing approvers" | UI (Vitest) | pass |
| AC-8.62 | `frontend/src/test/BacklogFeatures.test.tsx` › "AC-8.62 going Back to step 1 and saving again updates the contract instead of creating another" | UI (Vitest) | pass |
| AC-8.63 | `frontend/src/test/BacklogFeatures.test.tsx` › "AC-8.63 warns about a possible duplicate and requires an acknowledgement" | UI (Vitest) | pass |
| AC-8.64 | `frontend/src/test/BacklogFeatures.test.tsx` › "AC-8.64 sends no acknowledgement when there is no possible duplicate" | UI (Vitest) | pass |
| AC-9.17 | `frontend/src/test/ContractMaintenance.test.tsx` › "AC-9.17 hides Upload new version on an ACTIVE contract but keeps Edit" | UI (Vitest) | pass |
| AC-9.18 | `frontend/src/test/ContractMaintenance.test.tsx` › "AC-9.18 warns that completed reviews reset before uploading" | UI (Vitest) | pass |
| AC-9.19 | `frontend/src/test/ContractMaintenance.test.tsx` › "AC-9.19 uploads straight away when no review would be reset" | UI (Vitest) | pass |
| AC-9.20 | `frontend/src/test/ContractMaintenance.test.tsx` › "AC-9.20 rejects an empty file with the wizard message" | UI (Vitest) | pass |
| AC-10.27 | `frontend/src/test/ContractMaintenance.test.tsx` › "AC-10.27 shows Manage approvers only when an action is provided" | UI (Vitest) | pass |
| AC-10.28 | `frontend/src/test/ContractMaintenance.test.tsx` › "AC-10.28 shows decided approvers as locked with no remove button" | UI (Vitest) | pass |
| AC-10.29 | `frontend/src/test/ContractMaintenance.test.tsx` › "AC-10.29 does not offer the contract owner as an approver" | UI (Vitest) | pass |
| AC-10.30 | `frontend/src/test/ContractMaintenance.test.tsx` › "AC-10.30 replacing a pending approver sends the full list with the version" | UI (Vitest) | pass |
| AC-10.31 | `frontend/src/test/ContractMaintenance.test.tsx` › "AC-10.31 shows the server message when a decided approver is locked" | UI (Vitest) | pass |
| AC-12.1 | `backend/tests/test_notifications.py::test_ac_12_1_assigning_pending_approver_notifies_and_logs_email` | API (pytest) | pass |
| AC-12.2 | `backend/tests/test_notifications.py::test_ac_12_2_returning_contract_notifies_owner_and_logs_email` | API (pytest) | pass |
| AC-12.3 | `backend/tests/test_notifications.py::test_ac_12_3_dedupe_key_unique_per_user` | API (pytest) | pass |
| AC-12.3 | `backend/tests/test_notifications.py::test_ac_12_3_milestone_reminders_fire_once_per_threshold` | API (pytest) | pass |
| AC-12.3 | `backend/tests/test_notifications.py::test_ac_12_3_run_reminders_endpoint_is_idempotent_and_audited` | API (pytest) | pass |
| AC-12.4 | `backend/tests/test_notifications.py::test_ac_12_4_monday_escalation_to_procurement_and_admin_weekly` | API (pytest) | pass |
| AC-12.5 | `backend/tests/test_notifications.py::test_ac_12_5_mark_read_requires_if_match_and_bumps_version` | API (pytest) | pass |
| AC-12.5 | `backend/tests/test_notifications.py::test_ac_12_5_read_all_marks_every_unread_notification` | API (pytest) | pass |
| AC-12.6 | `backend/tests/test_notifications.py::test_ac_12_6_escalation_respects_confidential_visibility` | API (pytest) | pass |
| AC-12.6 | `backend/tests/test_notifications.py::test_ac_12_6_cannot_read_other_users_notification` | API (pytest) | pass |
| AC-12.6 | `backend/tests/test_notifications.py::test_ac_12_6_notifications_hidden_when_contract_not_visible` | API (pytest) | pass |
| AC-12.6 | `backend/tests/test_notifications.py::test_ac_12_6_email_log_admin_sees_all_non_admin_sees_own` | API (pytest) | pass |
| AC-12.6 | `backend/tests/test_notifications.py::test_ac_12_6_notifications_require_authentication` | API (pytest) | pass |
| AC-12.9 | `backend/tests/test_notifications.py::test_ac_12_9_run_reminders_forbidden_for_business_owner` | API (pytest) | pass |
| AC-12.7 | `frontend/src/test/notifications.test.tsx` › "AC-12.7 shows the unread count badge on the header bell" | UI (Vitest) | pass |
| AC-12.7 | `frontend/src/test/notifications.test.tsx` › "AC-12.7 shows no badge when everything is read" | UI (Vitest) | pass |
| AC-12.7 | `frontend/src/test/notifications.test.tsx` › "AC-12.7 opens the list and closes it with Escape" | UI (Vitest) | pass |
| AC-12.7 | `frontend/src/test/notifications.test.tsx` › "AC-12.7 one-click contract link opens the contract and marks it read" | UI (Vitest) | pass |
| AC-12.7 | `frontend/src/test/notifications.test.tsx` › "AC-12.7 Mark as read sends If-Match with the notification version and refreshes" | UI (Vitest) | pass |
| AC-12.7 | `frontend/src/test/notifications.test.tsx` › "AC-12.7 Mark all as read is disabled with nothing unread and calls read-all otherwise" | UI (Vitest) | pass |
| AC-12.7 | `frontend/src/test/notifications.test.tsx` › "AC-12.7 header bell link filters the workspace to the contract and selects it" | UI (Vitest) | pass |
| AC-12.7 | `frontend/src/test/notifications.test.tsx` › "AC-12.7 shows an empty state and links to the email log" | UI (Vitest) | pass |
| AC-12.8 | `frontend/src/test/notifications.test.tsx` › "AC-12.8 renders the caller's own simulated emails for a non-admin" | UI (Vitest) | pass |
| AC-12.8 | `frontend/src/test/notifications.test.tsx` › "AC-12.8 admin sees all emails and can run reminders" | UI (Vitest) | pass |
| AC-12.8 | `frontend/src/test/notifications.test.tsx` › "AC-12.8 shows an empty state" | UI (Vitest) | pass |
| AC-12.8 | `frontend/src/test/notifications.test.tsx` › "AC-12.8 the sidebar Email log entry opens the page for every role" | UI (Vitest) | pass |
| AC-13.1 | `backend/tests/test_renewals.py::test_ac_13_1_start_renewal_on_active_c8_and_idempotency` | API (pytest) | pass |
| AC-13.2 | `backend/tests/test_renewals.py::test_ac_13_2_second_open_renewal_rejected_with_409` | API (pytest) | pass |
| AC-13.3 | `backend/tests/test_renewals.py::test_ac_13_3_start_renewal_eligibility_visibility_and_role_guards` | API (pytest) | pass |
| AC-13.4 | `backend/tests/test_renewals.py::test_ac_13_4_assign_reviewers_guards_and_notifications` | API (pytest) | pass |
| AC-13.5 | `backend/tests/test_renewals.py::test_ac_13_5_review_decision_guards_and_version_binding` | API (pytest) | pass |
| AC-13.6 | `backend/tests/test_renewals.py::test_ac_13_6_resubmit_after_return_and_r2_on_contract_approvals` | API (pytest) | pass |
| AC-13.7 | `backend/tests/test_renewals.py::test_ac_13_7_recommendation_owner_and_reviews_done_guards` | API (pytest) | pass |
| AC-13.8 | `backend/tests/test_renewals.py::test_ac_13_8_final_decision_r1_b3_renew_and_double_decision_guard` | API (pytest) | pass |
| AC-13.9 | `backend/tests/test_renewals.py::test_ac_13_9_renegotiate_and_terminate_decisions` | API (pytest) | pass |
| AC-13.10 | `backend/tests/test_renewals.py::test_ac_13_10_notice_proof_on_time_late_terminate_and_duplicate_409` | API (pytest) | pass |
| AC-13.11 | `backend/tests/test_renewals.py::test_ac_13_11_due_renewals_list_respects_visibility_and_state` | API (pytest) | pass |
| AC-13.12 | `frontend/src/test/RenewalAndReview.test.tsx` › "AC-13.12 Review panel requires reason on Return, sends If-Match on Approve, and shows recorded outcome" | UI (Vitest) | pass |
| AC-13.13 | `frontend/src/test/RenewalAndReview.test.tsx` › "AC-13.13 Review panel shows stale-version warning when renewal review version differs" | UI (Vitest) | pass |
| AC-13.14 | `frontend/src/test/RenewalAndReview.test.tsx` › "AC-13.14 RenewalSection gates actions by role and renders On time notice badge" | UI (Vitest) | pass |
| AC-16.1–16.4 | `backend/tests/test_review_cycles.py::test_ac_16_1_entry_gate_required_roles_and_open_not_awaiting_me` | API (pytest) | pass |
| AC-16.5–16.12 | `backend/tests/test_review_cycles.py::test_ac_16_5_sequential_approve_reject_admin_block_and_delegation` | API (pytest) | pass |
| AC-16.13–16.23 | `backend/tests/test_review_cycles.py::test_ac_16_13_return_resubmit_selective_rereview_and_signed_active` | API (pytest) | pass |
| AC-16.24–16.27 | `backend/tests/test_review_cycles.py::test_ac_16_24_amendment_applies_terms_and_renewal_outcome_with_notice_proof` | API (pytest) | pass |
| AC-16.28 | `backend/tests/test_notifications.py::test_ac_16_28_step_due_soon_reminder_2_days_before` | API (pytest) | pass |
| AC-16.30–16.32 | `backend/tests/test_notifications.py::test_ac_16_30_review_escalation_on_overdue_step_and_14d_notice` | API (pytest) | pass |
| AC-16.33–16.44 | `frontend/src/test/ReviewCycles.test.tsx` & `frontend/src/test/RenewalAndReview.test.tsx` | UI (Vitest) | pass |

## 5. Not yet traced

These tests pass, but their names do not carry a current AC ID yet (they were written before
[ADR-0007](adr/0007-acceptance-criteria-single-source.md)). Some pytest docstrings and Vitest titles mention AC numbers
from the older v1.1 numbering – e.g. the ALL-visibility test docstring says "AC-1.8" (now AC-1.4) and the wrong-password
Vitest title ends "(AC-1.4, AC-1.5)" (now AC-1.7) – so only titles that **start** with the AC ID are traced. Rename them to
`test_ac_…` / `it("AC-… …")` when they are next touched; renaming must not weaken a test.

| File | Tests | Test names |
|---|---|---|
| `backend/tests/test_auth_and_visibility.py` | 6 | test_login_success_and_15min_expiry; test_login_wrong_password_and_unknown_email; test_expired_jwt_rejected; test_missing_token_rejected; test_visibility_mode_all_shows_all_contracts; test_visibility_mode_scoped_counts_and_404 |
| `backend/tests/test_concurrency_and_idempotency.py` | 2 | test_q62_optimistic_locking_if_match_and_expected_version_id; test_q63_q64_q80_idempotency_keys_prevent_duplicate_writes_and_allow_retry_after_failure |
| `backend/tests/test_confidential_contracts.py` | 6 | test_confidential_contract_hidden_from_unassigned_procurement[SCOPED]; test_confidential_contract_hidden_from_unassigned_procurement[ALL]; test_confidential_contract_visible_to_admin_owner_approver_and_creator; test_confidential_flag_change_is_audited_and_enforced; test_confidential_approvers_update_denied_with_404_and_audit; test_confidential_version_upload_denied_with_404_and_audit |
| `backend/tests/test_suppliers_and_contracts.py` | 5 | test_supplier_crud_duplicates_and_rbac; test_supplier_country_iso_alpha2_validation; test_contract_create_update_and_validations; test_q65_contract_status_signed_and_active_preconditions; test_contract_category_and_source_reference |
| `backend/tests/test_users_admin.py` | 4 | test_admin_users_requires_auth_and_admin_role; test_admin_create_search_filter_and_duplicate_email; test_admin_update_user_password_audit_and_self_guardrails; test_email_format_validation_across_endpoints |
| `backend/tests/test_versions_approvers_audit.py` | 9 | test_version_upload_supersede_and_view_source; test_version_upload_negative_and_storage_errors; test_approvers_put_self_approval_duplicate_and_rbac; test_approvers_replace_removes_visibility_and_rejects_invalid_inputs; test_version_upload_holds_contract_row_lock; test_audit_events_append_only_in_db; test_failed_permission_attempts_403_and_404_are_audited; test_q49_new_draft_resets_approvals_and_signed_upload_requires_approval; test_q61_approvers_put_preserves_decisions_ids_and_audits_full_diff |
| `backend/tests/test_workspace_and_search.py` | 7 | test_workspace_summary_counts_under_all; test_list_sort_order_and_expired_last; test_bucket_boundary_dates; test_search_matching_combined_filter_and_special_chars; test_contract_detail_and_activity; test_list_pagination; test_workspace_summary_speed_with_1000_contracts |
| `frontend/src/test/App.test.tsx` | 4 | shows LoginPage immediately when no token is stored; restores signed-in session from sessionStorage when fetchMe succeeds and clears token on sign out; preserves /suppliers route across session restoration on refresh; returns to LoginPage with session notice when stored token fails validation (401) |
| `frontend/src/test/ConcurrencyAndIdempotency.test.tsx` | 3 | reuses the same Idempotency-Key across failed/retry attempts in QuickSupplierModal and rotates on field change; sends If-Match on supplier edit and displays 409 stale-version warning; propagates Idempotency-Key and ETag/If-Match across CreateContractWizard steps |
| `frontend/src/test/ContractDetail.test.tsx` | 6 | shows the category label in the subtitle; shows the legacy SharePoint link as reference only, opening in a new tab; shows no legacy link when none is recorded; never renders a non-https value as a link; shows the Confidential badge in ContractDetail only when confidential is true; shows the Confidential badge in ContractList only for confidential rows |
| `frontend/src/test/CreateContractWizard.test.tsx` | 9 | shows an inline error when expiry date is on or before start date and blocks submission; filters all dropdown fields dynamically across Step 1, Step 2, and Step 3 as the user types; displays inline errors on mandatory Contract Creation fields when entered and left blank; supports drag and drop of PDF/DOCX documents on Step 2 and rejects unsupported files; pre-fills the contract category from the supplier and sends category and source location; keeps a manually chosen category when the supplier changes; blocks submission when no category is chosen; shows Confidential checkbox when allowed and sends confidential: true when checked; hides Confidential checkbox when canSetConfidential is false |
| `frontend/src/test/DocumentViewer.test.tsx` | 3 | renders valid DOCX content inline without auto-downloading and provides a Download button; falls back cleanly with a Download file button when DOCX bytes cannot be parsed; sanitizes unsafe tags, inline handlers, and javascript URLs from DOCX HTML |
| `frontend/src/test/LoginPage.test.tsx` | 4 | submits credentials and calls onLoginSuccess (AC-1.1); renders error banner on wrong password and displays expired session notice (AC-1.4, AC-1.5); validates email format inline and displays backend email validation errors; displays inline mandatory errors when Work email or Password are left blank on blur |
| `frontend/src/test/QuickSupplierModal.test.tsx` | 5 | blocks invalid contact email format inline and surfaces backend contact_email errors; displays backend 409 duplicate supplier message via fetch and clear message when server is unreachable; lists all countries in dropdown, filters by country name or ISO code, and submits ISO alpha-2 code; displays mandatory message when country is blank and ISO error when code is wrong or rejected by API; displays inline mandatory errors when Supplier name or Category are left blank on blur |
| `frontend/src/test/SuppliersView.test.tsx` | 2 | displays full country names instead of ISO alpha-2 codes; lazily fetches each page on demand and supports changing rows per page |
| `frontend/src/test/UsersView.test.tsx` | 6 | shows Users tab only to ADMIN and opens UsersView; searches, filters by role/status, creates a user, and displays duplicate email errors; edits an existing user without overwriting password when blank and blocks self-deactivation; displays inline email format validation errors in UserModal before calling API; displays inline mandatory errors in UserModal when required fields are left blank on blur; lazily fetches user pages on demand and supports changing rows per page |
| `frontend/src/test/WorkspacePage.test.tsx` | 10 | renders tiles, auto-selects first contract, shows edge labels, and disables Review contract (AC-2.1, AC-3.2, AC-5.3..AC-5.7); toggles tile filter on and off (AC-2.3, AC-2.4); handles summary 5xx independently of contract list (AC-2.13); handles empty list and list error states (AC-3.4, AC-3.5); shows 2-char search hint and clear-search empty state (AC-4.5, AC-4.6); opens DocumentViewer for approved & superseded versions, DOCX download, and missing file 404 (AC-6.1..AC-6.6); disables View source when contract has no versions and enforces RBAC in collapsible Sidebar (AC-6.4); displays Profile icon with hover username tooltip and click popover containing name, role, and Sign out; renders centered search and separates Approvals and Recent Activity into equal-height cards; updates URL pathname on sidebar navigation, handles browser popstate, and redirects unauthorized routes |

ACs in [03](03-Acceptance-Criteria.md) without a traced test above are either covered by one of these older tests or
not automated yet; check the coverage matrix in `03` before claiming coverage.


---

## CC-08 Verification (2026-12-01)

- **Backend CC-08 suite:** `pytest tests/test_text_extraction.py tests/test_documents_api.py tests/test_documents_visibility.py tests/test_document_search.py tests/test_compliance_reminders.py -v` → **16 passed** (`AC-19.1`..`AC-19.11`).
- **Backend lint & migrations:** `ruff check app tests seed.py scripts/extract_all.py` → **All checks passed**; `alembic upgrade head` → `downgrade -1` → `upgrade head` → **pass**; `seed.py` + `scripts/extract_all.py` → **22/22 seeded versions `EXTRACTED`**.
- **Note on full backend suite:** Running the full `pytest` suite against the already-mutated local dev DB had 102 passed and 8 pre-existing baseline tests failing due to extra review cycles/notifications present in the local dev DB prior to CC-08.
- **Frontend suite:** `npm run typecheck`, `npm run lint`, `npm test` (**21 files, 114 tests passed** including `ContractDocumentsTab.test.tsx`, `SupplierDocumentsTab.test.tsx`, `Documents.test.tsx`), `npm run build` → **pass**.
