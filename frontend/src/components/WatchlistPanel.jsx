/**
 * Sidebar panel for:
 * 1. Workspace Preferences (Default Market & Period)
 * 2. Saved Watchlist Stocks
 * 3. MongoDB Research History (load or delete past reports)
 */
import { Bookmark, History, Settings, Trash2 } from "lucide-react";

export default function WatchlistPanel({
  items,
  selectedTicker,
  onSelectTicker,
  onRemoveTicker,
  preferences,
  onUpdatePreferences,
  historyItems = [],
  activeTaskId,
  onSelectHistory,
  onDeleteHistory,
}) {
  return (
    <div className="space-y-4">
      {/* Workspace Preferences */}
      <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-4">
        <div className="flex items-center gap-2 text-sm font-semibold text-white mb-3">
          <Settings className="h-4 w-4 text-emerald-400" />
          Workspace Preferences
        </div>

        <div className="space-y-3 text-xs">
          <div>
            <label className="block text-slate-400 mb-1">Default Market</label>
            <select
              value={preferences?.preferred_market || "ALL"}
              onChange={(e) =>
                onUpdatePreferences({ preferred_market: e.target.value })
              }
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-white focus:border-emerald-500 focus:outline-none"
            >
              <option value="ALL">All Markets (India + US)</option>
              <option value="INDIA">India (NSE / BSE)</option>
              <option value="US">United States (NYSE / Nasdaq)</option>
            </select>
          </div>

          <div>
            <label className="block text-slate-400 mb-1">Default Period</label>
            <select
              value={preferences?.default_period || "1y"}
              onChange={(e) =>
                onUpdatePreferences({ default_period: e.target.value })
              }
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-white focus:border-emerald-500 focus:outline-none"
            >
              <option value="3mo">3 Months</option>
              <option value="6mo">6 Months</option>
              <option value="1y">1 Year</option>
              <option value="3y">3 Years</option>
              <option value="5y">5 Years</option>
            </select>
          </div>
        </div>
      </div>

      {/* Watchlist / Saved Stocks */}
      <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-4">
        <div className="flex items-center justify-between mb-3">
          <div className="flex items-center gap-2 text-sm font-semibold text-white">
            <Bookmark className="h-4 w-4 text-emerald-400" />
            Watchlist ({items.length})
          </div>
        </div>

        {items.length === 0 ? (
          <p className="text-xs text-slate-500">
            Search any stock and click &ldquo;Save to Watchlist&rdquo; to track it here.
          </p>
        ) : (
          <div className="space-y-2">
            {items.map((item) => (
              <div
                key={item.ticker}
                className={`flex items-center justify-between rounded-xl border p-2.5 transition cursor-pointer ${
                  selectedTicker === item.ticker
                    ? "border-emerald-500/50 bg-emerald-500/10"
                    : "border-slate-800 bg-slate-950/60 hover:border-slate-700"
                }`}
                onClick={() => onSelectTicker(item.ticker)}
              >
                <div className="min-w-0">
                  <div className="text-xs font-semibold text-white truncate">
                    {item.ticker}
                  </div>
                  <div className="text-[11px] text-slate-400 truncate">
                    {item.company_name || item.exchange || "Saved stock"}
                  </div>
                </div>
                <button
                  type="button"
                  onClick={(e) => {
                    e.stopPropagation();
                    onRemoveTicker(item.ticker);
                  }}
                  title="Remove from watchlist"
                  className="p-1 text-slate-500 hover:text-rose-400"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Research History */}
      <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-4">
        <div className="flex items-center gap-2 text-sm font-semibold text-white mb-3">
          <History className="h-4 w-4 text-sky-400" />
          Research History ({historyItems.length})
        </div>

        {historyItems.length === 0 ? (
          <p className="text-xs text-slate-500">
            Run a Full AI Report to save multi-agent research reports here.
          </p>
        ) : (
          <div className="space-y-2 max-h-72 overflow-y-auto pr-1">
            {historyItems.map((h) => (
              <div
                key={h.task_id}
                onClick={() => onSelectHistory(h.task_id)}
                className={`flex items-center justify-between rounded-xl border p-2.5 transition cursor-pointer ${
                  activeTaskId === h.task_id
                    ? "border-sky-500/50 bg-sky-500/10"
                    : "border-slate-800 bg-slate-950/60 hover:border-slate-700"
                }`}
              >
                <div className="min-w-0">
                  <div className="text-xs font-semibold text-white truncate">
                    {h.ticker}{" "}
                    <span className="text-[10px] font-normal text-slate-400">
                      ({h.analysis_period?.toUpperCase()})
                    </span>
                  </div>
                  <div className="text-[10px] text-slate-400 truncate">
                    {new Date(h.created_at).toLocaleString()}
                  </div>
                </div>
                <button
                  type="button"
                  onClick={(e) => {
                    e.stopPropagation();
                    onDeleteHistory(h.task_id);
                  }}
                  title="Delete report"
                  className="p-1 text-slate-500 hover:text-rose-400"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
