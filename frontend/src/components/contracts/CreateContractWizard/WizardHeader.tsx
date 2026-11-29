import { Check } from "lucide-react";
import type { ContractDetail } from "../../../api";
import type { Step } from "./types";

interface WizardHeaderProps {
  step: Step;
  createdContract: ContractDetail | null;
}

const STEPS_META: readonly { num: Step; label: string }[] = [
  { num: 1, label: "Contract Details" },
  { num: 2, label: "Initial Document" },
  { num: 3, label: "Assign Approvers" },
];

export function WizardHeader({ step, createdContract }: WizardHeaderProps) {
  return (
    <div className="border-b border-[var(--color-border)] px-6 py-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-[var(--color-foreground)]">
            Contract Creation
          </h1>
          <p className="mt-0.5 text-xs text-[var(--color-muted-foreground)]">
            Create a supplier agreement, upload the initial document, and
            assign reviewers.
          </p>
        </div>
        {createdContract && (
          <span className="rounded-[var(--radius-sm)] border border-[var(--color-success-border)] bg-[var(--color-success-bg)] px-3 py-1 text-xs font-semibold text-[var(--color-success-fg)]">
            {createdContract.contract_ref} created
          </span>
        )}
      </div>

      <ol className="mt-5 grid grid-cols-1 gap-3 sm:grid-cols-3">
        {STEPS_META.map((item) => {
          const isDone = step > item.num;
          const isCurrent = step === item.num;
          return (
            <li
              key={item.num}
              className={`flex items-center gap-2.5 rounded-[var(--radius-sm)] border px-3.5 py-2.5 text-xs font-semibold ${
                isCurrent
                  ? "border-[var(--color-accent)] bg-[var(--color-accent-subtle)] text-[var(--color-accent-text)]"
                  : isDone
                    ? "border-[var(--color-success-border)] bg-[var(--color-success-bg)] text-[var(--color-success-fg)]"
                    : "border-[var(--color-border)] bg-[var(--color-surface-subtle)] text-[var(--color-muted-foreground)]"
              }`}
            >
              <span
                className={`grid h-5 w-5 shrink-0 place-items-center rounded-[var(--radius-sm)] text-[11px] font-bold ${
                  isCurrent
                    ? "bg-[var(--color-accent)] text-[var(--color-on-accent)]"
                    : isDone
                      ? "bg-[var(--color-success-fg)] text-[var(--color-on-primary)]"
                      : "bg-[var(--color-muted)] text-[var(--color-muted-foreground)]"
                }`}
              >
                {isDone ? <Check className="h-3 w-3" /> : item.num}
              </span>
              <span>{item.label}</span>
            </li>
          );
        })}
      </ol>
    </div>
  );
}
