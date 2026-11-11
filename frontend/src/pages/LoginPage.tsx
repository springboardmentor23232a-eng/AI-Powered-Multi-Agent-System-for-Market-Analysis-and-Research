import { useState, type FormEvent } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { api, ApiError } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import { getReturnPath } from "../auth/navigation";

function authError(error: unknown): string {
  if (error instanceof ApiError && error.status === 429) {
    return "Too many attempts. Please wait a moment before trying again.";
  }
  return error instanceof ApiError ? error.message : "Could not reach the server. Please try again.";
}

export default function LoginPage({ initialMode }: { initialMode?: "login" | "register" } = {}) {
  const { authenticated, loading, signIn } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();
  const isRegisterRoute = location.pathname === "/register" || initialMode === "register";
  const returnTo = getReturnPath(location.state && typeof location.state === "object" && "from" in location.state
    ? location.state.from
    : null);

  const [mode, setMode] = useState<"login" | "register">(isRegisterRoute ? "register" : "login");
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [busy, setBusy] = useState<"login" | "register" | null>(null);

  if (loading) return null;
  if (authenticated) return <Navigate to={returnTo} replace />;

  function switchMode(next: "login" | "register") {
    setMode(next);
    setError(null);
    setSuccess(null);
    setPassword("");
    setConfirmPassword("");
    navigate(next === "register" ? "/register" : "/login", { replace: true, state: location.state });
  }

  async function submitLogin(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setSuccess(null);
    setBusy("login");
    try {
      await signIn(email.trim(), password, "login");
      navigate(returnTo, { replace: true });
    } catch (err) {
      setError(authError(err));
    } finally {
      setBusy(null);
    }
  }

  async function submitRegister(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setSuccess(null);
    if (password !== confirmPassword) {
      setError("Passwords do not match.");
      return;
    }
    setBusy("register");
    try {
      await api.register(email.trim(), password, fullName.trim(), confirmPassword);
      setSuccess("Registration successful. Please sign in.");
      setMode("login");
      setPassword("");
      setConfirmPassword("");
      navigate("/login", { replace: true, state: location.state });
    } catch (err) {
      setError(authError(err));
    } finally {
      setBusy(null);
    }
  }

  return (
    <main className="auth-page min-h-screen px-4 py-8 sm:px-6 lg:py-12">
      <div className="mx-auto max-w-xl">
        <div className="mb-8 flex items-center justify-between">
          <Link to="/" className="inline-flex items-center gap-3 text-navy-900">
            <span className="flex size-11 items-center justify-center rounded-xl bg-primary text-xl font-bold text-white shadow-lg shadow-blue-900/30" aria-hidden="true">
              V
            </span>
            <div>
              <span className="block text-xl font-bold tracking-tight">Veritas</span>
              <span className="block text-xs uppercase tracking-[0.2em] text-slate-500">Equity Research</span>
            </div>
          </Link>
          <p className="hidden text-sm font-medium text-slate-600 sm:block">Research Smarter. Verify Everything.</p>
        </div>

        <section className="auth-panel overflow-hidden rounded-3xl shadow-2xl">
          <div className="auth-art px-7 py-7 text-white sm:px-10">
            <p className="text-xs font-bold uppercase tracking-[0.2em] text-blue-200">Evidence-first research</p>
            <h1 className="mt-2 text-2xl font-bold leading-tight sm:text-3xl">
              Research smarter. <span className="text-blue-200">Verify everything.</span>
            </h1>
            <p className="mt-2 text-sm leading-6 text-blue-100">
              Auditable, evidence-backed equity research across 20 liquid NSE large caps.
            </p>
          </div>

          <div className="bg-white p-6 sm:p-8 lg:p-10">
            {/* Clean mode switcher tabs */}
            <div className="mb-6 flex rounded-xl bg-slate-100 p-1">
              <button
                type="button"
                onClick={() => switchMode("login")}
                className={`flex-1 rounded-lg py-2.5 text-center text-sm font-semibold transition ${
                  mode === "login"
                    ? "bg-white text-navy-900 shadow-sm"
                    : "text-slate-600 hover:text-navy-900"
                }`}
              >
                Sign In
              </button>
              <button
                type="button"
                onClick={() => switchMode("register")}
                className={`flex-1 rounded-lg py-2.5 text-center text-sm font-semibold transition ${
                  mode === "register"
                    ? "bg-white text-navy-900 shadow-sm"
                    : "text-slate-600 hover:text-navy-900"
                }`}
              >
                Create Account
              </button>
            </div>

            {mode === "login" ? (
              <form onSubmit={submitLogin} className="space-y-4">
                {success && (
                  <div role="status" className="rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-sm font-medium text-emerald-800">
                    {success}
                  </div>
                )}
                <div>
                  <h2 className="text-2xl font-semibold text-navy-900">Welcome back</h2>
                  <p className="mt-1 text-sm text-slate-600">Sign in to your research workspace.</p>
                </div>
                <label className="auth-label">
                  Email address
                  <input
                    autoComplete="username"
                    className="auth-input"
                    type="email"
                    required
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                  />
                </label>
                <label className="auth-label">
                  Password
                  <input
                    autoComplete="current-password"
                    className="auth-input"
                    type="password"
                    required
                    minLength={8}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                  />
                </label>
                {error && <p role="alert" className="auth-alert">{error}</p>}
                <button disabled={busy !== null} className="auth-primary w-full">
                  {busy === "login" ? "Signing in…" : "Sign In"}
                </button>
                <p className="pt-2 text-center text-sm text-slate-600">
                  Don't have an account?{" "}
                  <button
                    type="button"
                    onClick={() => switchMode("register")}
                    className="font-semibold text-primary underline-offset-4 hover:underline"
                  >
                    Create an account
                  </button>
                </p>
              </form>
            ) : (
              <form onSubmit={submitRegister} className="space-y-4">
                <div>
                  <h2 className="text-2xl font-semibold text-navy-900">Create account</h2>
                  <p className="mt-1 text-sm text-slate-600">Start an evidence-backed research workspace.</p>
                </div>
                <label className="auth-label">
                  Full name <span className="font-normal text-slate-500">(optional)</span>
                  <input
                    autoComplete="name"
                    className="auth-input"
                    type="text"
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                  />
                </label>
                <label className="auth-label">
                  Email address
                  <input
                    autoComplete="email"
                    className="auth-input"
                    type="email"
                    required
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                  />
                </label>
                <label className="auth-label">
                  Password
                  <input
                    autoComplete="new-password"
                    className="auth-input"
                    type="password"
                    required
                    minLength={8}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                  />
                  <span className="mt-1 block text-xs font-normal text-slate-500">At least 8 characters.</span>
                </label>
                <label className="auth-label">
                  Confirm password
                  <input
                    autoComplete="new-password"
                    className="auth-input"
                    type="password"
                    required
                    minLength={8}
                    value={confirmPassword}
                    onChange={(e) => setConfirmPassword(e.target.value)}
                  />
                </label>
                {error && <p role="alert" className="auth-alert">{error}</p>}
                <button disabled={busy !== null} className="auth-primary w-full">
                  {busy === "register" ? "Creating account…" : "Create Account"}
                </button>
                <p className="pt-2 text-center text-sm text-slate-600">
                  Already have an account?{" "}
                  <button
                    type="button"
                    onClick={() => switchMode("login")}
                    className="font-semibold text-primary underline-offset-4 hover:underline"
                  >
                    Sign in
                  </button>
                </p>
              </form>
            )}

            <p className="mt-6 border-t border-slate-100 pt-4 text-center text-xs leading-5 text-slate-400">
              Daily market data, as of the last completed session. Research is for information only and is not investment advice.
            </p>
          </div>
        </section>
      </div>
    </main>
  );
}
