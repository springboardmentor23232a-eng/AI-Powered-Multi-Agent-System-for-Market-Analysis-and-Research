import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { api, ApiError, setUnauthorizedHandler } from "../api/client";
import type { UserProfile } from "../api/types";

interface AuthState {
  authenticated: boolean;
  loading: boolean;
  sessionExpired: boolean;
  profile: UserProfile | null;
  profileError: string | null;
  signIn: (email: string, password: string, mode: "login" | "register", fullName?: string, confirmPassword?: string) => Promise<void>;
  signInWithGoogle: (id_token?: string, code?: string, email?: string, name?: string, nonce?: string) => Promise<void>;
  signOut: () => void;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const navigate = useNavigate();
  const location = useLocation();
  const [profile, setProfile] = useState<UserProfile | null>(null);
  const [loading, setLoading] = useState(true);
  const [sessionExpired, setSessionExpired] = useState(false);
  const [profileError, setProfileError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    api.me()
      .then((user) => {
        if (active) {
          setProfile(user);
          setProfileError(null);
        }
      })
      .catch((error: unknown) => {
        if (active) {
          setProfile(null);
          if (!(error instanceof ApiError && error.status === 401)) {
            setProfileError("Profile information is temporarily unavailable");
          }
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    setUnauthorizedHandler(() => {
      setProfile(null);
      setSessionExpired(true);
      if (location.pathname !== "/session-expired") {
        navigate("/session-expired", { replace: true, state: { from: location } });
      }
    });
    return () => setUnauthorizedHandler(null);
  }, [location, navigate]);

  const signIn = useCallback(async (email: string, password: string, mode: "login" | "register", fullName?: string, confirmPassword?: string) => {
    if (mode === "login") {
      const user = await api.login(email, password);
      setSessionExpired(false);
      setProfile(user);
      setProfileError(null);
    } else {
      await api.register(email, password, fullName, confirmPassword);
    }
  }, []);

  const signInWithGoogle = useCallback(async (id_token?: string, code?: string, email?: string, name?: string, nonce?: string) => {
    const user = await api.googleLogin(id_token, code, email, name, nonce);
    setSessionExpired(false);
    setProfile(user);
    setProfileError(null);
  }, []);

  const signOut = useCallback(() => {
    api.logout().catch(() => {});
    setProfile(null);
    setSessionExpired(false);
    setProfileError(null);
  }, []);

  const value = useMemo(
    () => ({
      authenticated: profile !== null,
      loading,
      sessionExpired,
      profile,
      profileError,
      signIn,
      signInWithGoogle,
      signOut,
    }),
    [profile, loading, sessionExpired, profileError, signIn, signInWithGoogle, signOut],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
