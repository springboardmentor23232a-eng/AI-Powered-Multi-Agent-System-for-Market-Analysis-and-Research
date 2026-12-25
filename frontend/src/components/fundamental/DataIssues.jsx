import { AlertOctagon, AlertTriangle, CheckCircle2, Info } from "lucide-react";
import { Card } from "../ui.jsx";

const LABELS = { income_annual: "Annual income statement", balance_annual: "Annual balance sheet", cashflow_annual: "Annual cash flow",
  income_quarterly: "Quarterly income statement", balance_quarterly: "Quarterly balance sheet", cashflow_quarterly: "Quarterly cash flow" };
const STYLE = {
  error: { icon: AlertOctagon, cls: "text-red-600", label: "Inconsistent" },
  warning: { icon: AlertTriangle, cls: "text-amber-600", label: "Warning" },
  info: { icon: Info, cls: "text-blue-600", label: "Note" },
};

export default function DataIssues({ report }) {
  const order = { error: 0, warning: 1, info: 2 };
  const issues = [...report.issues].sort((a, b) => order[a.severity] - order[b.severity]);
  return (
    <Card title="Data quality: missing, incomplete or inconsistent information">
      <div className="mb-4 flex flex-wrap gap-2">
        {Object.entries(report.availability).map(([k, ok]) => (
          <span key={k} className={`rounded-full px-3 py-1 text-xs font-medium ${ok ? "bg-teal-100 text-teal-700 dark:bg-teal-500/15 dark:text-teal-300" : "bg-slate-100 text-slate-500 line-through dark:bg-slate-800"}`}>{LABELS[k]}</span>))}
      </div>
      {!issues.length ? (
        <p className="flex items-center gap-2 text-sm text-teal-700 dark:text-teal-300"><CheckCircle2 className="h-4 w-4" /> No missing or inconsistent information was detected in the retrieved data.</p>
      ) : (
        <ul className="space-y-2">
          {issues.map((i, n) => { const S = STYLE[i.severity]; return (
            <li key={n} className="flex gap-2 text-sm"><S.icon className={`mt-0.5 h-4 w-4 shrink-0 ${S.cls}`} />
              <span><span className={`font-medium ${S.cls}`}>{S.label} · {i.area}: </span>{i.message}</span></li>); })}
        </ul>)}
    </Card>
  );
}
