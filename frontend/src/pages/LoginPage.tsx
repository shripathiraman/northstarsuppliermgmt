import { useState, type FormEvent } from "react";
import { isApiError, login, type UserSummary } from "../api";
import { FieldError } from "../components/common/FieldError";
import { formatApiError } from "../utils/format";
import {
  getFieldInputClass,
  validateEmailFormat,
  validateRequiredField,
} from "../utils/validation";

interface LoginPageProps {
  sessionNotice: string | null;
  onLoginSuccess: (user: UserSummary) => void;
}

export function LoginPage({ sessionNotice, onLoginSuccess }: LoginPageProps) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [emailError, setEmailError] = useState<string | null>(null);
  const [passwordError, setPasswordError] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setErrorMsg(null);

    const nextEmailError = validateEmailFormat(email, {
      required: true,
      label: "Work email",
    });
    const nextPasswordError = validateRequiredField(password, "Password");
    setEmailError(nextEmailError);
    setPasswordError(nextPasswordError);
    if (nextEmailError || nextPasswordError) {
      return;
    }

    setSubmitting(true);
    try {
      const res = await login({ email: email.trim(), password });
      onLoginSuccess(res.user);
    } catch (err: unknown) {
      if (isApiError(err)) {
        const emailDetail = err.details.find((d) => d.field === "email");
        const passwordDetail = err.details.find((d) => d.field === "password");
        if (emailDetail) {
          setEmailError(emailDetail.issue);
        }
        if (passwordDetail) {
          setPasswordError(passwordDetail.issue);
        }
        const remaining = err.details.filter(
          (d) => d.field !== "email" && d.field !== "password",
        );
        if (remaining.length > 0 || (!emailDetail && !passwordDetail)) {
          setErrorMsg(
            formatApiError(err, "Unable to sign in. Please try again."),
          );
        }
      } else {
        setErrorMsg(
          formatApiError(err, "Unable to sign in. Please try again."),
        );
      }
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="grid min-h-screen place-items-center bg-[var(--color-background)] p-4 text-[var(--color-foreground)]">
      <div className="w-full max-w-[420px] rounded-[var(--radius-md)] border border-[var(--color-border)] bg-[var(--color-card)] p-8 sm:p-9">
        <div className="flex items-center gap-2.5 text-base font-bold tracking-tight text-[var(--color-foreground)]">
          <span className="grid h-7 w-7 place-items-center rounded-[var(--radius-sm)] bg-[var(--color-primary)] text-sm text-[var(--color-on-primary)]">
            ✦
          </span>
          <span>Northstar Contracts</span>
        </div>

        <h1 className="mt-6 text-2xl font-bold tracking-tight text-[var(--color-foreground)]">
          Sign in
        </h1>
        <p className="mt-1.5 text-sm text-[var(--color-muted-foreground)]">
          Supplier contract workspace – review deadlines, owners, and approved
          versions.
        </p>

        {(errorMsg || sessionNotice) && (
          <div
            role="alert"
            className="mt-5 rounded-[var(--radius-sm)] border border-[var(--color-danger-border)] bg-[var(--color-danger-bg)] px-3.5 py-2.5 text-sm font-medium text-[var(--color-danger-fg)]"
          >
            {errorMsg || sessionNotice}
          </div>
        )}

        <form onSubmit={handleSubmit} noValidate className="mt-5 space-y-4">
          <div>
            <label
              htmlFor="login-email"
              className="block text-xs font-semibold text-[var(--color-foreground)]"
            >
              Work email
            </label>
            <input
              id="login-email"
              type="email"
              required
              autoComplete="username"
              value={email}
              aria-invalid={Boolean(emailError)}
              aria-describedby={emailError ? "login-email-error" : undefined}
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
              placeholder="meera.iyer@northstar.test"
              className={getFieldInputClass(
                Boolean(emailError),
                "mt-1.5 h-10.5 w-full rounded-[var(--radius-sm)] border bg-[var(--color-card)] px-3 text-sm text-[var(--color-foreground)] placeholder:text-[var(--color-muted-foreground)] focus:outline-2 focus:outline-offset-0",
              )}
            />
            <FieldError id="login-email-error" message={emailError} />
          </div>

          <div>
            <label
              htmlFor="login-password"
              className="block text-xs font-semibold text-[var(--color-foreground)]"
            >
              Password
            </label>
            <input
              id="login-password"
              type="password"
              required
              autoComplete="current-password"
              value={password}
              aria-invalid={Boolean(passwordError)}
              aria-describedby={
                passwordError ? "login-password-error" : undefined
              }
              onChange={(e) => {
                const next = e.target.value;
                setPassword(next);
                if (passwordError) {
                  setPasswordError(validateRequiredField(next, "Password"));
                }
              }}
              onBlur={() =>
                setPasswordError(validateRequiredField(password, "Password"))
              }
              placeholder="••••••••••••"
              className={getFieldInputClass(
                Boolean(passwordError),
                "mt-1.5 h-10.5 w-full rounded-[var(--radius-sm)] border bg-[var(--color-card)] px-3 text-sm text-[var(--color-foreground)] placeholder:text-[var(--color-muted-foreground)] focus:outline-2 focus:outline-offset-0",
              )}
            />
            <FieldError id="login-password-error" message={passwordError} />
          </div>

          <button
            type="submit"
            disabled={submitting}
            className="h-11 w-full cursor-pointer rounded-[var(--radius-sm)] bg-[var(--color-primary)] text-sm font-semibold text-[var(--color-on-primary)] transition hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-60 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--color-ring)]"
          >
            {submitting ? "Signing in..." : "Sign in"}
          </button>
        </form>

        <p className="mt-5 text-xs text-[var(--color-muted-foreground)]">
          Demo environment · synthetic data only · session lasts 15 minutes
        </p>
      </div>
    </main>
  );
}
