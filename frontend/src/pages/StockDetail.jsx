import { ArrowLeft, FilePlus2, Star } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import DataQuality from "../components/DataQuality.jsx";
import FinancialsTable from "../components/FinancialsTable.jsx";
import OhlcvTable from "../components/OhlcvTable.jsx";
import PriceChart from "../components/PriceChart.jsx";
import ProfileCard from "../components/ProfileCard.jsx";
import { Card, EmptyState, ErrorMessage, PageHeader, Select, Spinner, Tabs } from "../components/ui.jsx";
import useAsync from "../hooks/useAsync.js";
import { errorMessage } from "../services/api.js";
import { preferenceService, researchService, stockService, watchlistService } from "../services/endpoints.js";
import { PERIODS } from "../utils/constants.js";
import { fmtNumber } from "../utils/format.js";

export default function StockDetail() {
  const { symbol } = useParams();
  const [sp] = useSearchParams();
  const market = sp.get("market") || "NSE";
  const name = sp.get("name") || "";
  const navigate = useNavigate();
  const prefs = useAsync(preferenceService.get, []);
  const [period, setPeriod] = useState(null);
  const [tab, setTab] = useState("prices");
  const [msg, setMsg] = useState(null);
  const effective = period || prefs.data?.analysis_period || "1y";

  const hist = useAsync(() => (prefs.loading ? Promise.resolve(null) : stockService.history(symbol, market, effective)), [symbol, market, effective, prefs.loading]);
  // Profile / financials load lazily when their tab is first opened.
  const profile = useAsync(() => stockService.profile(symbol), [symbol], { immediate: false });
  const fin = useAsync(() => stockService.financials(symbol), [symbol], { immediate: false });
  const [opened, setOpened] = useState({});
  const changeTab = (t) => {
    setTab(t);
    if (!opened[t]) { setOpened({ ...opened, [t]: true }); if (t === "profile") profile.run(); if (t === "financials") fin.run(); }
  };

  const save = async () => {
    try { await watchlistService.add({ symbol, market, name }); setMsg({ ok: "Saved to your watchlist." }); }
    catch (e) { setMsg({ err: errorMessage(e) }); }
  };
  const research = async () => {
    try { await researchService.create({ symbol, market, period: effective, name }); navigate("/history"); }
    catch (e) { setMsg({ err: errorMessage(e) }); }
  };

  const rows = hist.data?.data;
  const last = rows?.[rows.length - 1];
  const first = rows?.[0];
  const change = last && first ? ((last.close - first.close) / first.close) * 100 : null;

  return (
    <>
      <Link to="/search" className="mb-3 inline-flex items-center gap-1 text-sm text-slate-500 hover:text-slate-800 dark:hover:text-white"><ArrowLeft className="h-4 w-4" /> Back to search</Link>
      <PageHeader title={name || symbol} subtitle={`${symbol} · ${market}`}
        actions={<div className="flex flex-wrap gap-2">
          <Select className="w-40" value={effective} onChange={setPeriod} options={PERIODS} />
          <button className="btn-ghost" onClick={save}><Star className="h-4 w-4" /> Save to watchlist</button>
          <button className="btn-primary" onClick={research}><FilePlus2 className="h-4 w-4" /> Request research</button>
        </div>} />
      <div className="mb-4 space-y-2">
        {msg?.ok && <p className="rounded-lg bg-teal-50 p-3 text-sm text-teal-700 dark:bg-teal-500/10 dark:text-teal-300">{msg.ok}</p>}
        <ErrorMessage message={msg?.err} />
      </div>

      <Card>
        <Tabs value={tab} onChange={changeTab} tabs={[
          { value: "prices", label: "Historical prices" }, { value: "profile", label: "Company profile" },
          { value: "financials", label: "Financial statements" }, { value: "quality", label: "Data source & quality" }]} />
        <div className="pt-5">
          {tab === "prices" && (hist.loading ? <Spinner label="Fetching prices from Yahoo Finance…" /> :
            hist.error ? <ErrorMessage message={hist.error} onRetry={hist.run} /> :
            rows ? (
              <div className="space-y-6">
                <div className="flex flex-wrap gap-6 text-sm">
                  <div><p className="text-xs uppercase text-slate-500">Last close ({last.date})</p><p className="text-2xl font-bold">{fmtNumber(last.close)}</p></div>
                  <div><p className="text-xs uppercase text-slate-500">Change over period</p>
                    <p className={`text-2xl font-bold ${change >= 0 ? "text-teal-600" : "text-red-600"}`}>{change >= 0 ? "+" : ""}{change.toFixed(2)}%</p></div>
                </div>
                {hist.data.validation.warnings.length > 0 && <ErrorMessage message={hist.data.validation.warnings.join(" ")} />}
                <PriceChart data={rows} />
                <OhlcvTable rows={rows} />
              </div>) : null)}
          {tab === "profile" && (profile.loading ? <Spinner /> : profile.error ? <ErrorMessage message={profile.error} onRetry={profile.run} /> :
            profile.data ? <ProfileCard data={profile.data} /> : <EmptyState title="No profile loaded" />)}
          {tab === "financials" && (fin.loading ? <Spinner /> : fin.error ? <ErrorMessage message={fin.error} onRetry={fin.run} /> :
            fin.data ? <FinancialsTable data={fin.data} /> : <EmptyState title="No financials loaded" />)}
          {tab === "quality" && (hist.data ? <DataQuality result={hist.data} /> : hist.loading ? <Spinner /> : <ErrorMessage message={hist.error} />)}
        </div>
      </Card>
    </>
  );
}
