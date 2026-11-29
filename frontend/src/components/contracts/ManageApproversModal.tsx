import { useQuery } from "@tanstack/react-query";
import { useMemo, useRef, useState, type FormEvent } from "react";
import {
  fetchUsers,
  replaceContractApprovers,
  withRequestConcurrency,
  type Approval,
  type ApprovalInput,
  type ContractDetail,
} from "../../api";
import { isStaleVersionError, useStableIdempotencyKey } from "../../utils/concurrency";
import { formatApiError, formatApprovalStatus } from "../../utils/format";
import { ModalShell } from "../common/ModalShell";
import { Step3ApproversReview } from "./CreateContractWizard/Step3ApproversReview";
import type { ApproverRowDraft } from "./CreateContractWizard/types";

interface ManageApproversModalProps {
  contract: ContractDetail;
  onClose: () => void;
  onSaved: (approvals: Approval[]) => void;
}

function isDecided(a: Approval): boolean {
  return a.status === "DONE" || a.status === "RETURNED";
}

function toRow(a: Approval): ApproverRowDraft {
  return {
    key: a.id,
    approver_role: a.approver_role,
    approver_user_id: a.approver_user_id,
    // Decided rows are sent back as PENDING; the server keeps the recorded decision.
    status: a.status === "IN_REVIEW" ? "IN_REVIEW" : "PENDING",
    due_date: a.due_date ?? "",
  };
}

export function ManageApproversModal({ contract, onClose, onSaved }: ManageApproversModalProps) {
  const sorted = useMemo(
    () => [...contract.approvals].sort((x, y) => x.sequence - y.sequence),
    [contract.approvals],
  );
  const [rows, setRows] = useState<ApproverRowDraft[]>(() => sorted.map(toRow));
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const submittingRef = useRef(false);
  const idempotency = useStableIdempotencyKey();
  const newRowCounter = useRef(0);

  const lockedRows = useMemo(
    () =>
      new Map(
        sorted
          .filter(isDecided)
          .map((a) => [a.id, { userName: a.approver.full_name, statusLabel: formatApprovalStatus(a.status) }]),
      ),
    [sorted],
  );

  const usersQuery = useQuery({ queryKey: ["users"], queryFn: () => fetchUsers() });

  function updateRow(key: string, patch: Partial<ApproverRowDraft>) {
    if (lockedRows.has(key)) return;
    setRows((prev) => prev.map((r) => (r.key === key ? { ...r, ...patch } : r)));
    setError(null);
  }

  function removeRow(key: string) {
    if (lockedRows.has(key)) return;
    setRows((prev) => prev.filter((r) => r.key !== key));
    setError(null);
  }

  function addRow() {
    newRowCounter.current += 1;
    setRows((prev) => [
      ...prev,
      {
        key: `new-${newRowCounter.current}`,
        approver_role: "LEGAL",
        approver_user_id: "",
        status: "PENDING",
        due_date: "",
      },
    ]);
  }

  async function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (submittingRef.current) return;
    const filled = rows.filter((r) => r.approver_user_id);
    if (filled.length !== rows.length) {
      setError("Choose a user for every approver row, or remove the empty row.");
      return;
    }
    const todayIso = new Date().toISOString().slice(0, 10);
    const existingDueById = new Map(sorted.map((a) => [a.id, a.due_date ?? ""]));
    const pastDueRow = filled.find(
      (r) =>
        !lockedRows.has(r.key) &&
        r.due_date &&
        r.due_date < todayIso &&
        existingDueById.get(r.key) !== r.due_date,
    );
    if (pastDueRow) {
      setError("Approver due date cannot be in the past.");
      return;
    }
    const afterNoticeRow =
      contract.notice_deadline >= todayIso
        ? filled.find(
            (r) =>
              !lockedRows.has(r.key) &&
              r.due_date &&
              r.due_date > contract.notice_deadline &&
              existingDueById.get(r.key) !== r.due_date,
          )
        : undefined;
    if (afterNoticeRow) {
      setError("Approver due date cannot be after the contract notice deadline.");
      return;
    }
    const payload: ApprovalInput[] = filled.map((r, idx) => ({
      approver_user_id: r.approver_user_id,
      approver_role: r.approver_role,
      sequence: idx + 1,
      status: r.status,
      due_date: r.due_date || undefined,
    }));

    submittingRef.current = true;
    setSubmitting(true);
    setError(null);
    try {
      const key = idempotency.getKeyFor({ id: contract.id, version: contract.version, payload });
      const saved = await withRequestConcurrency(
        { idempotencyKey: key, ifMatch: contract.version ?? null },
        () => replaceContractApprovers(contract.id, payload),
      );
      idempotency.clearKey();
      onSaved(saved);
    } catch (err: unknown) {
      setError(
        isStaleVersionError(err)
          ? "This contract was changed by someone else. Close this dialog and reopen it to see the latest approvers."
          : formatApiError(err, "Failed to save approvers."),
      );
    } finally {
      submittingRef.current = false;
      setSubmitting(false);
    }
  }

  return (
    <ModalShell title={`Manage approvers · ${contract.contract_ref}`} onClose={onClose} widthClass="max-w-4xl">
      <Step3ApproversReview
        createdContract={contract}
        step3Error={error}
        approvers={rows}
        allUsers={usersQuery.data ?? []}
        step3Submitting={submitting}
        updateApproverRow={updateRow}
        removeApproverRow={removeRow}
        addApproverRow={addRow}
        onSubmit={handleSubmit}
        onFinishWithoutApprovers={onClose}
        submitLabel="Save approvers"
        secondaryLabel="Cancel"
        lockedRows={lockedRows}
      />
    </ModalShell>
  );
}
