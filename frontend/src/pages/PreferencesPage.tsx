import { useEffect, useState, type FormEvent } from "react";
import { api, ApiError } from "../api/client";
import type { Preferences } from "../api/types";
import Icon from "../components/Icon";

const MARKET_OPTIONS = [
  { value: "NSE", label: "NSE — National Stock Exchange of India", disabled: false },
  { value: "BSE", label: "BSE — BSE Ltd., India", disabled: false },
  { value: "NASDAQ", label: "NASDAQ — US Stock Exchange (Disabled)", disabled: true },
  { value: "NYSE", label: "NYSE — New York Stock Exchange (Disabled)", disabled: true },
];

const PERIOD_OPTIONS = [
  { value: "1mo", label: "1 Month (1mo) — Short-term tactical" },
  { value: "3mo", label: "3 Months (3mo) — Quarterly cycle" },
  { value: "6mo", label: "6 Months (6mo) — Medium-term trend" },
  { value: "1y", label: "1 Year (1y) — Annual cycle" },
  { value: "5y", label: "5 Years (5y) — Long-term macro cycle" },
];

export default function PreferencesPage() {
  const [, setPrefs] = useState<Preferences>({ market: "NSE", analysis_period: "1y" });
  const [selectedMarket, setSelectedMarket] = useState("NSE");
  const [selectedPeriod, setSelectedPeriod] = useState("1y");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [toast, setToast] = useState<string | null>(null);

  useEffect(() => {
    api.preferences()
      .then((data) => {
        setPrefs(data);
        setSelectedMarket(data.market || "NSE");
        setSelectedPeriod(data.analysis_period || "1y");
      })
      .catch((err) => {
        setError(err instanceof ApiError ? err.message : "Failed to load preferences");
      })
      .finally(() => setLoading(false));
  }, []);

  async function handleSave(e: FormEvent) {
    e.preventDefault();
    try {
      setSaving(true);
      setError(null);
      const updated = await api.setPreferences({
        market: selectedMarket,
        analysis_period: selectedPeriod,
      });
      setPrefs(updated);
      setToast("Preferences saved successfully");
      setTimeout(() => setToast(null), 3000);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to save preferences");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="max-w-2xl space-y-6">
      {/* Page Header */}
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-navy-900">Preferences</h1>
        <p className="mt-1 text-sm text-slate-500">
          Configure default market exchange and analysis parameters for your equity research workspace.
        </p>
      </div>

      {/* Notifications */}
      {error && (
        <div role="alert" className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">
          {error}
        </div>
      )}
      {toast && (
        <div role="status" className="flex items-center gap-2 rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-sm font-medium text-emerald-800 shadow-sm transition">
          <Icon name="check" size={18} />
          <span>{toast}</span>
        </div>
      )}

      {loading ? (
        <div className="rounded-2xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500 shadow-card">
          Loading preferences...
        </div>
      ) : (
        <form onSubmit={handleSave} className="space-y-6">
          {/* Market Selection Card */}
          <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-card">
            <div className="flex items-start justify-between">
              <div>
                <h2 className="text-base font-semibold text-navy-900">Research Market</h2>
                <p className="mt-0.5 text-xs text-slate-500">
                  Target exchange for stock discovery, historical quotes, and company filings.
                </p>
              </div>
              <span className="inline-flex items-center gap-1 rounded-full bg-black px-2.5 py-1 text-xs font-bold text-white border border-black">
                <span>{selectedMarket} Active</span>
              </span>
            </div>

            <div className="mt-4 space-y-3">
              <label htmlFor="market-select" className="block text-xs font-semibold uppercase tracking-wider text-slate-500">
                Exchange
              </label>
              <select
                id="market-select"
                value={selectedMarket}
                onChange={(e) => setSelectedMarket(e.target.value)}
                className="w-full rounded-xl border border-slate-300 bg-white px-4 py-2.5 text-sm text-slate-900 focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary/20"
              >
                {MARKET_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value} disabled={opt.disabled}>
                    {opt.label}
                  </option>
                ))}
              </select>
              <p className="text-xs text-slate-400">
                National Stock Exchange (NSE) and Bombay Stock Exchange (BSE) are enabled for equity research. US exchanges (NASDAQ, NYSE) are shown per specification and rejected by the server if requested.
              </p>
            </div>
          </div>

          {/* Analysis Period Card */}
          <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-card">
            <h2 className="text-base font-semibold text-navy-900">Default Analysis Lookback Period</h2>
            <p className="mt-0.5 text-xs text-slate-500">
              The historical window applied when running technical, fundamental, and risk evaluations.
            </p>

            <div className="mt-4 space-y-3">
              <label htmlFor="analysis-period" className="block text-xs font-semibold uppercase tracking-wider text-slate-500">
                Lookback Window
              </label>
              <select
                id="analysis-period"
                value={selectedPeriod}
                onChange={(e) => setSelectedPeriod(e.target.value)}
                className="w-full rounded-xl border border-slate-300 bg-white px-4 py-2.5 text-sm text-slate-900 focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary/20"
              >
                {PERIOD_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
              <p className="text-xs text-slate-400">
                Individual research tasks can also override this with custom dates using Replay mode.
              </p>
            </div>
          </div>

          {/* Save Action */}
          <div className="flex items-center justify-end gap-3 pt-2">
            <button
              type="submit"
              disabled={saving}
              className="inline-flex min-h-11 items-center justify-center rounded-xl bg-[#ff0000] px-6 text-sm font-bold text-white shadow-sm transition hover:bg-[#cc0000] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#ff0000] disabled:opacity-50"
            >
              {saving ? "Saving..." : "Save Preferences"}
            </button>
          </div>
        </form>
      )}
    </div>
  );
}
