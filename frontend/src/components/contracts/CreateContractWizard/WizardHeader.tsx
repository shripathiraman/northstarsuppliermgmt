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
    <div className="border-b border-(--color-border) px-6 py-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-(--color-foreground)">
            Contract Creation
          </h1>
          <p className="mt-0.5 text-xs text-(--color-muted-foreground)">
            Create a supplier agreement, upload the initial document, and
            assign reviewers.
          </p>
        </div>
        {createdContract && (
          <span className="rounded-sm border border-(--color-success-border) bg-(--color-success-bg) px-3 py-1 text-xs font-semibold text-(--color-success-fg)">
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
              className={`flex items-center gap-2.5 rounded-sm border px-3.5 py-2.5 text-xs font-semibold ${
                isCurrent
                  ? "border-(--color-accent) bg-(--color-accent-subtle) text-(--color-accent-text)"
                  : isDone
                    ? "border-(--color-success-border) bg-(--color-success-bg) text-(--color-success-fg)"
                    : "border-(--color-border) bg-(--color-surface-subtle) text-(--color-muted-foreground)"
              }`}
            >
              <span
                className={`grid h-5 w-5 shrink-0 place-items-center rounded-sm text-[11px] font-bold ${
                  isCurrent
                    ? "bg-(--color-accent) text-(--color-on-accent)"
                    : isDone
                      ? "bg-(--color-success-fg) text-(--color-on-primary)"
                      : "bg-(--color-muted) text-(--color-muted-foreground)"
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
