import { ShieldAlert } from "lucide-react";
import { Link, useSearchParams } from "react-router-dom";
import RiskReport from "../components/risk/RiskReport.jsx";
import StockPicker from "../components/StockPicker.jsx";
import { Card, ErrorMessage, PageHeader, Spinner } from "../components/ui.jsx";
import useAsync from "../hooks/useAsync.js";
import { riskService } from "../services/riskService.js";
import { fmtDateTime } from "../utils/format.js";

export default function RiskAnalysis() {
  const [params, setParams] = useSearchParams();
  const symbol = params.get("symbol");
  const market = params.get("market") || "NSE";
  const name = params.get("name") || "";
  const report = useAsync(() => (!symbol ? Promise.resolve(null) : riskService.report(symbol, market)), [symbol, market]);
  const r = report.data;
  const q = `symbol=${encodeURIComponent(symbol || "")}&market=${market}&name=${encodeURIComponent(name)}`;

  return (
    <>
      <PageHeader title="Risk Analysis"
        subtitle="Measures volatility and maximum drawdown from the stock's price history, then checks the Fundamental, Technical and News findings you already produced for conflicts, gaps and reliability. It rates risk and reliability; it does not predict prices." />
      <Card title="Analyse the risk of a stock">
        <StockPicker actionLabel="Analyse risk" icon={ShieldAlert} onPick={(s, m, n) => { setParams({ symbol: s, market: m || "NSE", name: n || "" }); window.scrollTo({ top: 0 }); }}
          note="Uses your latest stored Fundamental, Technical and News results for the stock. Any you have not run are shown as 'not run yet', never filled in. The Multi-Agent Research page runs all of them for you." />
      </Card>
      {symbol && (report.loading ? <Card className="mt-6"><Spinner label={`Measuring price risk for ${symbol}…`} /></Card>
        : report.error ? <div className="mt-6"><ErrorMessage message={report.error} onRetry={report.run} /></div>
        : r && (
          <div className="mt-6 space-y-6">
            <div className="flex flex-wrap items-end justify-between gap-3">
              <div><h2 className="text-xl font-bold">{r.company || name || r.symbol}</h2><p className="text-sm text-slate-500">{r.symbol} · {r.market} · as of {fmtDateTime(r.as_of)}</p></div>
              <div className="flex flex-wrap gap-2 text-sm">
                <Link className="btn-ghost" to={`/fundamental?${q}`}>Run Fundamental</Link>
                <Link className="btn-ghost" to={`/technical?${q}`}>Run Technical</Link>
                <Link className="btn-ghost" to={`/news?${q}`}>Run News</Link>
              </div>
            </div>
            <RiskReport r={r} />
          </div>))}
    </>
  );
}
