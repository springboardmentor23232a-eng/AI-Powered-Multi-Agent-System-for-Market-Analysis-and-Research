import { useEffect, useState, type FormEvent } from "react";
import { api, ApiError } from "../api/client";
import type { Preferences } from "../api/types";
import Icon from "../components/Icon";

const MARKET_OPTIONS = [
  { value: "NSE", label: "NSE — National Stock Exchange of India (Primary)", disabled: false },
  { value: "BSE", label: "BSE — BSE Ltd., India (Secondary)", disabled: false },
  { value: "NASDAQ", label: "NASDAQ — US Stock Exchange (Disabled for India Equity)", disabled: true },
  { value: "NYSE", label: "NYSE — New York Stock Exchange (Disabled for India Equity)", disabled: true },
];

const PERIOD_OPTIONS = [
  { value: "1mo", label: "1 Month (1mo) — Short-term tactical window", desc: "Focuses on recent swing dynamics and earnings reaction" },
  { value: "3mo", label: "3 Months (3mo) — Quarterly earnings cycle", desc: "Standard institutional quarterly review period" },
  { value: "6mo", label: "6 Months (6mo) — Medium-term trend", desc: "Captures multi-month momentum and fundamental shifts" },
  { value: "1y", label: "1 Year (1y) — Annual cycle (Recommended)", desc: "Balanced fundamental, technical, and risk analysis" },
  { value: "5y", label: "5 Years (5y) — Long-term macro cycle", desc: "Full business cycle evaluation and long-term valuation metrics" },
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
      setToast("Workspace preferences updated successfully.");
      setTimeout(() => setToast(null), 3000);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to save preferences");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="max-w-3xl space-y-6">
      {/* Page Header */}
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-[#F5F5F6]">Workspace Preferences</h1>
        <p className="mt-1 text-xs text-[#71717A]">
          Configure default market exchange parameters, analysis lookback windows, and research environment settings.
        </p>
      </div>

      {/* Notifications */}
      {error && (
        <div role="alert" className="rounded-xl border border-red-900/50 bg-red-950/20 p-4 text-xs text-red-300">
          {error}
        </div>
      )}
      {toast && (
        <div role="status" className="flex items-center gap-2 rounded-xl border border-emerald-900/50 bg-[#111318] p-4 text-xs font-medium text-[#10B981] shadow-card transition">
          <Icon name="check" size={16} />
          <span>{toast}</span>
        </div>
      )}

      {loading ? (
        <div className="rounded-2xl border border-[#282D36] bg-[#111318] p-12 text-center text-xs text-[#A1A1AA]">
          <div className="mx-auto mb-3 flex size-8 animate-spin items-center justify-center rounded-full border-2 border-[#282D36] border-t-[#E50914]" />
          Loading workspace preferences...
        </div>
      ) : (
        <form onSubmit={handleSave} className="space-y-6">
          {/* Section 1: Market & Exchange */}
          <div className="rounded-2xl border border-[#282D36] bg-[#111318] p-6 shadow-card space-y-4">
            <div className="flex items-start justify-between border-b border-[#282D36]/80 pb-4">
              <div>
                <h2 className="text-sm font-semibold text-[#F5F5F6]">Primary Exchange & Universe</h2>
                <p className="mt-0.5 text-xs text-[#71717A]">
                  Default exchange target for company discovery, financial filings, and historical OHLCV data.
                </p>
              </div>
              <span className="inline-flex items-center gap-1.5 rounded-md border border-[#282D36] bg-[#171A20] px-2.5 py-1 text-[11px] font-mono font-medium text-[#10B981]">
                <span className="size-1.5 rounded-full bg-[#10B981]" />
                {selectedMarket} Active
              </span>
            </div>

            <div className="space-y-3">
              <label htmlFor="market-select" className="block text-[11px] font-semibold uppercase tracking-wider text-[#A1A1AA]">
                Selected Market
              </label>
              <select
                id="market-select"
                value={selectedMarket}
                onChange={(e) => setSelectedMarket(e.target.value)}
                className="w-full rounded-xl border border-[#282D36] bg-[#171A20] px-3.5 py-2.5 text-xs text-[#F5F5F6] focus:border-[#E50914] focus:outline-none focus:ring-1 focus:ring-[#E50914]"
              >
                {MARKET_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value} disabled={opt.disabled} className="bg-[#171A20] text-[#F5F5F6]">
                    {opt.label}
                  </option>
                ))}
              </select>
              <p className="text-[11px] text-[#71717A]">
                Veritas specializes in Indian equities. NSE (National Stock Exchange) is the benchmark index for the 20 liquid constituents tracked in this workspace. US exchanges are visible per specification and restricted by the server.
              </p>
            </div>
          </div>

          {/* Section 2: Default Analysis Horizon */}
          <div className="rounded-2xl border border-[#282D36] bg-[#111318] p-6 shadow-card space-y-4">
            <div className="border-b border-[#282D36]/80 pb-4">
              <h2 className="text-sm font-semibold text-[#F5F5F6]">Default Analysis Horizon</h2>
              <p className="mt-0.5 text-xs text-[#71717A]">
                The default historical window evaluated across technical indicators, financial statements, and multi-agent synthesis.
              </p>
            </div>

            <div className="space-y-3">
              <label htmlFor="analysis-period" className="block text-[11px] font-semibold uppercase tracking-wider text-[#A1A1AA]">
                Lookback Window
              </label>
              <select
                id="analysis-period"
                value={selectedPeriod}
                onChange={(e) => setSelectedPeriod(e.target.value)}
                className="w-full rounded-xl border border-[#282D36] bg-[#171A20] px-3.5 py-2.5 text-xs text-[#F5F5F6] focus:border-[#E50914] focus:outline-none focus:ring-1 focus:ring-[#E50914]"
              >
                {PERIOD_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value} className="bg-[#171A20] text-[#F5F5F6]">
                    {opt.label}
                  </option>
                ))}
              </select>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 pt-2">
                {PERIOD_OPTIONS.map((opt) => {
                  const isSelected = selectedPeriod === opt.value;
                  return (
                    <div
                      key={opt.value}
                      onClick={() => setSelectedPeriod(opt.value)}
                      className={`cursor-pointer rounded-xl border p-3 transition ${
                        isSelected
                          ? "border-[#E50914] bg-[#1C2028]"
                          : "border-[#282D36] bg-[#171A20]/50 hover:border-[#3E4552] hover:bg-[#171A20]"
                      }`}
                    >
                      <div className="flex items-center justify-between">
                        <span className={`text-xs font-semibold ${isSelected ? "text-[#F5F5F6]" : "text-[#A1A1AA]"}`}>
                          {opt.value.toUpperCase()}
                        </span>
                        {isSelected && <span className="text-[10px] font-mono text-[#E50914]">Selected</span>}
                      </div>
                      <p className="mt-1 text-[11px] text-[#71717A] line-clamp-1">{opt.desc}</p>
                    </div>
                  );
                })}
              </div>

              <p className="text-[11px] text-[#71717A] pt-1">
                Individual research runs can override this window at any time using the Replay Date Picker in the Research Hub.
              </p>
            </div>
          </div>

          {/* Section 3: Verification & Risk Parameters (Informational / Institutional Governance) */}
          <div className="rounded-2xl border border-[#282D36] bg-[#111318] p-6 shadow-card space-y-4">
            <div className="border-b border-[#282D36]/80 pb-4">
              <h2 className="text-sm font-semibold text-[#F5F5F6]">Institutional Research Governance</h2>
              <p className="mt-0.5 text-xs text-[#71717A]">
                Immutable analytical constraints enforced by the Veritas multi-agent verification engine.
              </p>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <div className="rounded-xl border border-[#282D36] bg-[#171A20] p-3.5">
                <div className="text-[10px] font-mono uppercase tracking-wider text-[#71717A]">Claim Verification</div>
                <div className="mt-1 text-sm font-bold font-mono text-[#10B981]">100% Citation Gate</div>
                <p className="mt-1 text-[10px] text-[#71717A]">Every synthetic claim must link to raw financial reports or computed metrics.</p>
              </div>

              <div className="rounded-xl border border-[#282D36] bg-[#171A20] p-3.5">
                <div className="text-[10px] font-mono uppercase tracking-wider text-[#71717A]">Replay Integrity</div>
                <div className="mt-1 text-sm font-bold font-mono text-[#F5F5F6]">Point-in-Time Lock</div>
                <p className="mt-1 text-[10px] text-[#71717A]">Future data leakage strictly blocked when evaluating past sessions.</p>
              </div>

              <div className="rounded-xl border border-[#282D36] bg-[#171A20] p-3.5">
                <div className="text-[10px] font-mono uppercase tracking-wider text-[#71717A]">Language Compliance</div>
                <div className="mt-1 text-sm font-bold font-mono text-[#E50914]">Zero Advisory Claims</div>
                <p className="mt-1 text-[10px] text-[#71717A]">Strict gate against prescriptive calls; pure quantitative intelligence only.</p>
              </div>
            </div>
          </div>

          {/* Save Action */}
          <div className="flex items-center justify-end gap-3 pt-2">
            <button
              type="submit"
              disabled={saving}
              className="inline-flex min-h-11 items-center justify-center rounded-xl bg-[#E50914] px-6 text-xs font-bold text-white shadow-sm transition hover:bg-[#C40812] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#E50914] disabled:opacity-50"
            >
              {saving ? "Saving Preferences..." : "Save Preferences"}
            </button>
          </div>
        </form>
      )}
    </div>
  );
}
