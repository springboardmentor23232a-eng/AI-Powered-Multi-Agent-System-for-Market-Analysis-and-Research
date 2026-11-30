import { useEffect, useState, type FormEvent } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { api, ApiError } from "../api/client";
import type { AuthProvidersResponse } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { getReturnPath } from "../auth/navigation";

interface GoogleCredentialResponse {
  credential?: string;
  select_by?: string;
}

declare global {
  interface Window {
    google?: {
      accounts?: {
        id?: {
          initialize: (options: {
            client_id: string;
            callback: (response: GoogleCredentialResponse) => void;
            auto_select?: boolean;
            cancel_on_tap_outside?: boolean;
          }) => void;
          prompt: (momentListener?: (notification: unknown) => void) => void;
        };
        oauth2?: {
          initTokenClient: (options: {
            client_id: string;
            scope: string;
            callback: (tokenResponse: { access_token?: string; error?: string }) => void;
            error_callback?: (err: unknown) => void;
          }) => {
            requestAccessToken: (overrideConfig?: { prompt?: string }) => void;
          };
        };
      };
    };
  }
}

function authError(error: unknown): string {
  if (error instanceof ApiError && error.status === 429) {
    return "Too many attempts. Please wait a moment before trying again.";
  }
  return error instanceof ApiError ? error.message : "Could not reach the server. Please try again.";
}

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
  const [authProviders, setAuthProviders] = useState<AuthProvidersResponse | null>(null);

  // Fetch configured auth providers
  useEffect(() => {
    api.authProviders()
      .then((res) => setAuthProviders(res))
      .catch(() => { });
  }, []);

  // Handle OAuth 2.0 redirect or popup hash fragments (#id_token=... or #access_token=...)
  useEffect(() => {
    if (window.location.hash) {
      const hash = window.location.hash.substring(1);
      const params = new URLSearchParams(hash);
      const idToken = params.get("id_token");
      const accessToken = params.get("access_token");

      // If running inside a popup window, relay credentials to opener and close
      if (window.opener && (idToken || accessToken)) {
        try {
          window.opener.postMessage(
            { type: "GOOGLE_AUTH_SUCCESS", id_token: idToken, access_token: accessToken },
            window.location.origin
          );
          window.close();
          return;
        } catch {
          // Fall through to regular redirect handling
        }
      }

      if (idToken || accessToken) {
        setBusy("google");
        signInWithGoogle(idToken || accessToken || undefined)
          .then(() => navigate(returnTo, { replace: true }))
          .catch((err) => setError(authError(err)))
          .finally(() => {
            setBusy(null);
            window.history.replaceState(null, "", window.location.pathname + window.location.search);
          });
      }
    }

    // Listen for OAuth messages from popup window
    function handleOAuthMessage(event: MessageEvent) {
      if (event.origin !== window.location.origin) return;
      if (event.data?.type === "GOOGLE_AUTH_SUCCESS") {
        const { id_token, access_token } = event.data;
        setBusy("google");
        signInWithGoogle(id_token || access_token)
          .then(() => navigate(returnTo, { replace: true }))
          .catch((err) => setError(authError(err)))
          .finally(() => setBusy(null));
      }
    }
    window.addEventListener("message", handleOAuthMessage);
    return () => window.removeEventListener("message", handleOAuthMessage);
  }, [navigate, returnTo, signInWithGoogle]);

  // Attempt to initialize Google One Tap if SDK is present
  useEffect(() => {
    if (!authProviders?.google_client_id) return;
    const clientId = authProviders.google_client_id;

    if (window.google?.accounts?.id) {
      try {
        window.google.accounts.id.initialize({
          client_id: clientId,
          callback: async (response: GoogleCredentialResponse) => {
            if (response.credential) {
              setBusy("google");
              try {
                await signInWithGoogle(response.credential);
                navigate(returnTo, { replace: true });
              } catch (err) {
                setError(authError(err));
              } finally {
                setBusy(null);
              }
            }
          },
          auto_select: false,
        });
        window.google.accounts.id.prompt();
      } catch {
        // Graceful non-blocking fallback
      }
    }
  }, [authProviders, navigate, returnTo, signInWithGoogle]);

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

  function launchOfficialGoogleOAuthPopup(clientId: string) {
    const redirectUri = window.location.origin + "/login";
    const scope = encodeURIComponent("openid email profile");
    const nonce = Date.now().toString();
    const oauthUrl = `https://accounts.google.com/o/oauth2/v2/auth?client_id=${encodeURIComponent(clientId)}&redirect_uri=${encodeURIComponent(redirectUri)}&response_type=token%20id_token&scope=${scope}&nonce=${nonce}&prompt=select_account`;

    const width = 500;
    const height = 620;
    const left = Math.max(0, (window.screen.width - width) / 2);
    const top = Math.max(0, (window.screen.height - height) / 2);
    window.open(oauthUrl, "GoogleSignIn", `width=${width},height=${height},top=${top},left=${left},menubar=no,toolbar=no,status=no`);
  }

  function handleGoogleSignIn() {
    setError(null);
    setSuccess(null);
    const clientId = authProviders?.google_client_id || "214533963864-o8mam6303kmbbgsd7lakjvhvhrnc5p5c.apps.googleusercontent.com";

    // 1. Try Google Identity Services OAuth 2.0 Token Client
    if (window.google?.accounts?.oauth2) {
      try {
        const tokenClient = window.google.accounts.oauth2.initTokenClient({
          client_id: clientId,
          scope: "openid email profile",
          callback: async (tokenResponse) => {
            if (tokenResponse?.error) {
              setError(`Google authentication failed: ${tokenResponse.error}`);
              return;
            }
            if (tokenResponse?.access_token) {
              setBusy("google");
              try {
                let userEmail: string | undefined;
                let userName: string | undefined;
                try {
                  const res = await fetch("https://www.googleapis.com/oauth2/v3/userinfo", {
                    headers: { Authorization: `Bearer ${tokenResponse.access_token}` },
                  });
                  if (res.ok) {
                    const info = await res.json();
                    if (info.email) userEmail = info.email;
                    if (info.name) userName = info.name;
                  }
                } catch {
                  // Fallback without userinfo
                }
                await signInWithGoogle(tokenResponse.access_token, undefined, userEmail, userName);
                navigate(returnTo, { replace: true });
              } catch (err) {
                setError(authError(err));
              } finally {
                setBusy(null);
              }
            }
          },
        });
        tokenClient.requestAccessToken({ prompt: "select_account" });
        return;
      } catch (err) {
        console.warn("Falling back to OAuth popup window", err);
      }
    }

    // 2. Fallback: Open official Google accounts.google.com OAuth popup window
    launchOfficialGoogleOAuthPopup(clientId);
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
      setSuccess("Account created successfully. You can now sign in.");
      setMode("login");
      setPassword("");
      setConfirmPassword("");
    } catch (err) {
      setError(authError(err));
    } finally {
      setBusy(null);
    }
  }

  return (
    <main className="flex min-h-[calc(100vh-4rem)] items-center justify-center p-4">
      <div className="w-full max-w-md space-y-6">
        {/* Brand Header */}
        <div className="text-center">
          <Link to="/" className="inline-flex items-center gap-2.5 group">
            <span className="flex size-9 items-center justify-center rounded-xl bg-[#E50914] text-sm font-black tracking-wider text-white shadow-md shadow-red-950/40 group-hover:scale-105 transition">
              V
            </span>
            <div className="text-left">
              <span className="block text-base font-bold tracking-tight text-[#F5F5F6] group-hover:text-white transition">
                Veritas
              </span>
              <span className="block text-[9px] font-mono tracking-widest uppercase text-[#71717A]">
                Equity Research
              </span>
            </div>
          </Link>
          <p className="mt-3 text-xs text-[#A1A1AA]">
            Research Smarter. Verify Everything.
          </p>
        </div>

        {/* Auth Card */}
        <div className="rounded-2xl border border-[#282D36] bg-[#111318] p-6 shadow-xl sm:p-8">
          {/* Mode Switcher */}
          <div className="mb-6 grid grid-cols-2 gap-1 rounded-xl bg-[#171A20] p-1 border border-[#282D36]">
            <button
              type="button"
              onClick={() => switchMode("login")}
              className={`rounded-lg py-2 text-xs font-semibold transition ${
                mode === "login"
                  ? "bg-[#282D36] text-[#F5F5F6] shadow-sm"
                  : "text-[#71717A] hover:text-[#A1A1AA]"
                }`}
            >
              Sign In
            </button>
            <button
              type="button"
              onClick={() => switchMode("register")}
              className={`rounded-lg py-2 text-xs font-semibold transition ${
                mode === "register"
                  ? "bg-[#282D36] text-[#F5F5F6] shadow-sm"
                  : "text-[#71717A] hover:text-[#A1A1AA]"
                }`}
            >
              Create Account
            </button>
          </div>

          {/* Single Unified Google Sign-In Button */}
          <div className="mb-5 space-y-2.5">
            <button
              type="button"
              onClick={handleGoogleSignIn}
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
              <span>{busy === "google" ? "Authenticating with Google..." : "Continue with Google"}</span>
            </button>

            <div className="relative my-4 flex items-center justify-center">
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
    </main>
  );
}
