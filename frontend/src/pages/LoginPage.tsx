import { useState, type FormEvent } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { ApiError } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import { getReturnPath } from "../auth/navigation";

function authError(error: unknown): string {
  if (error instanceof ApiError && error.status === 429) {
    return "Too many attempts. Please wait a moment before trying again.";
  }
  return error instanceof ApiError ? error.message : "Could not reach the server. Please try again.";
}

export default function LoginPage() {
  const { authenticated, signIn } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();
  const returnTo = getReturnPath(location.state && typeof location.state === "object" && "from" in location.state
    ? location.state.from
    : null);
  const [fullName, setFullName] = useState("");
  const [loginEmail, setLoginEmail] = useState("");
  const [loginPassword, setLoginPassword] = useState("");
  const [registerEmail, setRegisterEmail] = useState("");
  const [registerPassword, setRegisterPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [loginError, setLoginError] = useState<string | null>(null);
  const [registerError, setRegisterError] = useState<string | null>(null);
  const [busy, setBusy] = useState<"login" | "register" | null>(null);

  if (authenticated) return <Navigate to={returnTo} replace />;

  async function submitLogin(event: FormEvent) {
    event.preventDefault();
    setLoginError(null);
    setBusy("login");
    try {
      await signIn(loginEmail.trim(), loginPassword, "login");
      navigate(returnTo, { replace: true });
    } catch (error) {
      setLoginError(authError(error));
    } finally {
      setBusy(null);
    }
  }

  async function submitRegister(event: FormEvent) {
    event.preventDefault();
    setRegisterError(null);
    if (registerPassword !== confirmPassword) {
      setRegisterError("Passwords do not match.");
      return;
    }
    setBusy("register");
    try {
      await signIn(registerEmail.trim(), registerPassword, "register", fullName.trim(), confirmPassword);
      navigate(returnTo, { replace: true });
    } catch (error) {
      setRegisterError(authError(error));
    } finally {
      setBusy(null);
    }
  }

  return (
    <main className="auth-page min-h-screen px-4 py-8 sm:px-6 lg:py-12">
      <div className="mx-auto max-w-6xl">
        <div className="mb-8 flex items-center justify-between">
          <Link to="/" className="inline-flex items-center gap-3 text-navy-900">
            <span className="flex size-11 items-center justify-center rounded-xl bg-primary text-xl font-bold text-white" aria-hidden="true">V</span>
            <span>
              <span className="block text-xl font-bold tracking-tight">Veritas</span>
              <span className="block text-xs text-slate-600">Equity Research</span>
            </span>
          </Link>
          <p className="hidden text-sm font-medium text-slate-600 sm:block">Research Smarter. Verify Everything.</p>
        </div>

        <section className="auth-panel overflow-hidden rounded-3xl shadow-2xl">
          <div className="auth-art px-7 py-8 text-white sm:px-10 lg:px-12 lg:py-10">
            <p className="text-xs font-bold uppercase tracking-[0.2em] text-blue-200">Evidence-first research</p>
            <h1 className="mt-3 max-w-2xl text-3xl font-bold leading-tight sm:text-4xl">
              Research smarter. <span className="text-blue-200">Verify everything.</span>
            </h1>
            <p className="mt-3 max-w-2xl text-sm leading-6 text-blue-100 sm:text-base">
              Sign in or create an account to continue with your NSE equity research.
            </p>
          </div>

          <div className="grid gap-0 bg-white md:grid-cols-2">
            <form onSubmit={submitRegister} className="auth-card order-2 space-y-4 border-b border-slate-200 p-6 sm:p-8 md:order-1 md:border-b-0 md:border-r lg:p-10">
              <div>
                <p className="text-xs font-bold uppercase tracking-[0.18em] text-primary">New to Veritas</p>
                <h2 className="mt-2 text-2xl font-semibold text-navy-900">Create account</h2>
                <p className="mt-1 text-sm text-slate-600">Start an evidence-backed research workspace.</p>
              </div>
              <label className="auth-label">Full name <span className="font-normal text-slate-500">(optional)</span>
                <input autoComplete="name" className="auth-input" type="text" value={fullName} onChange={(event) => setFullName(event.target.value)} />
              </label>
              <label className="auth-label">Email address
                <input autoComplete="email" className="auth-input" type="email" required value={registerEmail} onChange={(event) => setRegisterEmail(event.target.value)} />
              </label>
              <label className="auth-label">Password
                <input autoComplete="new-password" className="auth-input" type="password" required minLength={8} value={registerPassword} onChange={(event) => setRegisterPassword(event.target.value)} />
                <span className="mt-1 block text-xs font-normal text-slate-500">At least 8 characters.</span>
              </label>
              <label className="auth-label">Confirm password
                <input autoComplete="new-password" className="auth-input" type="password" required minLength={8} value={confirmPassword} onChange={(event) => setConfirmPassword(event.target.value)} />
              </label>
              {registerError && <p role="alert" className="auth-alert">{registerError}</p>}
              <button disabled={busy !== null} className="auth-primary w-full">
                {busy === "register" ? "Creating account…" : "Create account"}
              </button>
            </form>

            <form onSubmit={submitLogin} className="auth-card order-1 space-y-4 p-6 sm:p-8 md:order-2 lg:p-10">
              <div>
                <p className="text-xs font-bold uppercase tracking-[0.18em] text-primary">Welcome back</p>
                <h2 className="mt-2 text-2xl font-semibold text-navy-900">Sign in</h2>
                <p className="mt-1 text-sm text-slate-600">Continue to your research workspace.</p>
              </div>
              <label className="auth-label">Email address
                <input autoComplete="username" className="auth-input" type="email" required value={loginEmail} onChange={(event) => setLoginEmail(event.target.value)} />
              </label>
              <label className="auth-label">Password
                <input autoComplete="current-password" className="auth-input" type="password" required minLength={8} value={loginPassword} onChange={(event) => setLoginPassword(event.target.value)} />
              </label>
              {loginError && <p role="alert" className="auth-alert">{loginError}</p>}
              <button disabled={busy !== null} className="auth-primary w-full">
                {busy === "login" ? "Signing in…" : "Sign in"}
              </button>
              <p className="text-xs leading-5 text-slate-500">
                Daily market data, as of the last completed session. Research is for information only and is not investment advice.
              </p>
            </form>
          </div>
        </section>
      </div>
    </main>
  );
}
