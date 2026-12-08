import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, ApiError } from "../api/client";
import type { TaskSummary } from "../api/types";
import { StatusPill } from "../components/Badges";
import Icon from "../components/Icon";
import { shortDate } from "../lib/format";

const UNIVERSE_TICKERS = [
  { ticker: "TCS", name: "Tata Consultancy Services", sector: "Information Technology" },
  { ticker: "INFY", name: "Infosys Ltd", sector: "Information Technology" },
  { ticker: "RELIANCE", name: "Reliance Industries", sector: "Energy & Conglomerate" },
  { ticker: "HDFCBANK", name: "HDFC Bank Ltd", sector: "Financial Services" },
  { ticker: "ICICIBANK", name: "ICICI Bank Ltd", sector: "Financial Services" },
  { ticker: "SBIN", name: "State Bank of India", sector: "Financial Services" },
  { ticker: "BHARTIARTL", name: "Bharti Airtel Ltd", sector: "Telecommunications" },
  { ticker: "ITC", name: "ITC Ltd", sector: "Consumer Goods" },
  { ticker: "HINDUNILVR", name: "Hindustan Unilever Ltd", sector: "Consumer Goods" },
  { ticker: "LT", name: "Larsen & Toubro Ltd", sector: "Engineering & Capital Goods" },
  { ticker: "BAJFINANCE", name: "Bajaj Finance Ltd", sector: "Financial Services" },
  { ticker: "KOTAKBANK", name: "Kotak Mahindra Bank Ltd", sector: "Financial Services" },
  { ticker: "AXISBANK", name: "Axis Bank Ltd", sector: "Financial Services" },
  { ticker: "TATAMOTORS", name: "Tata Motors Ltd", sector: "Automobile" },
  { ticker: "MARUTI", name: "Maruti Suzuki India Ltd", sector: "Automobile" },
  { ticker: "NTPC", name: "NTPC Ltd", sector: "Power & Utilities" },
  { ticker: "POWERGRID", name: "Power Grid Corp of India", sector: "Power & Utilities" },
  { ticker: "ONGC", name: "Oil & Natural Gas Corp", sector: "Energy & Utilities" },
  { ticker: "ULTRACEMCO", name: "UltraTech Cement Ltd", sector: "Materials & Construction" },
  { ticker: "NESTLEIND", name: "Nestle India Ltd", sector: "Consumer Goods" },
] as const;

const AGENT_PIPELINE = [
  { step: "01", name: "Supervisor Planner", desc: "Validates ticker scope and warms cached data snapshots" },
  { step: "02", name: "Fundamental Agent", desc: "Calculates valuation ratios, margins, and multi-year financials" },
  { step: "03", name: "Technical Agent", desc: "Computes DMAs, RSI(14), MACD, and price trend indicators" },
  { step: "04", name: "News & Sentiment", desc: "Ingests RSS headlines and evaluates event sentiment" },
  { step: "05", name: "Risk & Contradiction", desc: "Calculates volatility, drawdown, and identifies cross-agent conflicts" },
  { step: "06", name: "Deterministic Verifier", desc: "Audits every FACT, CALC, and AI claim against stored sources" },
  { step: "07", name: "Dossier Synthesizer", desc: "Assembles structured Markdown report with evidence citations" },
] as const;

const SUPPORTED_MARKETS = ["NSE", "BSE", "NASDAQ", "NYSE"] as const;

