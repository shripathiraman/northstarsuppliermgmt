import { useQueryClient } from "@tanstack/react-query";
import { X } from "lucide-react";
import { useState, type FormEvent } from "react";
import {
  createAdminUser,
  isApiError,
  updateAdminUser,
  type AdminUser,
  type UserRole,
} from "../api";
import { formatApiError, formatUserRole } from "../utils/format";
import { validateEmailFormat } from "../utils/validation";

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
  const [email, setEmail] = useState(user?.email ?? "");
  const [role, setRole] = useState<UserRole>(user?.role ?? "BUSINESS_OWNER");
  const [department, setDepartment] = useState(user?.department ?? "");
  const [password, setPassword] = useState("");
  const [active, setActive] = useState(user?.active ?? true);
  const [emailError, setEmailError] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setErrorMsg(null);

    const trimmedName = fullName.trim();
    if (trimmedName.length < 2) {
      setErrorMsg("Full name must be at least 2 characters.");
      return;
    }

    const nextEmailError = validateEmailFormat(email, {
      required: true,
      label: "Work email",
    });
    if (nextEmailError) {
      setEmailError(nextEmailError);
      return;
    }
    setEmailError(null);

    if (!isEditing && password.length < 8) {
      setErrorMsg("Initial password must be at least 8 characters.");
      return;
    }
    if (isEditing && password.length > 0 && password.length < 8) {
      setErrorMsg("New password must be at least 8 characters.");
      return;
    }
    if (password && !password.trim()) {
      setErrorMsg("Password cannot be blank.");
      return;
    }

    const fallbackMsg = isEditing
      ? "Unable to update user. Please try again."
      : "Unable to create user. Please try again.";

    setSubmitting(true);
    try {
      const saved = isEditing
        ? await updateAdminUser(user.id, {
            full_name: trimmedName,
            email: email.trim().toLowerCase(),
            role: isSelf ? undefined : role,
            department: department.trim() || null,
            password: password ? password : undefined,
            active: isSelf ? undefined : active,
          })
        : await createAdminUser({
            full_name: trimmedName,
            email: email.trim().toLowerCase(),
            role,
            department: department.trim() || undefined,
            password,
            active,
          });

      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["admin-users"] }),
        queryClient.invalidateQueries({ queryKey: ["users"] }),
      ]);
      onSaved(saved);
    } catch (err: unknown) {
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
      setSubmitting(false);
    }
  }

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={isEditing ? `Edit user ${user.full_name}` : "Create new user"}
      className="fixed inset-0 z-50 flex items-center justify-center bg-[#14213d]/60 p-4 backdrop-blur-xs"
    >
      <div className="w-full max-w-lg rounded-xl border border-[#e4e7ec] bg-white shadow-2xl">
        <div className="flex items-center justify-between border-b border-[#e4e7ec] px-5 py-3.5">
          <h3 className="text-base font-bold text-[#1c2333]">
            {isEditing ? `Edit User · ${user.full_name}` : "Create New User"}
          </h3>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close user modal"
            className="rounded-lg p-1 text-[#667085] hover:bg-slate-100 hover:text-[#1c2333] focus-visible:outline-2 focus-visible:outline-[#1d4ed8]"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>

        <form onSubmit={handleSubmit} noValidate className="space-y-4 p-5">
          {errorMsg && (
            <div
              role="alert"
              className="rounded-lg bg-[#fdecea] px-3.5 py-2 text-xs font-medium text-[#b42318]"
            >
              {errorMsg}
            </div>
          )}

          <div>
            <label
              htmlFor="user-full-name"
              className="block text-xs font-semibold text-[#1c2333]"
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
              onChange={(e) => setFullName(e.target.value)}
              placeholder="Priya Nair"
              className="mt-1 h-9.5 w-full rounded-lg border border-[#d0d5dd] px-3 text-sm focus:border-[#1d4ed8] focus:outline-2 focus:outline-[#1d4ed8]/25"
            />
          </div>

          <div>
            <label
              htmlFor="user-email"
              className="block text-xs font-semibold text-[#1c2333]"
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
              onBlur={() => {
                if (email.trim().length > 0) {
                  setEmailError(
                    validateEmailFormat(email, {
                      required: true,
                      label: "Work email",
                    }),
                  );
                }
              }}
              placeholder="priya.nair@northstar.test"
              className={`mt-1 h-9.5 w-full rounded-lg border px-3 text-sm focus:outline-2 ${
                emailError
                  ? "border-[#b42318] focus:border-[#b42318] focus:outline-[#b42318]/25"
                  : "border-[#d0d5dd] focus:border-[#1d4ed8] focus:outline-[#1d4ed8]/25"
              }`}
            />
            {emailError && (
              <p
                id="user-email-error"
                role="alert"
                className="mt-1 text-xs font-medium text-[#b42318]"
              >
                {emailError}
              </p>
            )}
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label
                htmlFor="user-role"
                className="block text-xs font-semibold text-[#1c2333]"
              >
                Role *
              </label>
              <select
                id="user-role"
                value={role}
                disabled={isSelf}
                onChange={(e) => setRole(e.target.value as UserRole)}
                className="mt-1 h-9.5 w-full rounded-lg border border-[#d0d5dd] bg-white px-2.5 text-sm text-[#1c2333] disabled:bg-slate-100 disabled:text-[#667085]"
              >
                {USER_ROLE_OPTIONS.map((opt) => (
                  <option key={opt} value={opt}>
                    {formatUserRole(opt)}
                  </option>
                ))}
              </select>
              {isSelf && (
                <p className="mt-1 text-[11px] text-[#667085]">
                  You cannot remove your own Admin role.
                </p>
              )}
            </div>

            <div>
              <label
                htmlFor="user-department"
                className="block text-xs font-semibold text-[#1c2333]"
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
                className="mt-1 h-9.5 w-full rounded-lg border border-[#d0d5dd] px-3 text-sm focus:border-[#1d4ed8] focus:outline-2 focus:outline-[#1d4ed8]/25"
              />
            </div>
          </div>

          <div>
            <label
              htmlFor="user-password"
              className="block text-xs font-semibold text-[#1c2333]"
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
              onChange={(e) => setPassword(e.target.value)}
              placeholder={
                isEditing
                  ? "Leave blank to keep existing password"
                  : "Minimum 8 characters"
              }
              className="mt-1 h-9.5 w-full rounded-lg border border-[#d0d5dd] px-3 text-sm focus:border-[#1d4ed8] focus:outline-2 focus:outline-[#1d4ed8]/25"
            />
          </div>

          <div className="flex items-start gap-2.5 pt-1">
            <input
              id="user-active"
              type="checkbox"
              checked={active}
              disabled={isSelf}
              onChange={(e) => setActive(e.target.checked)}
              className="mt-0.5 h-4 w-4 rounded border-[#d0d5dd] text-[#14213d] disabled:opacity-60"
            />
            <div>
              <label
                htmlFor="user-active"
                className="text-xs font-semibold text-[#1c2333]"
              >
                Active account (can sign in)
              </label>
              {isSelf && (
                <p className="text-[11px] text-[#667085]">
                  You cannot deactivate your own account.
                </p>
              )}
            </div>
          </div>

          <div className="flex justify-end gap-2.5 pt-2">
            <button
              type="button"
              onClick={onClose}
              className="h-9 rounded-lg border border-[#e4e7ec] bg-white px-4 text-xs font-semibold text-[#475467] hover:bg-slate-50"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="h-9 rounded-lg bg-[#14213d] px-4 text-xs font-semibold text-white hover:bg-[#1f2f52] disabled:opacity-60"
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
