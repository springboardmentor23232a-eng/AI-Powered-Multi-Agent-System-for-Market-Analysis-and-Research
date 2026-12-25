/**
 * Multiple Named Watchlists Manager (Feature 9):
 * - Create & delete named watchlists stored in MongoDB
 * - Add currently selected stock (or any ticker) to a chosen watchlist
 * - Remove stocks, load stock in workspace, or jump to past research
 */
import { useState } from "react";
import { BookmarkPlus, FolderPlus, Layers, Trash2 } from "lucide-react";

export default function WatchlistManager({
  watchlists = [],
  selectedTicker,
  quote,
  onCreateWatchlist,
  onDeleteWatchlist,
  onAddStockToWatchlist,
  onRemoveStockFromWatchlist,
  onSelectStock,
}) {
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [customTicker, setCustomTicker] = useState("");
  const [targetListId, setTargetListId] = useState("");
  const [errorMsg, setErrorMsg] = useState("");

  async function handleCreate(e) {
    e.preventDefault();
    if (!name.trim()) return;
    setErrorMsg("");
    try {
      const created = await onCreateWatchlist({
        name: name.trim(),
        description: description.trim() || undefined,
      });
      setName("");
      setDescription("");
      if (created?.id) setTargetListId(created.id);
    } catch (err) {
      setErrorMsg(err.response?.data?.detail || "Failed to create watchlist.");
    }
  }

  async function handleAddStock(e) {
    e.preventDefault();
    const listId = targetListId || watchlists[0]?.id;
    const tickerToAdd = (customTicker || selectedTicker || "").trim().toUpperCase();
    if (!listId || !tickerToAdd) return;
    setErrorMsg("");
    try {
      await onAddStockToWatchlist(listId, {
        ticker: tickerToAdd,
        exchange: quote?.symbol === tickerToAdd ? quote.exchange : undefined,
        company_name: quote?.symbol === tickerToAdd ? quote.company_name : undefined,
      });
      setCustomTicker("");
    } catch (err) {
      setErrorMsg(err.response?.data?.detail || "Failed to add stock to watchlist.");
    }
  }

  return (
    <div className="space-y-5">
      {/* Create Named Watchlist */}
      <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5 space-y-4">
        <div className="flex items-center gap-2 text-sm font-semibold text-white">
          <FolderPlus className="h-4 w-4 text-emerald-400" />
          Create Named Watchlist
        </div>

        <form onSubmit={handleCreate} className="grid grid-cols-1 md:grid-cols-3 gap-3">
          <input
            type="text"
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Watchlist name (e.g. Indian IT Leaders)"
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white placeholder-slate-500 focus:border-emerald-500 focus:outline-none"
          />
          <input
            type="text"
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="Optional description"
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white placeholder-slate-500 focus:border-emerald-500 focus:outline-none"
          />
          <button
            type="submit"
            className="rounded-lg bg-emerald-500 px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-emerald-400 transition"
          >
            Create Watchlist
          </button>
        </form>

        {/* Quick Add Stock to Named Watchlist */}
        {watchlists.length > 0 && (
          <form
            onSubmit={handleAddStock}
            className="pt-3 border-t border-slate-800 flex flex-wrap items-center gap-2.5 text-xs"
          >
            <select
              value={targetListId || watchlists[0]?.id || ""}
              onChange={(e) => setTargetListId(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-white focus:border-emerald-500 focus:outline-none"
            >
              {watchlists.map((w) => (
                <option key={w.id} value={w.id}>
                  {w.name} ({w.stocks?.length || 0})
                </option>
              ))}
            </select>
            <input
              type="text"
              value={customTicker}
              onChange={(e) => setCustomTicker(e.target.value)}
              placeholder={
                selectedTicker
                  ? `Add ticker (default: ${selectedTicker})`
                  : "Enter ticker (e.g. TCS.NS, AAPL)"
              }
              className="flex-1 min-w-[200px] rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-white placeholder-slate-500 focus:border-emerald-500 focus:outline-none"
            />
            <button
              type="submit"
              className="inline-flex items-center gap-1.5 rounded-lg bg-sky-500 px-3.5 py-2 font-semibold text-slate-950 hover:bg-sky-400"
            >
              <BookmarkPlus className="h-3.5 w-3.5" />
              Add Stock
            </button>
          </form>
        )}

        {errorMsg && (
          <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-300">
            {errorMsg}
          </div>
        )}
      </div>

      {/* Watchlists Grid */}
      {watchlists.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-slate-800 bg-slate-900/40 p-8 text-center text-xs text-slate-400">
          No named watchlists created yet. Create one above to organize your researched stocks.
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {watchlists.map((wl) => (
            <div
              key={wl.id}
              className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5 space-y-3"
            >
              <div className="flex items-start justify-between gap-2">
                <div>
                  <div className="flex items-center gap-2 text-sm font-semibold text-white">
                    <Layers className="h-4 w-4 text-emerald-400" />
                    {wl.name}
                  </div>
                  {wl.description && (
                    <p className="text-[11px] text-slate-400 mt-0.5">{wl.description}</p>
                  )}
                </div>
                <button
                  type="button"
                  onClick={() => onDeleteWatchlist(wl.id)}
                  title="Delete watchlist"
                  className="p-1 text-slate-500 hover:text-rose-400"
                >
                  <Trash2 className="h-4 w-4" />
                </button>
              </div>

              {!wl.stocks?.length ? (
                <p className="text-xs text-slate-500">No stocks in this watchlist yet.</p>
              ) : (
                <div className="space-y-2">
                  {wl.stocks.map((st) => (
                    <div
                      key={st.ticker}
                      className="flex items-center justify-between rounded-xl border border-slate-800 bg-slate-950/60 px-3 py-2 text-xs"
                    >
                      <button
                        type="button"
                        onClick={() => onSelectStock(st.ticker)}
                        className="text-left min-w-0 flex-1 hover:text-emerald-400"
                      >
                        <div className="font-semibold text-white">{st.ticker}</div>
                        <div className="text-[11px] text-slate-400 truncate">
                          {st.company_name || st.exchange || "Click to analyze"}
                        </div>
                      </button>
                      <button
                        type="button"
                        onClick={() => onRemoveStockFromWatchlist(wl.id, st.ticker)}
                        title="Remove stock"
                        className="p-1 text-slate-500 hover:text-rose-400"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  ))}
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
