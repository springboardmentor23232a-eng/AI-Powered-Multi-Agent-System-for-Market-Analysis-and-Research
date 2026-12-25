import { Card, EmptyState, ErrorMessage, PageHeader, Spinner } from "../components/ui.jsx";
import { useAuth } from "../context/AuthContext.jsx";
import useAsync from "../hooks/useAsync.js";
import { marketService } from "../services/endpoints.js";
import { fmtDate, fmtDateTime } from "../utils/format.js";

export default function Profile() {
  const { user } = useAuth();
  const audit = useAsync(() => marketService.audit(30), []);
  const colour = { live: "text-teal-600", stored: "text-amber-600", error: "text-red-600" };
  return (
    <>
      <PageHeader title="User Profile" />
      <Card className="max-w-xl" title="Account">
        <dl className="grid gap-3 sm:grid-cols-2 text-sm">
          <div><dt className="text-xs uppercase text-slate-500">Name</dt><dd className="font-medium">{user.full_name}</dd></div>
          <div><dt className="text-xs uppercase text-slate-500">Email</dt><dd className="font-medium">{user.email}</dd></div>
          <div><dt className="text-xs uppercase text-slate-500">Member since</dt><dd className="font-medium">{fmtDate(user.created_at)}</dd></div>
        </dl>
      </Card>
      <Card className="mt-6" title="Market data audit log">
        {audit.loading ? <Spinner /> : audit.error ? <ErrorMessage message={audit.error} onRetry={audit.run} /> : (
          <>
            <p className="mb-3 text-sm text-slate-500">Rows stored in the database: {Object.entries(audit.data.stored_bars).map(([k, v]) => `${k}: ${v}`).join(" · ") || "none yet"}</p>
            {!audit.data.entries.length ? <EmptyState title="No data retrievals yet" /> : (
              <div className="overflow-x-auto"><table className="w-full">
                <thead><tr className="border-b border-slate-200 dark:border-slate-800">{["When", "Symbol", "Type", "Source", "Status", "Rows"].map((h) => <th key={h} className="th">{h}</th>)}</tr></thead>
                <tbody>{audit.data.entries.map((e) => (
                  <tr key={e.audit_id} className="border-b border-slate-100 dark:border-slate-800/60" title={e.error || e.warnings.join(" ")}>
                    <td className="td">{fmtDateTime(e.retrieved_at)}</td><td className="td">{e.symbol}</td><td className="td">{e.endpoint}</td>
                    <td className="td">{e.source}</td><td className={`td font-medium ${colour[e.status]}`}>{e.status}</td>
                    <td className="td">{e.rows_returned ?? "—"}</td></tr>))}</tbody></table></div>)}
          </>)}
      </Card>
    </>
  );
}