export default function ResearchHubPage() {
  const navigate = useNavigate();
  const [tasks, setTasks] = useState<TaskSummary[]>([]);
  const [selectedMarket, setSelectedMarket] = useState<string>("NSE");
  const [universeItems, setUniverseItems] = useState<{ ticker: string; name: string; sector: string }[]>(
    UNIVERSE_TICKERS.map((x) => ({ ...x })),
  );
  const [selectedTicker, setSelectedTicker] = useState("TCS");
  const [asOfReplay, setAsOfReplay] = useState("");
  const [launching, setLaunching] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadTasks = useCallback(async () => {
    try {
      const history = await api.history();
      setTasks(history);
    } catch {
      setError("Unable to retrieve research tasks history");
    }
  }, []);

  useEffect(() => {
    loadTasks();
  }, [loadTasks]);

  useEffect(() => {
    api.universe(selectedMarket)
      .then((res) => {
        if (res.items.length > 0) {
          setUniverseItems(res.items);
          if (!res.items.some((item) => item.ticker === selectedTicker)) {
            setSelectedTicker(res.items[0].ticker);
          }
        }
      })
      .catch(() => {});
  }, [selectedMarket]);

  async function handleLaunch() {
    if (!selectedTicker) return;
    setLaunching(true);
    setError(null);
    try {
      const res = await api.startResearch(selectedTicker, asOfReplay || undefined, selectedMarket);
      navigate(`/research/${res.task_id}`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to launch research workflow");
      setLaunching(false);
    }
  }

  const activeTasks = tasks.filter((t) => t.status === "running" || t.status === "queued");
  const completedTasks = tasks.filter((t) => t.status === "completed" || t.status === "partial");

  return (
    <div className="space-y-6">
      {/* Breadcrumb Navigation */}
      <nav aria-label="Breadcrumb" className="flex items-center gap-2 text-xs text-zinc-400">
        <Link to="/" className="hover:text-white transition font-medium">Dashboard</Link>
        <span>/</span>
        <span className="font-semibold text-zinc-200">Multi-Agent Research Pipeline</span>
      </nav>

      {/* Header Banner */}
      <div className="rounded-2xl border border-[#282D36] bg-[#111318] p-6 shadow-xl space-y-2">
        <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h1 className="text-2xl font-bold tracking-tight text-white">
              Multi-Agent Research Pipeline
            </h1>
            <p className="mt-1 text-xs sm:text-sm text-zinc-400">
              Orchestrate autonomous specialized agents for fundamental, technical, news, and risk evaluations with strict evidence verification.
            </p>
          </div>
          <span className="inline-flex items-center gap-2 rounded-full bg-[#171A20] px-3.5 py-1 text-xs font-semibold text-zinc-300 border border-[#282D36]">
            <span className="size-2 rounded-full bg-emerald-400 animate-pulse" />
            <span>LangGraph Supervisor Active</span>
          </span>
        </div>
      </div>

      {error && (
        <div role="alert" className="rounded-xl border border-rose-900/60 bg-rose-950/20 p-4 text-xs font-semibold text-rose-400">
          {error}
        </div>
      )}

      {/* Launch New Stock Research Card */}
      <div className="rounded-2xl border border-[#282D36] bg-[#111318] p-6 shadow-xl space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#282D36] pb-3">
          <div>
            <h2 className="text-base font-bold text-white">Launch New Stock Research</h2>
            <p className="text-xs text-zinc-400">Select any supported {selectedMarket} company and initiate parallel multi-agent analysis.</p>
          </div>
          <div className="flex flex-wrap items-center gap-1.5">
            {SUPPORTED_MARKETS.map((mkt) => (
              <button
                key={mkt}
                type="button"
                onClick={() => setSelectedMarket(mkt)}
                className={`rounded-full px-3 py-1 text-xs font-semibold border transition ${
                  selectedMarket === mkt
                    ? "bg-[#E50914] text-white border-[#E50914]"
                    : "bg-[#171A20] text-zinc-300 border-[#282D36] hover:border-zinc-500"
                }`}
              >
                {mkt}
              </button>
            ))}
            <span className="text-xs font-semibold text-zinc-400 ml-1">{universeItems.length} Equities</span>
          </div>
        </div>

        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <div>
            <label htmlFor="ticker-select" className="block text-xs font-bold uppercase tracking-wider text-zinc-400 mb-1.5">
              Select Company Ticker
            </label>
            <select
              id="ticker-select"
              value={selectedTicker}
              onChange={(e) => setSelectedTicker(e.target.value)}
              className="w-full rounded-xl border border-[#282D36] bg-[#171A20] py-2.5 px-3 text-sm text-white focus:border-[#E50914] focus:outline-none"
            >
              {universeItems.map((item) => (
                <option key={item.ticker} value={item.ticker}>
                  {item.ticker} — {item.name} ({item.sector})
                </option>
              ))}
            </select>
          </div>

          <div>
            <label htmlFor="replay-date" className="block text-xs font-bold uppercase tracking-wider text-zinc-400 mb-1.5">
              Historical Replay (Optional As-Of Date)
            </label>
            <input
              id="replay-date"
              type="date"
              max={new Date().toISOString().slice(0, 10)}
              value={asOfReplay}
              onChange={(e) => setAsOfReplay(e.target.value)}
              placeholder="Latest session close"
              className="w-full rounded-xl border border-[#282D36] bg-[#171A20] py-2 px-3 text-sm text-white focus:border-[#E50914] focus:outline-none"
            />
            <p className="mt-1 text-[11px] text-zinc-500">Leave blank for latest completed session (15:30 IST).</p>
          </div>

          <div className="sm:col-span-2 lg:col-span-1 flex flex-col justify-end">
            <button
              type="button"
              onClick={handleLaunch}
              disabled={launching}
              className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-[#E50914] py-2.5 px-4 text-sm font-semibold text-white shadow-md shadow-red-950/50 hover:bg-[#c40812] transition disabled:opacity-50"
            >
              <Icon name="search" size={16} />
              <span>{launching ? "Initiating Agents..." : "Start Research Workflow"}</span>
            </button>
            <p className="mt-1 text-center text-[11px] text-zinc-500">
              Parallel execution · Bounded provider retries
            </p>
          </div>
        </div>

        {/* Quick Stock Chips */}
        <div>
          <span className="block text-xs font-semibold text-zinc-400 mb-2">Quick Select ({selectedMarket}):</span>
          <div className="flex flex-wrap gap-1.5">
            {universeItems.map((t) => (
              <button
                key={t.ticker}
                type="button"
                onClick={() => setSelectedTicker(t.ticker)}
                className={`rounded-lg px-2.5 py-1 text-xs font-bold transition ${
                  selectedTicker === t.ticker
                    ? "bg-[#E50914] text-white shadow-sm"
                    : "bg-[#171A20] text-zinc-300 hover:bg-[#1C2028] border border-[#282D36]"
                }`}
              >
                {t.ticker}
              </button>
            ))}
          </div>
        </div>
      </div>

      {/* Active Running Tasks (if any) */}
      {activeTasks.length > 0 && (
        <div className="rounded-2xl border border-blue-900/60 bg-[#111318] p-6 shadow-xl space-y-4">
          <div className="flex items-center gap-2">
            <span className="size-2 rounded-full bg-blue-400 animate-ping" />
            <h2 className="text-base font-bold text-white">Active Research Workflows ({activeTasks.length})</h2>
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            {activeTasks.map((task) => (
              <div
                key={task.task_id}
                className="flex items-center justify-between rounded-xl border border-[#282D36] bg-[#171A20] p-4 shadow-sm"
              >
                <div>
                  <div className="flex items-center gap-2">
                    <span className="font-bold text-white">{task.ticker}</span>
                    <StatusPill status={task.status} />
                  </div>
                  <p className="mt-1 text-xs text-zinc-400">
                    Started {shortDate(task.created_at)} · {task.requested_period || "2y"}
                  </p>
                </div>
                <Link
                  to={`/research/${task.task_id}`}
                  className="rounded-lg bg-[#E50914] px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-[#c40812] transition"
                >
                  View Live Progress →
                </Link>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* 7-Agent Architecture Flow Visualizer */}
      <div className="rounded-2xl border border-[#282D36] bg-[#111318] p-6 shadow-xl space-y-4">
        <div>
          <h2 className="text-base font-bold text-white">Multi-Agent Workflow Stages</h2>
          <p className="text-xs text-zinc-400">
            Autonomous execution architecture coordinated by the LangGraph Supervisor.
          </p>
        </div>

        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {AGENT_PIPELINE.map((stage) => (
            <div key={stage.step} className="rounded-xl border border-[#282D36] bg-[#171A20] p-3.5 space-y-1 hover:border-zinc-700 transition">
              <span className="text-[10px] font-bold font-mono text-[#E50914] uppercase">{stage.step}</span>
              <h3 className="text-xs font-bold text-white">{stage.name}</h3>
              <p className="text-[11px] text-zinc-400 leading-relaxed">{stage.desc}</p>
            </div>
          ))}
        </div>
      </div>

      {/* Recent Research Dossiers Archive */}
      <div className="rounded-2xl border border-[#282D36] bg-[#111318] p-6 shadow-xl space-y-4">
        <div className="flex items-center justify-between border-b border-[#282D36] pb-3">
          <div>
            <h2 className="text-base font-bold text-white">Recent Research Dossiers</h2>
            <p className="text-xs text-zinc-400">Completed analyst evaluations with verified claim citations.</p>
          </div>
          <Link to="/history" className="text-xs font-semibold text-[#E50914] hover:underline">
            View All History ({tasks.length}) →
          </Link>
        </div>

        {completedTasks.length === 0 ? (
          <div className="py-8 text-center text-xs text-zinc-500">
            No completed research reports available yet. Launch your first research task above.
          </div>
        ) : (
          <div className="divide-y divide-[#282D36]">
            {completedTasks.slice(0, 8).map((t) => (
              <div key={t.task_id} className="flex flex-col sm:flex-row sm:items-center justify-between py-3 gap-2">
                <div className="flex items-center gap-3">
                  <div className="flex size-9 items-center justify-center rounded-lg bg-[#171A20] border border-[#282D36] text-white font-bold text-xs uppercase shadow-sm">
                    {t.ticker.slice(0, 3)}
                  </div>
                  <div>
                    <div className="flex items-center gap-2">
                      <Link to={`/stocks/${t.ticker}?market=${encodeURIComponent(t.market || "NSE")}`} className="font-bold text-xs sm:text-sm text-white hover:text-[#E50914] transition">
                        {t.company_name ? `${t.company_name} (${t.ticker})` : t.ticker}
                      </Link>
                      <StatusPill status={t.status} />
                    </div>
                    <div className="mt-0.5 flex flex-wrap items-center gap-2 text-xs text-zinc-400">
                      <span>{t.market || "NSE"}</span>
                      <span>·</span>
                      <span>{t.requested_period || "2y"}</span>
                      <span>·</span>
                      <span>{shortDate(t.created_at)}</span>
                    </div>
                  </div>
                </div>

                <div className="flex items-center gap-2.5 sm:self-center">
                  <Link
                    to={`/research/${t.task_id}`}
                    className="rounded-lg bg-[#171A20] hover:bg-[#1C2028] border border-[#282D36] px-3 py-1.5 text-xs font-semibold text-zinc-200 transition"
                  >
                    Open Dossier →
                  </Link>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
