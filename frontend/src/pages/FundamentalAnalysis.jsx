import { Calculator, Search } from "lucide-react";
import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import DataIssues from "../components/fundamental/DataIssues.jsx";
import { Insights, OverviewCards, SourceStrip } from "../components/fundamental/Overview.jsx";
import PeerComparison from "../components/fundamental/PeerComparison.jsx";
import { HistoryTable, RatioList } from "../components/fundamental/RatioTables.jsx";
import TrendCharts from "../components/fundamental/TrendCharts.jsx";
import { Card, EmptyState, ErrorMessage, PageHeader, Select, Spinner, Tabs } from "../components/ui.jsx";
import useAsync from "../hooks/useAsync.js";
import { errorMessage } from "../services/api.js";
import { preferenceService, stockService } from "../services/endpoints.js";
import { fundamentalService } from "../services/fundamentalService.js";
import { MARKETS } from "../utils/constants.js";

export default function FundamentalAnalysis() {
  const [params, setParams] = useSearchParams();
  const symbol = params.get("symbol");
  const market = params.get("market") || "NSE";
  const name = params.get("name") || "";
  const src = params.get("src") === "kaggle" ? "kaggle" : "yahoo";
  const prefs = useAsync(preferenceService.get, []);
  const recent = useAsync(fundamentalService.recent, []);
  const [q, setQ] = useState("");
  const [mkt, setMkt] = useState("ALL");
  const [search, setSearch] = useState({ loading: false, error: null, results: null });
  const [searchIn, setSearchIn] = useState("yahoo");
  const [freq, setFreq] = useState("annual");
  const [tab, setTab] = useState("overview");

  useEffect(() => { if (prefs.data && mkt === "ALL") setMkt(prefs.data.preferred_market); }, [prefs.data]); // eslint-disable-line

  const report = useAsync(() => (!symbol ? Promise.resolve(null) : src === "kaggle" ? fundamentalService.kaggleReport(symbol) : fundamentalService.report(symbol, market)), [symbol, market, src]);
  useEffect(() => { if (report.data) recent.run(); }, [report.data]); // eslint-disable-line

  const doSearch = async (e) => {
    e.preventDefault();
    if (searchIn === "yahoo" && q.trim().length < 2) return setSearch({ loading: false, error: "Enter at least 2 characters.", results: null });
    setSearch({ loading: true, error: null, results: null });
    try {
      if (searchIn === "kaggle") {
        const res = await fundamentalService.kaggleCompanies(q.trim());
        const results = res.results.map((c) => ({ key: c.company, symbol: c.company, name: c.company, exchange: `${c.category || "Kaggle dataset"} · ${c.first_year}–${c.last_year} (${c.years} years)`, src: "kaggle" }));
        setSearch({ loading: false, error: res.loaded ? null : "The Kaggle dataset has not been loaded into the database yet. Run: python -m app.kaggle_fin_loader", results });
      } else {
        const res = await stockService.search(q.trim(), mkt === "ALL" ? undefined : mkt); // existing Module 1 search
        setSearch({ loading: false, error: null, results: res.results.map((x) => ({ ...x, key: x.symbol, src: "yahoo" })) });
      }
    } catch (er) { setSearch({ loading: false, error: errorMessage(er), results: null }); }
  };
  const analyse = (sym, m, n, source = "yahoo") => { setParams({ symbol: sym, market: m || "NSE", name: n || "", src: source }); setTab("overview"); window.scrollTo({ top: 0 }); };

  const r = report.data;
  const f = r?.market === "DATASET" ? "annual" : freq; // the Kaggle dataset has annual data only
  const periods = r ? r[f] : [];
  return (
    <>
      <PageHeader title="Fundamental Analysis" subtitle="Financial performance, ratios, debt and peers from Yahoo Finance statements. Calculations are rule-based; nothing is estimated." />
      <Card>
        <form className="flex flex-col gap-3 sm:flex-row" onSubmit={doSearch}>
          <input className="input flex-1" placeholder={searchIn === "kaggle" ? "Company name in the Kaggle dataset (leave empty to list)" : "Company name or ticker (e.g. Infosys, AAPL)"} value={q} onChange={(e) => setQ(e.target.value)} />
          <Select className="sm:w-44" value={searchIn} onChange={(v) => { setSearchIn(v); setSearch({ loading: false, error: null, results: null }); }} options={[{ value: "yahoo", label: "Yahoo Finance" }, { value: "kaggle", label: "Kaggle dataset" }]} />
          {searchIn === "yahoo" && <Select className="sm:w-40" value={mkt} onChange={setMkt} options={[{ value: "ALL", label: "All markets" }, ...MARKETS]} />}
          <button className="btn-primary"><Search className="h-4 w-4" /> Search</button>
        </form>
        {search.loading && <Spinner label="Searching…" />}
        <div className="mt-3"><ErrorMessage message={search.error} /></div>
        {search.results && (!search.results.length ? <p className="mt-3 text-sm text-slate-500">No companies found.</p> : (
          <ul className="mt-3 divide-y divide-slate-100 dark:divide-slate-800">
            {search.results.map((s) => (
              <li key={s.key} className="flex flex-wrap items-center justify-between gap-2 py-2.5">
                <div><p className="font-medium">{s.name || s.symbol}</p><p className="text-xs text-slate-500">{s.symbol} · {s.exchange}</p></div>
                <button className="btn-primary" onClick={() => analyse(s.symbol, s.market, s.name, s.src)}><Calculator className="h-4 w-4" /> Analyse</button>
              </li>))}
          </ul>))}
      </Card>

      {!symbol ? (
        <Card className="mt-6" title="Recent analyses">
          {recent.loading ? <Spinner /> : !recent.data?.length ? (
            <EmptyState icon={Calculator} title="No analyses yet" hint="Search for a company above and choose Analyse." />
          ) : (
            <div className="flex flex-wrap gap-2">{recent.data.map((x) => (
              <button key={x.snapshot_id} className="btn-ghost" onClick={() => analyse(x.symbol, x.market, x.name, x.market === "DATASET" ? "kaggle" : "yahoo")}>{x.symbol}{x.name ? ` · ${x.name}` : ""}</button>))}</div>)}
        </Card>
      ) : report.loading ? (
        <Card className="mt-6"><Spinner label={`Retrieving financial statements for ${symbol} and running the analysis…`} /></Card>
      ) : report.error ? (
        <div className="mt-6"><ErrorMessage message={report.error} onRetry={report.run} /></div>
      ) : r && (
        <div className="mt-6 space-y-6">
          <div className="flex flex-wrap items-end justify-between gap-3">
            <div><h2 className="text-xl font-bold">{r.name || name || r.symbol}</h2><p className="text-sm text-slate-500">{r.symbol} · {r.market === "DATASET" ? "Kaggle dataset" : r.market}</p></div>
            <div className="flex items-center gap-2"><span className="text-sm text-slate-500">Periods</span>
              <Select className="w-36" value={f} onChange={setFreq} options={[{ value: "annual", label: "Annual" }, { value: "quarterly", label: "Quarterly" }]} /></div>
          </div>
          <SourceStrip report={r} />
          <OverviewCards report={r} />
          <Card>
            <Tabs value={tab} onChange={setTab} tabs={[
              { value: "overview", label: "Summary" }, { value: "charts", label: "Charts" }, { value: "ratios", label: "Ratios" },
              { value: "history", label: "Historical comparison" }, ...(r.market === "DATASET" ? [] : [{ value: "peers", label: "Peers" }]), { value: "quality", label: `Data quality (${r.issues.length})` }]} />
            <div className="pt-5">
              {tab === "overview" && <Insights items={r.insights} disclaimer={r.disclaimer} />}
              {tab === "charts" && <TrendCharts periods={periods} freq={f} />}
              {tab === "ratios" && <div className="grid gap-4 lg:grid-cols-2"><RatioList title="Valuation and returns" items={r.valuation} /><RatioList title="Profitability, debt and liquidity (latest year)" items={r.key_ratios} /></div>}
              {tab === "history" && <HistoryTable periods={periods} freq={f} />}
              {tab === "peers" && <PeerComparison symbol={r.symbol} market={r.market} />}
              {tab === "quality" && <DataIssues report={r} />}
            </div>
          </Card>
        </div>)}
    </>
  );
}
