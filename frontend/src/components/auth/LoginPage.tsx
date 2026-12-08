/** Operator Firebase Email/Password Sign-In page matching the ResQSwarm dark-navy UI. */

import { useState, type FormEvent } from "react";
import {
  AlertTriangle,
  Eye,
  EyeOff,
  Loader2,
  Lock,
  Mail,
  Radio,
  ShieldCheck,
} from "lucide-react";
import { useAuth } from "../../context/AuthContext";

export function LoginPage() {
  const { login, enterGuestDemo, authError, isConfigured, clearAuthError } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [localError, setLocalError] = useState<string | null>(null);

  const displayError = localError ?? authError;

  const handleSubmit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setLocalError(null);
    clearAuthError();

    if (!email.trim() || !password) {
      setLocalError("Please enter both your operator email and password.");
      return;
    }

    setSubmitting(true);
    try {
      await login(email.trim(), password);
    } catch (err) {
      setLocalError(
        err instanceof Error ? err.message : "Unable to sign in. Please check your credentials."
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex items-center justify-center p-4 sm:p-6">
      <main className="w-full max-w-md rounded-2xl border border-slate-800 bg-slate-900/90 p-6 shadow-2xl sm:p-8">
        <div className="flex items-center gap-3">
          <div
            className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl border border-cyan-500/40 bg-cyan-500/10 text-cyan-400"
            aria-hidden="true"
          >
            <Radio className="h-6 w-6" />
          </div>
          <div>
            <h1 className="text-lg font-bold tracking-wider text-white">
              RESQSWARM COMMAND CENTRE
            </h1>
            <p className="text-xs text-slate-300">
              Operator Authentication &bull; Project{" "}
              <span className="font-mono text-cyan-300">resqswarm</span>
            </p>
          </div>
        </div>

        <div className="mt-5 rounded-lg border border-cyan-500/25 bg-cyan-950/30 p-3 text-xs leading-relaxed text-slate-300">
          <div className="flex items-center gap-2 font-semibold text-cyan-200">
            <ShieldCheck className="h-4 w-4 text-cyan-400" aria-hidden="true" />
            <span>Protected Emergency Operations Portal</span>
          </div>
          <p className="mt-1">
            Sign in with your authorized Firebase operator account to access the 6-agent
            coordination workflow, disaster map, inventory, fleet, and delivery tracking.
          </p>
        </div>

        {!isConfigured && (
          <div
            role="alert"
            className="mt-4 flex items-start gap-2.5 rounded-lg border border-amber-500/40 bg-amber-950/40 p-3 text-xs text-amber-200"
          >
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" aria-hidden="true" />
            <div>
              <p className="font-semibold">Firebase Web Configuration Missing</p>
              <p className="mt-0.5 text-amber-200/90">
                Set <code className="font-mono">VITE_FIREBASE_API_KEY</code>,{" "}
                <code className="font-mono">VITE_FIREBASE_AUTH_DOMAIN</code>,{" "}
                <code className="font-mono">VITE_FIREBASE_PROJECT_ID</code>, and{" "}
                <code className="font-mono">VITE_FIREBASE_APP_ID</code> in{" "}
                <code className="font-mono">frontend/.env</code>.
              </p>
            </div>
          </div>
        )}

        {displayError && (
          <div
            role="alert"
            className="mt-4 flex items-start gap-2.5 rounded-lg border border-rose-500/40 bg-rose-950/50 p-3 text-xs text-rose-200"
          >
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" aria-hidden="true" />
            <span>{displayError}</span>
          </div>
        )}

        <form onSubmit={(e) => void handleSubmit(e)} className="mt-6 space-y-4" noValidate>
          <div>
            <label
              htmlFor="login-email"
              className="block text-xs font-semibold uppercase tracking-wide text-slate-300"
            >
              Operator Email
            </label>
            <div className="relative mt-1.5">
              <Mail
                className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-slate-400"
                aria-hidden="true"
              />
              <input
                id="login-email"
                name="email"
                type="email"
                autoComplete="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="operator@resqswarm.org"
                disabled={submitting}
                className="w-full rounded-lg border border-slate-700 bg-slate-950 py-2.5 pr-3 pl-9 text-sm text-white placeholder:text-slate-500 focus:border-cyan-400 focus:outline-none disabled:opacity-60"
              />
            </div>
          </div>

          <div>
            <label
              htmlFor="login-password"
              className="block text-xs font-semibold uppercase tracking-wide text-slate-300"
            >
              Password
            </label>
            <div className="relative mt-1.5">
              <Lock
                className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-slate-400"
                aria-hidden="true"
              />
              <input
                id="login-password"
                name="password"
                type={showPassword ? "text" : "password"}
                autoComplete="current-password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Enter operator password"
                disabled={submitting}
                className="w-full rounded-lg border border-slate-700 bg-slate-950 py-2.5 pr-10 pl-9 text-sm text-white placeholder:text-slate-500 focus:border-cyan-400 focus:outline-none disabled:opacity-60"
              />
              <button
                type="button"
                onClick={() => setShowPassword((prev) => !prev)}
                aria-label={showPassword ? "Hide password" : "Show password"}
                className="absolute top-1/2 right-2.5 -translate-y-1/2 rounded p-1 text-slate-400 hover:text-slate-200 focus-visible:outline-2 focus-visible:outline-cyan-400"
              >
                {showPassword ? (
                  <EyeOff className="h-4 w-4" aria-hidden="true" />
                ) : (
                  <Eye className="h-4 w-4" aria-hidden="true" />
                )}
              </button>
            </div>
          </div>

          <button
            type="submit"
            disabled={submitting || !isConfigured}
            className="flex w-full items-center justify-center gap-2 rounded-lg bg-cyan-500 px-4 py-2.5 text-sm font-semibold text-slate-950 transition hover:bg-cyan-400 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cyan-300 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {submitting ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                <span>Signing in...</span>
              </>
            ) : (
              <span>Sign In to Command Centre</span>
            )}
          </button>
        </form>

        <div className="mt-6 border-t border-slate-800 pt-5">
          <button
            type="button"
            onClick={enterGuestDemo}
            disabled={submitting}
            className="flex w-full items-center justify-center gap-2 rounded-lg border border-cyan-500/40 bg-slate-950 px-4 py-2.5 text-sm font-semibold text-cyan-300 transition hover:bg-cyan-500/10 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cyan-400 disabled:opacity-50"
          >
            <span>Explore Public Demo (Read Only)</span>
          </button>
          <p className="mt-2 text-center text-[11px] leading-relaxed text-slate-400">
            Inspect the seeded Riverbend Valley emergency scenario, interactive map,
            inventory, fleet, and agent traces without signing in. All operator actions are
            disabled.
          </p>
        </div>
      </main>
    </div>
  );
}
