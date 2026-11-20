import { useEffect, useState } from "react";
import { BrowserRouter, Link, Navigate, Route, Routes, useLocation } from "react-router-dom";
import { api } from "./api/client";
import { AuthProvider, useAuth } from "./auth/AuthContext";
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
    <main className="auth-page min-h-screen px-5 py-10">
      <section className="auth-panel mx-auto flex min-h-[min(620px,calc(100vh-5rem))] max-w-5xl overflow-hidden rounded-3xl shadow-2xl">
        <div className="auth-art hidden flex-1 flex-col justify-between p-10 text-white md:flex">
          <Brand />
          <p className="max-w-sm text-lg leading-8 text-blue-100">
            Your session has ended. Sign in again to continue your research.
          </p>
        </div>
        <div className="flex flex-1 flex-col items-center justify-center bg-white px-7 py-12 text-center sm:px-12">
          <div className="mb-6 flex size-20 items-center justify-center rounded-full bg-blue-50 text-primary"><Icon name="lock" size={30} /></div>
          <p className="mb-2 text-sm font-bold uppercase tracking-[0.18em] text-primary">Session expired</p>
          <h1 className="text-3xl font-semibold text-slate-900">Please log in again</h1>
          <p className="mt-3 max-w-sm text-sm leading-6 text-slate-600">
            Your session is no longer active. Sign in to return to the page you were viewing.
          </p>
          <Link
            to="/login"
            state={{ from }}
            className="mt-8 inline-flex min-h-12 items-center justify-center rounded-xl bg-primary px-6 font-semibold text-white shadow-sm transition hover:bg-primary-hover focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"
          >
            Go to Login
          </Link>
        </div>
      </section>
    </main>
  );
}

function Brand() {
  return (
    <Link to="/" className="inline-flex items-center gap-3 text-white">
      <span className="flex size-11 items-center justify-center rounded-xl bg-primary text-xl font-bold" aria-hidden="true">V</span>
      <span>
        <span className="block text-xl font-bold tracking-tight">Veritas</span>
        <span className="block text-xs text-blue-100">Equity Research</span>
      </span>
    </Link>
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
  );
}
