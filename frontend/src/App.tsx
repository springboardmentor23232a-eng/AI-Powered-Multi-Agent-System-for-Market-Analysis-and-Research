import { useEffect, useState } from "react";
import { BrowserRouter, Link, Navigate, Route, Routes, useLocation } from "react-router-dom";
import { api } from "./api/client";
import { AuthProvider, useAuth } from "./auth/AuthContext";
import { ThemeProvider } from "./theme/ThemeContext";
import Layout from "./components/Layout";
import Icon from "./components/Icon";
import HistoryPage from "./pages/HistoryPage";
import HomePage from "./pages/HomePage";
import LandingPage from "./pages/LandingPage";
import LoginPage from "./pages/LoginPage";
import PreferencesPage from "./pages/PreferencesPage";
import ResearchHubPage from "./pages/ResearchHubPage";
import ResearchPage from "./pages/ResearchPage";
import StockResearchPage from "./pages/StockResearchPage";
import WatchlistPage from "./pages/WatchlistPage";

function Protected() {
  const { authenticated, loading, sessionExpired } = useAuth();
  const location = useLocation();
  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-900 text-slate-400">
        <span className="text-sm font-medium animate-pulse">Loading Veritas session...</span>
      </div>
    );
  }
  return authenticated
    ? <Layout />
    : <Navigate to={sessionExpired ? "/session-expired" : "/login"} replace state={{ from: location }} />;
}

function SessionExpiredPage() {
  const location = useLocation();
  const from = location.state && typeof location.state === "object" && "from" in location.state
    ? location.state.from
    : null;
  return (
    <main className="min-h-screen bg-[#08090B] px-4 py-8 flex items-center justify-center">
      <div className="w-full max-w-md rounded-2xl border border-[#282D36] bg-[#111318] p-8 text-center shadow-2xl">
        <div className="mx-auto mb-5 flex size-14 items-center justify-center rounded-2xl border border-red-900/40 bg-[#351014] text-[#E50914]">
          <Icon name="lock" size={24} />
        </div>
        <span className="font-mono text-[10px] font-bold uppercase tracking-widest text-[#E50914]">
          Security Notice
        </span>
        <h1 className="mt-1 text-xl font-bold tracking-tight text-[#F5F5F6]">Session Expired</h1>
        <p className="mx-auto mt-2 max-w-xs text-xs leading-relaxed text-[#71717A]">
          Your authenticated institutional research session has timed out. Please sign in again to continue your active analysis.
        </p>
        <Link
          to="/login"
          state={{ from }}
          className="mt-6 inline-flex w-full items-center justify-center rounded-xl bg-[#E50914] py-2.5 text-xs font-bold text-white shadow-sm transition hover:bg-[#C40812] focus-visible:outline-2 focus-visible:outline-[#E50914]"
        >
          Sign In to Resume Session
        </Link>
      </div>
    </main>
  );
}



function SyntheticDemoBanner() {
  const [isSynthetic, setIsSynthetic] = useState(false);

  useEffect(() => {
    api.health()
      .then((res) => {
        if (res.synthetic || res.provider === "synthetic") {
          setIsSynthetic(true);
        }
      })
      .catch(() => {});
  }, []);

  if (!isSynthetic) return null;

  return (
    <div
      role="alert"
      className="sticky top-0 z-50 flex items-center justify-center gap-2 bg-amber-500 px-4 py-1.5 text-center text-xs font-bold text-white shadow-sm"
    >
      <span aria-hidden="true">⚠️</span>
      <span>
        SYNTHETIC DEMO DATA: Running against offline synthetic fixtures for interface testing. Not live market prices.
      </span>
    </div>
  );
}

function HomeOrLanding() {
  const { authenticated, loading } = useAuth();
  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-900 text-slate-400">
        <span className="text-sm font-medium animate-pulse">Loading Veritas session...</span>
      </div>
    );
  }
  return authenticated ? <Layout><HomePage /></Layout> : <LandingPage />;
}

export default function App() {
  return (
    <ThemeProvider>
      <BrowserRouter>
        <AuthProvider>
        <SyntheticDemoBanner />
        <Routes>
          <Route path="/login" element={<LoginPage initialMode="login" />} />
          <Route path="/register" element={<LoginPage initialMode="register" />} />
          <Route path="/session-expired" element={<SessionExpiredPage />} />
          <Route path="/landing" element={<LandingPage />} />
          <Route path="/" element={<HomeOrLanding />} />
          <Route element={<Protected />}>
            <Route path="/research" element={<ResearchHubPage />} />
            <Route path="/research/:id" element={<ResearchPage />} />
            <Route path="/stocks/:ticker" element={<StockResearchPage />} />
            <Route path="/watchlist" element={<WatchlistPage />} />
            <Route path="/history" element={<HistoryPage />} />
            <Route path="/preferences" element={<PreferencesPage />} />
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </AuthProvider>
    </BrowserRouter>
    </ThemeProvider>
  );
}
