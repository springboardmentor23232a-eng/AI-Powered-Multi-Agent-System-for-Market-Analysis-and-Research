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

interface GmailAccountPreset {
  email: string;
  name: string;
  role: string;
}

const GMAIL_PRESETS: GmailAccountPreset[] = [
  {
    email: "chandu@gmail.com",
    name: "Chandu",
    role: "Lead Equity Analyst",
  },
  {
    email: "analyst.equity@gmail.com",
    name: "Senior Research Analyst",
    role: "Institutional Workspace",
  },
];

export default function LoginPage({ initialMode }: { initialMode?: "login" | "register" } = {}) {
  const { authenticated, loading, signIn, signInWithGoogle } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();
  const isRegisterRoute = location.pathname === "/register" || initialMode === "register";
  const returnTo = getReturnPath(
    location.state && typeof location.state === "object" && "from" in location.state
      ? location.state.from
      : null
  );

  const [mode, setMode] = useState<"login" | "register">(isRegisterRoute ? "register" : "login");
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [busy, setBusy] = useState<"login" | "register" | "google" | null>(null);

  // Google / Gmail Interactive Sign-in state
  const [showGoogleModal, setShowGoogleModal] = useState(false);
  const [customGmail, setCustomGmail] = useState("");
  const [customName, setCustomName] = useState("");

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

  async function executeGoogleLogin(gmailEmail?: string, gmailName?: string) {
    setError(null);
    setSuccess(null);
    setBusy("google");
    try {
      const targetEmail = gmailEmail ? gmailEmail.trim().toLowerCase() : "google.analyst@example.com";
      const targetName = gmailName ? gmailName.trim() : (targetEmail.split("@")[0] || "Google Analyst");
      
      // Pass the specific Gmail identity to backend
      await signInWithGoogle("google-identity-token", undefined, targetEmail, targetName);
      setShowGoogleModal(false);
      navigate(returnTo, { replace: true });
    } catch (err) {
      setError(authError(err));
    } finally {
      setBusy(null);
    }
  }

  function handleCustomGmailSubmit(e: FormEvent) {
    e.preventDefault();
    if (!customGmail.trim()) return;
    let finalEmail = customGmail.trim();
    if (!finalEmail.includes("@")) {
      finalEmail = `${finalEmail}@gmail.com`;
    }
    executeGoogleLogin(finalEmail, customName.trim() || undefined);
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
      setSuccess("Account registered successfully. Please sign in.");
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
    <main className="min-h-screen bg-[#08090B] px-4 py-8 sm:px-6 lg:py-16 flex items-center justify-center">
      <div className="w-full max-w-md">
        {/* Brand Header */}
        <div className="mb-8 text-center">
          <Link to="/" className="inline-flex items-center gap-3">
            <span
              className="flex size-10 items-center justify-center rounded-xl bg-[#E50914] text-lg font-black text-white shadow-lg shadow-[#E50914]/25"
              aria-hidden="true"
            >
              V
            </span>
            <div className="text-left">
              <span className="block text-xl font-bold tracking-tight text-[#F5F5F6]">Veritas</span>
              <span className="block text-[10px] font-mono tracking-widest uppercase text-[#71717A]">
                Equity Research
              </span>
            </div>
          </Link>
          <p className="mt-3 text-xs text-[#A1A1AA]">
            Research Smarter. Verify Everything.
          </p>
        </div>

        {/* Auth Panel Card */}
        <div className="rounded-2xl border border-[#282D36] bg-[#111318] p-6 sm:p-8 shadow-2xl">
          {/* Mode Switcher Tabs */}
          <div className="mb-6 flex rounded-xl border border-[#282D36] bg-[#171A20] p-1">
            <button
              type="button"
              onClick={() => switchMode("login")}
              className={`flex-1 rounded-lg py-2 text-center text-xs font-semibold transition ${
                mode === "login"
                  ? "bg-[#1C2028] text-[#F5F5F6] shadow-sm border border-[#3E4552]"
                  : "text-[#A1A1AA] hover:text-[#F5F5F6]"
              }`}
            >
              Sign In
            </button>
            <button
              type="button"
              onClick={() => switchMode("register")}
              className={`flex-1 rounded-lg py-2 text-center text-xs font-semibold transition ${
                mode === "register"
                  ? "bg-[#1C2028] text-[#F5F5F6] shadow-sm border border-[#3E4552]"
                  : "text-[#A1A1AA] hover:text-[#F5F5F6]"
              }`}
            >
              Create Account
            </button>
          </div>

          {/* Google / Gmail OAuth Action Button */}
          <div className="mb-5">
            <button
              type="button"
              onClick={() => setShowGoogleModal(true)}
              disabled={busy !== null}
              className="flex w-full items-center justify-center gap-3 rounded-xl border border-[#282D36] bg-[#171A20] px-4 py-2.5 text-xs font-semibold text-[#F5F5F6] shadow-sm transition hover:bg-[#1C2028] hover:border-[#3E4552] focus-visible:outline-2 focus-visible:outline-[#E50914] disabled:opacity-50"
            >
              <svg className="size-4 shrink-0" viewBox="0 0 24 24" aria-hidden="true">
                <path
                  fill="#4285F4"
                  d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z"
                />
                <path
                  fill="#34A853"
                  d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z"
                />
                <path
                  fill="#FBBC05"
                  d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.06H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.94l2.85-2.22.81-.63z"
                />
                <path
                  fill="#EA4335"
                  d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.06l3.66 2.84c.87-2.6 3.3-4.52 6.16-4.52z"
                />
              </svg>
              <span>{busy === "google" ? "Connecting to Google..." : "Continue with Google (Gmail)"}</span>
            </button>

            <div className="relative my-5 flex items-center justify-center">
              <div className="w-full border-t border-[#282D36]" />
              <span className="absolute bg-[#111318] px-3 font-mono text-[10px] uppercase tracking-wider text-[#71717A]">
                or email credentials
              </span>
            </div>
          </div>

          {/* Form Area */}
          {mode === "login" ? (
            <form onSubmit={submitLogin} className="space-y-4">
              {success && (
                <div role="status" className="rounded-xl border border-emerald-900/50 bg-[#171A20] p-3 text-xs font-medium text-[#10B981]">
                  {success}
                </div>
              )}

              <div>
                <label className="block text-[11px] font-semibold uppercase tracking-wider text-[#A1A1AA] mb-1.5">
                  Email address
                </label>
                <input
                  autoComplete="username"
                  className="w-full rounded-xl border border-[#282D36] bg-[#171A20] px-3.5 py-2.5 text-xs text-[#F5F5F6] placeholder:text-[#71717A] focus:border-[#E50914] focus:outline-none focus:ring-1 focus:ring-[#E50914]"
                  type="email"
                  required
                  placeholder="analyst@institutional.com"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                />
              </div>

              <div>
                <div className="flex items-center justify-between mb-1.5">
                  <label className="text-[11px] font-semibold uppercase tracking-wider text-[#A1A1AA]">
                    Password
                  </label>
                  <button
                    type="button"
                    onClick={() => setShowPassword(!showPassword)}
                    className="text-[11px] text-[#71717A] hover:text-[#A1A1AA]"
                  >
                    {showPassword ? "Hide" : "Show"}
                  </button>
                </div>
                <input
                  autoComplete="current-password"
                  className="w-full rounded-xl border border-[#282D36] bg-[#171A20] px-3.5 py-2.5 text-xs text-[#F5F5F6] placeholder:text-[#71717A] focus:border-[#E50914] focus:outline-none focus:ring-1 focus:ring-[#E50914]"
                  type={showPassword ? "text" : "password"}
                  required
                  minLength={8}
                  placeholder="••••••••"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                />
              </div>

              {error && (
                <div role="alert" className="rounded-xl border border-red-900/50 bg-red-950/20 p-3 text-xs text-red-300">
                  {error}
                </div>
              )}

              <button
                type="submit"
                disabled={busy !== null}
                className="w-full rounded-xl bg-[#E50914] py-2.5 text-xs font-bold text-white shadow-sm transition hover:bg-[#C40812] focus-visible:outline-2 focus-visible:outline-[#E50914] disabled:opacity-50"
              >
                {busy === "login" ? "Signing In..." : "Sign In to Workspace"}
              </button>
            </form>
          ) : (
            <form onSubmit={submitRegister} className="space-y-4">
              <div>
                <label className="block text-[11px] font-semibold uppercase tracking-wider text-[#A1A1AA] mb-1.5">
                  Full name <span className="font-normal text-[#71717A]">(optional)</span>
                </label>
                <input
                  autoComplete="name"
                  className="w-full rounded-xl border border-[#282D36] bg-[#171A20] px-3.5 py-2.5 text-xs text-[#F5F5F6] placeholder:text-[#71717A] focus:border-[#E50914] focus:outline-none focus:ring-1 focus:ring-[#E50914]"
                  type="text"
                  placeholder="Senior Equity Analyst"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                />
              </div>

              <div>
                <label className="block text-[11px] font-semibold uppercase tracking-wider text-[#A1A1AA] mb-1.5">
                  Email address
                </label>
                <input
                  autoComplete="email"
                  className="w-full rounded-xl border border-[#282D36] bg-[#171A20] px-3.5 py-2.5 text-xs text-[#F5F5F6] placeholder:text-[#71717A] focus:border-[#E50914] focus:outline-none focus:ring-1 focus:ring-[#E50914]"
                  type="email"
                  required
                  placeholder="analyst@institutional.com"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                />
              </div>

              <div>
                <label className="block text-[11px] font-semibold uppercase tracking-wider text-[#A1A1AA] mb-1.5">
                  Password <span className="text-[#71717A] font-normal">(min 8 characters)</span>
                </label>
                <input
                  autoComplete="new-password"
                  className="w-full rounded-xl border border-[#282D36] bg-[#171A20] px-3.5 py-2.5 text-xs text-[#F5F5F6] placeholder:text-[#71717A] focus:border-[#E50914] focus:outline-none focus:ring-1 focus:ring-[#E50914]"
                  type="password"
                  required
                  minLength={8}
                  placeholder="••••••••"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                />
              </div>

              <div>
                <label className="block text-[11px] font-semibold uppercase tracking-wider text-[#A1A1AA] mb-1.5">
                  Confirm password
                </label>
                <input
                  autoComplete="new-password"
                  className="w-full rounded-xl border border-[#282D36] bg-[#171A20] px-3.5 py-2.5 text-xs text-[#F5F5F6] placeholder:text-[#71717A] focus:border-[#E50914] focus:outline-none focus:ring-1 focus:ring-[#E50914]"
                  type="password"
                  required
                  minLength={8}
                  placeholder="••••••••"
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                />
              </div>

              {error && (
                <div role="alert" className="rounded-xl border border-red-900/50 bg-red-950/20 p-3 text-xs text-red-300">
                  {error}
                </div>
              )}

              <button
                type="submit"
                disabled={busy !== null}
                className="w-full rounded-xl bg-[#E50914] py-2.5 text-xs font-bold text-white shadow-sm transition hover:bg-[#C40812] focus-visible:outline-2 focus-visible:outline-[#E50914] disabled:opacity-50"
              >
                {busy === "register" ? "Creating Account..." : "Create Research Account"}
              </button>
            </form>
          )}

          {/* Compliance Disclaimer */}
          <div className="mt-6 border-t border-[#282D36] pt-4 text-center">
            <p className="text-[10px] leading-relaxed text-[#71717A]">
              Veritas provides daily financial data as of the last completed trading session. Research outputs are for institutional informational purposes and do not constitute financial advice.
            </p>
          </div>
        </div>
      </div>

      {/* Google / Gmail Sign-In Modal */}
      {showGoogleModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 backdrop-blur-sm p-4 animate-in fade-in duration-200">
          <div className="relative w-full max-w-md rounded-2xl border border-[#282D36] bg-[#111318] p-6 shadow-2xl">
            {/* Modal Header */}
            <div className="flex items-start justify-between border-b border-[#282D36] pb-4">
              <div className="flex items-center gap-3">
                <div className="flex size-10 items-center justify-center rounded-xl bg-white/5 border border-[#282D36]">
                  <svg className="size-5" viewBox="0 0 24 24" aria-hidden="true">
                    <path
                      fill="#4285F4"
                      d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z"
                    />
                    <path
                      fill="#34A853"
                      d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z"
                    />
                    <path
                      fill="#FBBC05"
                      d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.06H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.94l2.85-2.22.81-.63z"
                    />
                    <path
                      fill="#EA4335"
                      d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.06l3.66 2.84c.87-2.6 3.3-4.52 6.16-4.52z"
                    />
                  </svg>
                </div>
                <div>
                  <h3 className="text-sm font-bold text-[#F5F5F6]">Sign in with Google</h3>
                  <p className="text-[11px] text-[#A1A1AA]">Choose or enter a Gmail account for Veritas</p>
                </div>
              </div>
              <button
                type="button"
                onClick={() => setShowGoogleModal(false)}
                className="rounded-lg p-1.5 text-[#71717A] hover:bg-[#171A20] hover:text-[#F5F5F6]"
              >
                ✕
              </button>
            </div>

            {/* Account Chooser / Presets */}
            <div className="mt-4 space-y-3">
              <span className="block text-[11px] font-semibold uppercase tracking-wider text-[#71717A]">
                Select Gmail Account
              </span>
              <div className="space-y-2">
                {GMAIL_PRESETS.map((acc) => (
                  <button
                    key={acc.email}
                    type="button"
                    disabled={busy === "google"}
                    onClick={() => executeGoogleLogin(acc.email, acc.name)}
                    className="flex w-full items-center justify-between rounded-xl border border-[#282D36] bg-[#171A20] p-3 text-left transition hover:border-[#3E4552] hover:bg-[#1C2028] disabled:opacity-50 group"
                  >
                    <div className="flex items-center gap-3">
                      <div className="flex size-8 items-center justify-center rounded-full bg-[#E50914] text-xs font-bold text-white uppercase font-mono">
                        {acc.name.charAt(0)}
                      </div>
                      <div>
                        <span className="block text-xs font-semibold text-[#F5F5F6] group-hover:text-white">
                          {acc.name}
                        </span>
                        <span className="block text-[11px] font-mono text-[#A1A1AA]">
                          {acc.email}
                        </span>
                      </div>
                    </div>
                    <span className="text-[10px] font-mono text-[#71717A] group-hover:text-[#E50914] transition">
                      Connect →
                    </span>
                  </button>
                ))}
              </div>
            </div>

            {/* Custom Gmail Form */}
            <form onSubmit={handleCustomGmailSubmit} className="mt-5 border-t border-[#282D36] pt-4 space-y-3">
              <span className="block text-[11px] font-semibold uppercase tracking-wider text-[#71717A]">
                Or Use Another Gmail Account
              </span>
              <div>
                <input
                  type="text"
                  required
                  placeholder="yourname@gmail.com"
                  value={customGmail}
                  onChange={(e) => setCustomGmail(e.target.value)}
                  className="w-full rounded-xl border border-[#282D36] bg-[#171A20] px-3.5 py-2 text-xs text-[#F5F5F6] placeholder:text-[#71717A] focus:border-[#E50914] focus:outline-none"
                />
              </div>
              <div>
                <input
                  type="text"
                  placeholder="Display Name (e.g. Senior Analyst)"
                  value={customName}
                  onChange={(e) => setCustomName(e.target.value)}
                  className="w-full rounded-xl border border-[#282D36] bg-[#171A20] px-3.5 py-2 text-xs text-[#F5F5F6] placeholder:text-[#71717A] focus:border-[#E50914] focus:outline-none"
                />
              </div>
              <button
                type="submit"
                disabled={busy === "google" || !customGmail.trim()}
                className="w-full rounded-xl bg-[#E50914] py-2.5 text-xs font-bold text-white shadow-sm transition hover:bg-[#C40812] disabled:opacity-50"
              >
                {busy === "google" ? "Authenticating with Gmail..." : "Sign In with this Gmail"}
              </button>
            </form>
          </div>
        </div>
      )}
    </main>
  );
}
