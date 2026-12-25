import { FileText, History } from "lucide-react";
import { Link } from "react-router-dom";
import { Card, EmptyState, ErrorMessage, PageHeader, Spinner, StatusBadge } from "../components/ui.jsx";
import useAsync from "../hooks/useAsync.js";
import { researchService } from "../services/endpoints.js";
import { periodLabel } from "../utils/constants.js";
import { fmtDateTime } from "../utils/format.js";

export default function ResearchHistory() {
  const { data, loading, error, run } = useAsync(researchService.history, []);
  return (
    <>
      <PageHeader title="Research History" subtitle="Your previous research requests. “Completed” means market data was collected and validated; AI analysis is a later module." />
      <ErrorMessage message={error} onRetry={run} />
      <Card className="mt-3">
        {loading ? <Spinner /> : !data?.length ? (
          <EmptyState icon={History} title="No research requests yet" action={<Link className="btn-primary" to="/search">Find a stock</Link>} />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full">
              <thead><tr className="border-b border-slate-200 dark:border-slate-800">
                {["Stock", "Ticker", "Market", "Period", "Requested", "Status", "Report"].map((h) => <th key={h} className="th">{h}</th>)}</tr></thead>
              <tbody>
                {data.map((r) => (
                  <tr key={r.task_id} className="border-b border-slate-100 dark:border-slate-800/60">
                    <td className="td font-medium">{r.name || "—"}</td><td className="td">{r.symbol}</td><td className="td">{r.market}</td>
                    <td className="td">{periodLabel(r.period)}</td><td className="td">{fmtDateTime(r.created_at)}</td>
                    <td className="td"><StatusBadge status={r.status} />{r.error && <p className="mt-1 max-w-xs text-xs text-red-600">{r.error}</p>}</td>
                    <td className="td">{r.status === "completed" && r.has_report
                      ? <Link className="btn-ghost !py-1" to={`/research/${r.task_id}/report`}><FileText className="h-4 w-4" /> Open report</Link>
                      : <span className="text-xs text-slate-400">No report</span>}</td>
                  </tr>))}
              </tbody>
            </table>
          </div>)}
      </Card>
    </>
  );
}
