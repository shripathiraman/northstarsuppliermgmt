import { useState, type FormEvent } from "react";
import { ApiError, login, type UserSummary } from "../api";

interface LoginPageProps {
  sessionNotice: string | null;
  onLoginSuccess: (user: UserSummary) => void;
}

export function LoginPage({ sessionNotice, onLoginSuccess }: LoginPageProps) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setErrorMsg(null);
    setSubmitting(true);
    try {
      const res = await login({ email: email.trim(), password });
      onLoginSuccess(res.user);
    } catch (err: unknown) {
      if (err instanceof ApiError) {
        setErrorMsg(err.message);
      } else {
        setErrorMsg("Unable to reach the server. Please try again.");
      }
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="grid min-h-screen place-items-center bg-linear-to-br from-[#14213d] via-[#1f2f52] to-[#0b6e4f] p-4">
      <div className="w-full max-w-[420px] rounded-2xl bg-white p-9 shadow-2xl">
        <div className="flex items-center gap-2.5 text-lg font-bold tracking-tight text-[#14213d]">
          <span className="grid h-7 w-7 place-items-center rounded-md bg-[#0b6e4f] text-sm text-white">
            ✦
          </span>
          <span>Northstar Contracts</span>
        </div>

        <h1 className="mt-5 text-2xl font-bold text-[#1c2333]">Sign in</h1>
        <p className="mt-1 text-sm text-[#667085]">
          Supplier contract workspace – review deadlines, owners, and approved
          versions.
        </p>

        {(errorMsg || sessionNotice) && (
          <div
            role="alert"
            className="mt-5 rounded-lg bg-[#fdecea] px-3.5 py-2.5 text-sm font-medium text-[#b42318]"
          >
            {errorMsg || sessionNotice}
          </div>
        )}

        <form onSubmit={handleSubmit} className="mt-5 space-y-4">
          <div>
            <label
              htmlFor="login-email"
              className="block text-xs font-semibold text-[#1c2333]"
            >
              Work email
            </label>
            <input
              id="login-email"
              type="email"
              required
              autoComplete="username"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="meera.iyer@northstar.test"
              className="mt-1.5 h-10.5 w-full rounded-lg border border-[#d0d5dd] px-3 text-sm text-[#1c2333] placeholder:text-[#98a2b3] focus:border-[#1d4ed8] focus:outline-2 focus:outline-offset-0 focus:outline-[#1d4ed8]/30"
            />
          </div>

          <div>
            <label
              htmlFor="login-password"
              className="block text-xs font-semibold text-[#1c2333]"
            >
              Password
            </label>
            <input
              id="login-password"
              type="password"
              required
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="••••••••••••"
              className="mt-1.5 h-10.5 w-full rounded-lg border border-[#d0d5dd] px-3 text-sm text-[#1c2333] placeholder:text-[#98a2b3] focus:border-[#1d4ed8] focus:outline-2 focus:outline-offset-0 focus:outline-[#1d4ed8]/30"
            />
          </div>

          <button
            type="submit"
            disabled={submitting}
            className="h-11 w-full rounded-lg bg-[#14213d] text-sm font-semibold text-white transition hover:bg-[#1f2f52] disabled:opacity-60 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#14213d]"
          >
            {submitting ? "Signing in..." : "Sign in"}
          </button>
        </form>

        <p className="mt-5 text-xs text-[#667085]">
          Demo environment · synthetic data only · session lasts 15 minutes
        </p>
      </div>
    </main>
  );
}
