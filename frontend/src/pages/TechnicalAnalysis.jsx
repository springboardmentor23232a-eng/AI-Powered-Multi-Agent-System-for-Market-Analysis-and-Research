import { Activity, Search } from "lucide-react";
import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import DataQuality from "../components/DataQuality.jsx";
import ConditionsTable from "../components/technical/ConditionsTable.jsx";
import MLPanel from "../components/technical/MLPanel.jsx";
import { Explanations, StatCards, VerdictCard } from "../components/technical/Summary.jsx";
import TechCharts from "../components/technical/TechCharts.jsx";
import { Card, EmptyState, ErrorMessage, PageHeader, Select, Spinner, Tabs } from "../components/ui.jsx";
import useAsync from "../hooks/useAsync.js";
import { errorMessage } from "../services/api.js";
import { preferenceService, stockService } from "../services/endpoints.js";
import { technicalService } from "../services/technicalService.js";
import { MARKETS, PERIODS } from "../utils/constants.js";

export default function TechnicalAnalysis() {
  const [params, setParams] = useSearchParams();
  const symbol = params.get("symbol");
  const market = params.get("market") || "NSE";
  const name = params.get("name") || "";
  const prefs = useAsync(preferenceService.get, []);
  const recent = useAsync(technicalService.recent, []);
  const [period, setPeriod] = useState(null);
  const [q, setQ] = useState("");
  const [mkt, setMkt] = useState("ALL");
  const [search, setSearch] = useState({ loading: false, error: null, results: null });
  const [tab, setTab] = useState("summary");
  const effective = period || prefs.data?.analysis_period || "1y";

  useEffect(() => { if (prefs.data && mkt === "ALL") setMkt(prefs.data.preferred_market); }, [prefs.data]); // eslint-disable-line
  const report = useAsync(
    () => (!symbol || prefs.loading ? Promise.resolve(null) : technicalService.report(symbol, market, effective)),
    [symbol, market, effective, prefs.loading]);
  useEffect(() => { if (report.data) recent.run(); }, [report.data?.snapshot_id]); // eslint-disable-line

  const doSearch = async (e) => {
    e.preventDefault();
    if (q.trim().length < 2) return setSearch({ loading: false, error: "Enter at least 2 characters.", results: null });
    setSearch({ loading: true, error: null, results: null });
    try {
      const res = await stockService.search(q.trim(), mkt === "ALL" ? undefined : mkt); // existing Module 1 search
      setSearch({ loading: false, error: null, results: res.results });
    } catch (er) { setSearch({ loading: false, error: errorMessage(er), results: null }); }
  };
  const analyse = (sym, m, n) => { setParams({ symbol: sym, market: m || "NSE", name: n || "" }); setTab("summary"); window.scrollTo({ top: 0 }); };
  const r = report.data;

  return (
    <>
      <PageHeader title="Technical Analysis" subtitle="Moving averages, RSI, MACD and volatility from validated historical prices, plus two machine-learning models. Indicators describe the past; they are not predictions." />
      <Card>
        <form className="flex flex-col gap-3 sm:flex-row" onSubmit={doSearch}>
          <input className="input flex-1" placeholder="Company name or ticker (e.g. Reliance, AAPL)" value={q} onChange={(e) => setQ(e.target.value)} />
          <Select className="sm:w-40" value={mkt} onChange={setMkt} options={[{ value: "ALL", label: "All markets" }, ...MARKETS]} />
          <button className="btn-primary"><Search className="h-4 w-4" /> Search</button>
        </form>
        {search.loading && <Spinner label="Searching…" />}
        <div className="mt-3"><ErrorMessage message={search.error} /></div>
        {search.results && (!search.results.length ? <p className="mt-3 text-sm text-slate-500">No companies found.</p> : (
          <ul className="mt-3 divide-y divide-slate-100 dark:divide-slate-800">
            {search.results.map((s) => (
              <li key={s.symbol} className="flex flex-wrap items-center justify-between gap-2 py-2.5">
                <div><p className="font-medium">{s.name || s.symbol}</p><p className="text-xs text-slate-500">{s.symbol} · {s.exchange}</p></div>
                <button className="btn-primary" onClick={() => analyse(s.symbol, s.market, s.name)}><Activity className="h-4 w-4" /> Analyse</button>
              </li>))}
          </ul>))}
      </Card>

      {!symbol ? (
        <Card className="mt-6" title="Recent analyses">
          {recent.loading ? <Spinner /> : !recent.data?.length ? <EmptyState icon={Activity} title="No analyses yet" hint="Search for a company above and choose Analyse." /> : (
            <div className="flex flex-wrap gap-2">{recent.data.map((x) => (
              <button key={x.analysis_id} className="btn-ghost" onClick={() => analyse(x.symbol, x.market, "")}>{x.symbol} · {x.verdict}</button>))}</div>)}
        </Card>
      ) : report.loading || prefs.loading ? (
        <Card className="mt-6"><Spinner label={`Retrieving price history for ${symbol} and calculating indicators…`} /></Card>
      ) : report.error ? <div className="mt-6"><ErrorMessage message={report.error} onRetry={report.run} /></div> : r && (
        <div className="mt-6 space-y-6">
          <div className="flex flex-wrap items-end justify-between gap-3">
            <div><h2 className="text-xl font-bold">{name || r.symbol}</h2><p className="text-sm text-slate-500">{r.symbol} · {r.market} · {r.history_days} trading days of history</p></div>
            <div className="flex items-center gap-2"><span className="text-sm text-slate-500">Chart period</span>
              <Select className="w-40" value={effective} onChange={setPeriod} options={PERIODS} /></div>
          </div>
          {r.warnings.map((w) => <ErrorMessage key={w} message={w} />)}
          <VerdictCard report={r} />
          <StatCards report={r} />
          <Card>
            <Tabs value={tab} onChange={setTab} tabs={[{ value: "summary", label: "Summary" }, { value: "charts", label: "Charts" },
              { value: "conditions", label: "Technical conditions" }, { value: "ai", label: "AI models" }, { value: "data", label: "Data source & quality" }]} />
            <div className="pt-5">
              {tab === "summary" && <Explanations items={r.explanations} />}
              {tab === "charts" && <TechCharts series={r.series} />}
              {tab === "conditions" && <ConditionsTable conditions={r.conditions} />}
              {tab === "ai" && <MLPanel symbol={r.symbol} market={r.market} />}
              {tab === "data" && <DataQuality result={r} />}
            </div>
          </Card>
        </div>)}
    </>
  );
}
