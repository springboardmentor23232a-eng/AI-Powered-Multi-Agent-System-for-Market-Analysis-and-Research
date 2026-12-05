import { useCallback, useEffect, useState } from "react";
import { api } from "../api.js";
import { useAuth } from "../AuthContext.jsx";
import MarketStrip from "../components/MarketStrip.jsx";
import SiteHeader from "../components/SiteHeader.jsx";
import Preferences from "../components/Preferences.jsx";
import ResearchHistory from "../components/ResearchHistory.jsx";
import StockExplorer from "../components/StockExplorer.jsx";
import StartResearch from "../components/StartResearch.jsx";
import Watchlist from "../components/Watchlist.jsx";

export default function Dashboard() {
  const { user, logout } = useAuth();
  const [options, setOptions] = useState(null);
  const [prefs, setPrefs] = useState(null);
  const [historyKey, setHistoryKey] = useState(0);
  const [error, setError] = useState("");
  const refreshHistory = useCallback(() => setHistoryKey((k) => k + 1), []);

  // Load the user's saved preferences (and dropdown options) when the dashboard opens
  useEffect(() => {
    Promise.all([api("/options"), api("/preferences")])
      .then(([o, p]) => { setOptions(o); setPrefs(p); })
      .catch((e) => setError(e.message));
  }, []);

  return (
    <div id="top" className="page-fade relative min-h-screen overflow-x-clip">
      <SiteHeader user={user} market={prefs?.market || "NSE"} onLogout={logout} />
      <MarketStrip market={prefs?.market || "NSE"} />

      <main className="relative z-10 mx-auto max-w-7xl px-4 py-6">
        <h1 className="hero-title reveal mb-1 inline-block text-2xl font-bold">Research workspace</h1>
        <p className="reveal mb-6 text-sm text-slate-500" style={{ "--i": 1 }}>Search stocks, run the multi-agent research workflow, keep a watchlist and revisit consolidated reports.</p>
        {error && <div role="alert" className="mb-4 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">{error}</div>}

        {options && prefs && <div id="explorer" className="reveal scroll-mt-4" style={{ "--i": 2 }}><StockExplorer options={options} prefs={prefs} /></div>}
        {options && prefs && (
          <div className="grid gap-6 lg:grid-cols-3">
            <div className="reveal min-w-0 space-y-6 lg:col-span-1" style={{ "--i": 3 }}>
              <Preferences options={options} prefs={prefs} onSaved={setPrefs} />
              <div id="research" className="scroll-mt-4"><StartResearch options={options} prefs={prefs} onStarted={refreshHistory} /></div>
              <div id="watchlist" className="scroll-mt-4"><Watchlist prefs={prefs} onResearchStarted={refreshHistory} /></div>
            </div>
            <div id="history" className="reveal min-w-0 scroll-mt-4 lg:col-span-2" style={{ "--i": 4 }}>
              <ResearchHistory refreshKey={historyKey} />
            </div>
          </div>
        )}
        {!options && !error && (
          <div className="space-y-4" role="status" aria-label="Loading your workspace">
            <div className="skeleton h-40" /><div className="grid gap-4 lg:grid-cols-3"><div className="skeleton h-64" /><div className="skeleton h-64 lg:col-span-2" /></div>
          </div>
        )}
      </main>
    </div>
  );
}
