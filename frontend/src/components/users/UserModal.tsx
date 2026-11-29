import { useQueryClient } from "@tanstack/react-query";
import { X } from "lucide-react";
import { useRef, useState, type FormEvent } from "react";
import {
  createAdminUser,
  isApiError,
  updateAdminUser,
  withRequestConcurrency,
  type AdminUser,
  type UserRole,
} from "../../api";
import { isStaleVersionError, useStableIdempotencyKey } from "../../utils/concurrency";
import { formatApiError, formatUserRole } from "../../utils/format";
import {
  getFieldInputClass,
  validateEmailFormat,
  validateRequiredField,
} from "../../utils/validation";
import { FieldError } from "../common/FieldError";

export const USER_ROLE_OPTIONS: UserRole[] = [
  "PROCUREMENT",
  "LEGAL",
  "FINANCE",
  "SECURITY",
  "BUSINESS_OWNER",
  "ADMIN",
];

interface UserModalProps {
  user?: AdminUser;
  currentUserId: string;
  onClose: () => void;
  onSaved: (saved: AdminUser) => void;
}

export function UserModal({
  user,
  currentUserId,
  onClose,
  onSaved,
}: UserModalProps) {
  const isEditing = user !== undefined;
  const isSelf = user?.id === currentUserId;
  const queryClient = useQueryClient();

  const [fullName, setFullName] = useState(user?.full_name ?? "");
  const [fullNameError, setFullNameError] = useState<string | null>(null);
  const [email, setEmail] = useState(user?.email ?? "");
  const [role, setRole] = useState<UserRole>(user?.role ?? "BUSINESS_OWNER");
  const [department, setDepartment] = useState(user?.department ?? "");
  const [password, setPassword] = useState("");
  const [passwordError, setPasswordError] = useState<string | null>(null);
  const [active, setActive] = useState(user?.active ?? true);
  const [emailError, setEmailError] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const submittingRef = useRef(false);
  const { getKeyFor, clearKey } = useStableIdempotencyKey();

  function validatePassword(val: string): string | null {
    if (!isEditing) {
      if (!val) {
        return "Initial password is required.";
      }
      if (!val.trim()) {
        return "Password cannot be blank.";
      }
      if (val.length < 8) {
        return "Initial password must be at least 8 characters.";
      }
      return null;
    }
    if (val.length > 0 && !val.trim()) {
      return "Password cannot be blank.";
    }
    if (val.length > 0 && val.length < 8) {
      return "New password must be at least 8 characters.";
    }
    return null;
  }

  async function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (submittingRef.current) return;
    setErrorMsg(null);

    const trimmedName = fullName.trim();
    const nextNameError = validateRequiredField(fullName, "Full name", {
      minLength: 2,
    });
    const nextEmailError = validateEmailFormat(email, {
      required: true,
      label: "Work email",
    });
    const nextPasswordError = validatePassword(password);

    setFullNameError(nextNameError);
    setEmailError(nextEmailError);
    setPasswordError(nextPasswordError);

    if (nextNameError || nextEmailError || nextPasswordError) {
      return;
    }

    const fallbackMsg = isEditing
      ? "Unable to update user. Please try again."
      : "Unable to create user. Please try again.";

    submittingRef.current = true;
    setSubmitting(true);
    try {
      const saved = isEditing
        ? await (() => {
            const payload = {
              full_name: trimmedName,
              email: email.trim().toLowerCase(),
              role: isSelf ? undefined : role,
              department: department.trim() || null,
              password: password ? password : undefined,
              active: isSelf ? undefined : active,
            };
            const idempotencyKey = getKeyFor({
              id: user.id,
              version: user.version,
              payload,
            });
            return withRequestConcurrency(
              { idempotencyKey, ifMatch: user.version },
              () => updateAdminUser(user.id, payload),
            );
          })()
        : await (() => {
            const payload = {
              full_name: trimmedName,
              email: email.trim().toLowerCase(),
              role,
              department: department.trim() || undefined,
              password,
              active,
            };
            const idempotencyKey = getKeyFor(payload);
            return withRequestConcurrency({ idempotencyKey }, () =>
              createAdminUser(payload),
            );
          })();

      clearKey();
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["admin-users"] }),
        queryClient.invalidateQueries({ queryKey: ["users"] }),
      ]);
      onSaved(saved);
    } catch (err: unknown) {
      if (isStaleVersionError(err)) {
        void queryClient.invalidateQueries({ queryKey: ["admin-users"] });
      }
      if (isApiError(err)) {
        const emailDetail = err.details.find((d) => d.field === "email");
        if (emailDetail) {
          setEmailError(emailDetail.issue);
          if (err.details.length > 1) {
            setErrorMsg(formatApiError(err, fallbackMsg));
          }
        } else {
          setErrorMsg(formatApiError(err, fallbackMsg));
        }
      } else {
        setErrorMsg(formatApiError(err, fallbackMsg));
      }
    } finally {
      submittingRef.current = false;
      setSubmitting(false);
    }
  }

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={isEditing ? `Edit user ${user.full_name}` : "Create new user"}
      className="fixed inset-0 z-50 flex items-center justify-center bg-[var(--color-overlay)] p-4 backdrop-blur-xs"
    >
      <div className="w-full max-w-lg rounded-[var(--radius-md)] border border-[var(--color-border)] bg-[var(--color-card)] shadow-[var(--shadow-xl)]">
        <div className="flex items-center justify-between border-b border-[var(--color-border)] px-5 py-3.5">
          <h3 className="text-base font-bold text-[var(--color-foreground)]">
            {isEditing ? `Edit User · ${user.full_name}` : "Create New User"}
          </h3>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close user modal"
            className="cursor-pointer rounded-[var(--radius-sm)] p-1 text-[var(--color-muted-foreground)] hover:bg-[var(--color-surface-subtle)] hover:text-[var(--color-foreground)] focus-visible:outline-2 focus-visible:outline-[var(--color-ring)]"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>

        <form onSubmit={handleSubmit} noValidate className="space-y-4 p-5">
          {errorMsg && (
            <div
              role="alert"
              className="rounded-[var(--radius-sm)] border border-[var(--color-danger-border)] bg-[var(--color-danger-bg)] px-3.5 py-2 text-xs font-medium text-[var(--color-danger-fg)]"
            >
              {errorMsg}
            </div>
          )}

          <div>
            <label
              htmlFor="user-full-name"
              className="block text-xs font-semibold text-[var(--color-foreground)]"
            >
              Full name *
            </label>
            <input
              id="user-full-name"
              type="text"
              required
              minLength={2}
              maxLength={120}
              value={fullName}
              aria-invalid={Boolean(fullNameError)}
              aria-describedby={
                fullNameError ? "user-full-name-error" : undefined
              }
              onChange={(e) => {
                const next = e.target.value;
                setFullName(next);
                if (fullNameError) {
                  setFullNameError(
                    validateRequiredField(next, "Full name", { minLength: 2 }),
                  );
                }
              }}
              onBlur={() =>
                setFullNameError(
                  validateRequiredField(fullName, "Full name", {
                    minLength: 2,
                  }),
                )
              }
              placeholder="Priya Nair"
              className={getFieldInputClass(Boolean(fullNameError))}
            />
            <FieldError id="user-full-name-error" message={fullNameError} />
          </div>

          <div>
            <label
              htmlFor="user-email"
              className="block text-xs font-semibold text-[var(--color-foreground)]"
            >
              Work email *
            </label>
            <input
              id="user-email"
              type="email"
              required
              maxLength={254}
              value={email}
              aria-invalid={Boolean(emailError)}
              aria-describedby={emailError ? "user-email-error" : undefined}
              onChange={(e) => {
                const next = e.target.value;
                setEmail(next);
                if (emailError) {
                  setEmailError(
                    validateEmailFormat(next, {
                      required: true,
                      label: "Work email",
                    }),
                  );
                }
              }}
              onBlur={() =>
                setEmailError(
                  validateEmailFormat(email, {
                    required: true,
                    label: "Work email",
                  }),
                )
              }
              placeholder="priya.nair@northstar.test"
              className={getFieldInputClass(Boolean(emailError))}
            />
            <FieldError id="user-email-error" message={emailError} />
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label
                htmlFor="user-role"
                className="block text-xs font-semibold text-[var(--color-foreground)]"
              >
                Role *
              </label>
              <select
                id="user-role"
                value={role}
                disabled={isSelf}
                onChange={(e) => setRole(e.target.value as UserRole)}
                className="mt-1 h-9.5 w-full rounded-[var(--radius-sm)] border border-[var(--color-border)] bg-[var(--color-card)] px-2.5 text-sm text-[var(--color-foreground)] disabled:bg-[var(--color-muted)] disabled:text-[var(--color-muted-foreground)]"
              >
                {USER_ROLE_OPTIONS.map((opt) => (
                  <option key={opt} value={opt}>
                    {formatUserRole(opt)}
                  </option>
                ))}
              </select>
              {isSelf && (
                <p className="mt-1 text-[11px] text-[var(--color-muted-foreground)]">
                  You cannot remove your own Admin role.
                </p>
              )}
            </div>

            <div>
              <label
                htmlFor="user-department"
                className="block text-xs font-semibold text-[var(--color-foreground)]"
              >
                Department
              </label>
              <input
                id="user-department"
                type="text"
                maxLength={80}
                value={department}
                onChange={(e) => setDepartment(e.target.value)}
                placeholder="Finance"
                className={getFieldInputClass(false)}
              />
            </div>
          </div>

          <div>
            <label
              htmlFor="user-password"
              className="block text-xs font-semibold text-[var(--color-foreground)]"
            >
              {isEditing ? "Reset password (optional)" : "Initial password *"}
            </label>
            <input
              id="user-password"
              type="password"
              required={!isEditing}
              minLength={8}
              maxLength={128}
              value={password}
              aria-invalid={Boolean(passwordError)}
              aria-describedby={
                passwordError ? "user-password-error" : undefined
              }
              onChange={(e) => {
                const next = e.target.value;
                setPassword(next);
                if (passwordError) {
                  setPasswordError(validatePassword(next));
                }
              }}
              onBlur={() => setPasswordError(validatePassword(password))}
              placeholder={
                isEditing
                  ? "Leave blank to keep existing password"
                  : "Minimum 8 characters"
              }
              className={getFieldInputClass(Boolean(passwordError))}
            />
            <FieldError id="user-password-error" message={passwordError} />
          </div>

          <div className="flex items-start gap-2.5 pt-1">
            <input
              id="user-active"
              type="checkbox"
              checked={active}
              disabled={isSelf}
              onChange={(e) => setActive(e.target.checked)}
              className="mt-0.5 h-4 w-4 rounded border-[var(--color-border)] text-[var(--color-primary)] disabled:opacity-60"
            />
            <div>
              <label
                htmlFor="user-active"
                className="text-xs font-semibold text-[var(--color-foreground)]"
              >
                Active account (can sign in)
              </label>
              {isSelf && (
                <p className="text-[11px] text-[var(--color-muted-foreground)]">
                  You cannot deactivate your own account.
                </p>
              )}
            </div>
          </div>

          <div className="flex justify-end gap-2.5 pt-2">
            <button
              type="button"
              onClick={onClose}
              className="h-9 cursor-pointer rounded-[var(--radius-sm)] border border-[var(--color-border)] bg-[var(--color-card)] px-4 text-xs font-semibold text-[var(--color-muted-foreground)] hover:bg-[var(--color-surface-subtle)] hover:text-[var(--color-foreground)]"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="h-9 cursor-pointer rounded-[var(--radius-sm)] bg-[var(--color-primary)] px-4 text-xs font-semibold text-[var(--color-on-primary)] transition hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {submitting
                ? "Saving..."
                : isEditing
                  ? "Save changes"
                  : "Create user"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
