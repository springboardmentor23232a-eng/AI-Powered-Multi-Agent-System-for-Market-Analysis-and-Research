import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { api, ApiError, setUnauthorizedHandler, tokenStore } from "../api/client";
import type { UserProfile } from "../api/types";

interface AuthState {
  authenticated: boolean;
  sessionExpired: boolean;
  profile: UserProfile | null;
  profileError: string | null;
  signIn: (email: string, password: string, mode: "login" | "register", fullName?: string, confirmPassword?: string) => Promise<void>;
  signOut: () => void;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const navigate = useNavigate();
  const location = useLocation();
  const [token, setToken] = useState<string | null>(() => tokenStore.get());
  const [sessionExpired, setSessionExpired] = useState(false);
  const [profile, setProfile] = useState<UserProfile | null>(null);
  const [profileError, setProfileError] = useState<string | null>(null);

  useEffect(() => {
    setUnauthorizedHandler(() => {
      tokenStore.clear();
      setToken(null);
      setSessionExpired(true);
      setProfile(null);
      if (location.pathname !== "/session-expired") {
        navigate("/session-expired", { replace: true, state: { from: location } });
      }
    });
    return () => setUnauthorizedHandler(null);
  }, [location, navigate]);

  useEffect(() => {
    if (!token) {
      setProfile(null);
      setProfileError(null);
      return;
    }
    let active = true;
    api.me().then((user) => {
      if (active) {
        setProfile(user);
        setProfileError(null);
      }
    }).catch((error: unknown) => {
      if (active && !(error instanceof ApiError && error.status === 401)) {
        setProfileError("Profile information is temporarily unavailable");
      }
    });
    return () => { active = false; };
  }, [token]);

  const signIn = useCallback(async (email: string, password: string, mode: "login" | "register", fullName?: string, confirmPassword?: string) => {
    const { access_token } = mode === "login"
      ? await api.login(email, password)
      : await api.register(email, password, fullName, confirmPassword);
    tokenStore.set(access_token);
    setSessionExpired(false);
    setProfile({ user_id: "", email, full_name: fullName?.trim() || null, preferences: null });
    setProfileError(null);
    setToken(access_token);
  }, []);

  const signOut = useCallback(() => {
    api.logout().catch(() => {});
    tokenStore.clear();
    setToken(null);
    setSessionExpired(false);
    setProfile(null);
    setProfileError(null);
  }, []);

  const value = useMemo(
    () => ({ authenticated: token !== null, sessionExpired, profile, profileError, signIn, signOut }),
    [token, sessionExpired, profile, profileError, signIn, signOut],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
