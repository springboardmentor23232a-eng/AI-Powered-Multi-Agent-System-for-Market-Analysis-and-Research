import { ArrowLeft, Download, FileText, RefreshCw } from "lucide-react";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import ReportDocument from "../components/reports/ReportDocument.jsx";
import { Card, EmptyState, ErrorMessage, PageHeader, Spinner } from "../components/ui.jsx";
import useAsync from "../hooks/useAsync.js";
import { errorMessage } from "../services/api.js";
import { downloadError, reportService } from "../services/reportService.js";
import { fmtDateTime } from "../utils/format.js";

function ReportList() {
  const list = useAsync(reportService.list, []);
  return (
    <>
      <PageHeader title="Research Reports"
        subtitle="Reports are generated automatically when a Multi-Agent Research task finishes. Each one combines the Fundamental, Technical, News and Risk results, labels every statement as factual, calculated or rule-based, and cites its sources. Download as PDF or Markdown." />
      <Card>
        {list.loading ? <Spinner /> : list.error ? <ErrorMessage message={list.error} onRetry={list.run} /> : !list.data?.length ? (
          <EmptyState icon={FileText} title="No reports yet" hint="Run a task on the Multi-Agent Research page. Its report appears here." action={<Link className="btn-primary" to="/multi-agent">Multi-Agent Research</Link>} />) : (
          <div className="overflow-x-auto"><table className="w-full text-left"><thead><tr><th className="th">Company</th><th className="th">Analyses available</th><th className="th">Generated</th><th className="th" /></tr></thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">{list.data.map((x) => (
              <tr key={x.task_id}><td className="td"><p className="font-medium">{x.company_name || x.ticker}</p><p className="text-xs text-slate-500">{x.ticker} · {x.market}</p></td>
                <td className="td">{x.completeness_pct != null ? `${x.completeness_pct}%` : "—"}</td><td className="td text-slate-500">{fmtDateTime(x.generated_at)}</td>
                <td className="td text-right"><Link className="btn-ghost !py-1" to={`/reports/${x.task_id}`}>Open</Link></td></tr>))}</tbody></table></div>)}
      </Card>
    </>
  );
}

function ReportPage({ taskId }) {
  const rep = useAsync(() => reportService.get(taskId), [taskId]);
  const [busy, setBusy] = useState(null);
  const [err, setErr] = useState(null);
  const dl = async (fmt) => {
    setBusy(fmt); setErr(null);
    try { await reportService.download(taskId, fmt); } catch (e) { setErr(await downloadError(e)); } finally { setBusy(null); }
  };
  const regen = async () => {
    setBusy("regen"); setErr(null);
    try { await reportService.generate(taskId); rep.run(); } catch (e) { setErr(errorMessage(e)); } finally { setBusy(null); }
  };
  return (
    <>
      <Link to="/reports" className="mb-3 inline-flex items-center gap-1 text-sm text-slate-500"><ArrowLeft className="h-4 w-4" /> All reports</Link>
      <PageHeader title="Research report" subtitle="Built from the stored results of one Multi-Agent Research task. Nothing is added to or estimated for an analysis that was unavailable."
        actions={rep.data && (
          <div className="flex flex-wrap gap-2">
            <button className="btn-primary" disabled={!!busy} onClick={() => dl("pdf")}><Download className="h-4 w-4" /> {busy === "pdf" ? "Preparing…" : "PDF"}</button>
            <button className="btn-ghost" disabled={!!busy} onClick={() => dl("md")}><Download className="h-4 w-4" /> {busy === "md" ? "Preparing…" : "Markdown"}</button>
            <button className="btn-ghost" disabled={!!busy} onClick={regen} title="Rebuild from the task's stored results"><RefreshCw className="h-4 w-4" /> {busy === "regen" ? "Rebuilding…" : "Rebuild"}</button>
          </div>)} />
      <div className="mb-4"><ErrorMessage message={err} /></div>
      {rep.loading ? <Spinner label="Loading report…" /> : rep.error ? (
        <><ErrorMessage message={rep.error} /><p className="mt-3 text-sm text-slate-500">Open the task on <Link className="text-brand-500 hover:underline" to={`/multi-agent?task=${taskId}`}>Multi-Agent Research</Link> to see why, or generate the report from there.</p></>
      ) : <ReportDocument r={rep.data} />}
    </>
  );
}

export default function Reports() {
  const { taskId } = useParams();
  return taskId ? <ReportPage taskId={taskId} /> : <ReportList />;
}
