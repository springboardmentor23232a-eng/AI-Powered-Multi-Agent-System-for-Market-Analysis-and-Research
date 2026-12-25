import { ArrowLeft } from "lucide-react";
import { Link, useParams } from "react-router-dom";
import { Card, ErrorMessage, PageHeader, Spinner } from "../components/ui.jsx";
import useAsync from "../hooks/useAsync.js";
import { researchService } from "../services/endpoints.js";
import { fmtDateTime } from "../utils/format.js";

export default function ReportView() {
  const { taskId } = useParams();
  const { data, loading, error } = useAsync(() => researchService.report(taskId), [taskId]);
  return (
    <>
      <Link to="/history" className="mb-3 inline-flex items-center gap-1 text-sm text-slate-500"><ArrowLeft className="h-4 w-4" /> Back to history</Link>
      <PageHeader title={`Research report #${taskId}`} subtitle={data && `Created ${fmtDateTime(data.created_at)}`} />
      {loading ? <Spinner /> : error ? <ErrorMessage message={error} /> : (
        <Card>
          {data.summary && <p className="mb-4 font-medium">{data.summary}</p>}
          <div className="whitespace-pre-wrap text-sm leading-relaxed">{data.report}</div>
          {data.limitations && <p className="mt-4 border-t border-slate-200 pt-3 text-xs text-slate-500 dark:border-slate-800">Limitations: {data.limitations}</p>}
        </Card>)}
    </>
  );
}
