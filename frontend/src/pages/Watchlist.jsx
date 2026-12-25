import { Eye, Star, Trash2 } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { Card, EmptyState, ErrorMessage, PageHeader, Spinner } from "../components/ui.jsx";
import useAsync from "../hooks/useAsync.js";
import { errorMessage } from "../services/api.js";
import { watchlistService } from "../services/endpoints.js";
import { fmtNumber } from "../utils/format.js";

export default function Watchlist() {
  const { data, loading, error, run } = useAsync(watchlistService.list, []);
  const [err, setErr] = useState(null);

  const remove = async (s) => {
    if (!window.confirm(`Remove ${s.symbol} from your watchlist?`)) return;
    try { await watchlistService.remove(s.stock_id); await run(); } catch (e) { setErr(errorMessage(e)); }
  };

  return (
    <>
      <PageHeader title="My Watchlist" subtitle="Stocks you saved. Only you can see this list."
        actions={<Link className="btn-primary" to="/search">Add stocks</Link>} />
      <div className="mb-3 space-y-2"><ErrorMessage message={error || err} /></div>
      <Card>
        {loading ? <Spinner /> : !data?.length ? (
          <EmptyState icon={Star} title="Your watchlist is empty" hint="Search for a company and choose Save." action={<Link className="btn-primary" to="/search">Search stocks</Link>} />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full">
              <thead><tr className="border-b border-slate-200 dark:border-slate-800">
                <th className="th">Company</th><th className="th">Ticker</th><th className="th">Market</th>
                <th className="th text-right">Latest available price</th><th className="th text-right">Actions</th></tr></thead>
              <tbody>
                {data.map((s) => (
                  <tr key={s.stock_id} className="border-b border-slate-100 dark:border-slate-800/60">
                    <td className="td font-medium">{s.name || "—"}</td><td className="td">{s.symbol}</td><td className="td">{s.market}</td>
                    <td className="td text-right tabular-nums">
                      {s.latest_price ? <>{fmtNumber(s.latest_price.close)} <span className="text-xs text-slate-500">({s.latest_price.date})</span></> : <span className="text-slate-500">Not retrieved</span>}</td>
                    <td className="td"><div className="flex justify-end gap-2">
                      <Link className="btn-ghost !py-1" to={`/stocks/${s.symbol}?market=${s.market}&name=${encodeURIComponent(s.name || "")}`}><Eye className="h-4 w-4" /> View details</Link>
                      <button className="btn-danger !py-1" onClick={() => remove(s)}><Trash2 className="h-4 w-4" /> Remove</button></div></td>
                  </tr>))}
              </tbody>
            </table>
          </div>)}
      </Card>
    </>
  );
}
