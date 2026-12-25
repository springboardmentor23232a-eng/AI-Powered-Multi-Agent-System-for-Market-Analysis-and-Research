import { AlertTriangle, Brain } from "lucide-react";
import { useEffect } from "react";
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Card, EmptyState, ErrorMessage, Spinner } from "../ui.jsx";
import useAsync from "../../hooks/useAsync.js";
import { technicalService } from "../../services/technicalService.js";
import { fmtNumber } from "../../utils/format.js";

const LEAN = { "leans up": "text-teal-600", "leans down": "text-red-600", "no clear lean": "text-slate-500" };

function Drivers({ model }) {
  const data = model.drivers.map((d) => ({ name: d.feature, value: d.weight }));
  return (
    <div>
      <p className="mb-1 text-xs font-medium text-slate-500">{model.driver_kind}</p>
      <div className="h-56"><ResponsiveContainer><BarChart data={data} layout="vertical" margin={{ left: 10, right: 10 }}>
        <CartesianGrid stroke="rgba(148,163,184,.25)" horizontal={false} /><XAxis type="number" tick={{ fontSize: 11 }} />
        <YAxis type="category" dataKey="name" width={150} tick={{ fontSize: 11 }} />
        <Tooltip formatter={(v) => fmtNumber(v, 3)} contentStyle={{ borderRadius: 8, fontSize: 12 }} />
        <Bar dataKey="value" isAnimationActive={false}>{data.map((d, i) => <Cell key={i} fill={d.value >= 0 ? "#14b8a6" : "#ef4444"} />)}</Bar>
      </BarChart></ResponsiveContainer></div>
    </div>
  );
}

export default function MLPanel({ symbol, market }) {
  const ml = useAsync(() => technicalService.ml(symbol, market), [symbol, market], { immediate: false });
  useEffect(() => { ml.run(); }, [symbol, market]); // eslint-disable-line
  const d = ml.data;
  return (
    <div className="space-y-4">
      <div className="flex gap-3 rounded-lg bg-brand-50 p-4 text-sm dark:bg-brand-500/10">
        <Brain className="mt-0.5 h-5 w-5 shrink-0 text-brand-500" />
        <p>Two machine-learning models, <b>Logistic Regression</b> and <b>Random Forest</b>, learn from this stock's own past indicators to estimate the
          probability that its close is <b>higher in 5 trading days</b>. Each model is tested the honest way: trained on the past and scored on later data it never saw,
          then compared with a no-skill baseline (always guessing the more common outcome). Most of the time, models like these show <b>no real edge</b>, and the page says so when that happens.</p>
      </div>
      {ml.loading ? <Spinner label="Training and testing the models on this stock's price history (takes a few seconds)…" /> :
        ml.error ? <ErrorMessage message={ml.error} onRetry={ml.run} /> : !d ? null :
        d.status !== "ok" ? <EmptyState icon={Brain} title="AI models are not available for this stock" hint={d.reason} /> : (<>
          <div className={`flex gap-2 rounded-lg p-3 text-sm ${d.any_edge ? "bg-teal-50 text-teal-800 dark:bg-teal-500/10 dark:text-teal-300" : "bg-amber-50 text-amber-800 dark:bg-amber-500/10 dark:text-amber-300"}`}>
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
            <p>{d.any_edge ? "At least one model beat the no-skill baseline in walk-forward testing on this stock's past data. That does not guarantee it will continue."
              : "Neither model beat the no-skill baseline in walk-forward testing. Treat the probabilities below as informational only."}</p>
          </div>
          <div className="grid gap-4 md:grid-cols-2">
            {d.models.map((m) => (
              <Card key={m.name} title={m.name}>
                <p className="text-xs uppercase text-slate-500">Estimated chance of a higher close in {d.horizon_days} trading days (as of {d.as_of})</p>
                <p className="mt-1 text-4xl font-bold tabular-nums">{fmtNumber(m.probability_up * 100, 0)}%</p>
                <p className={`text-sm font-medium ${LEAN[m.lean]}`}>{m.lean}</p>
                <p className="mt-3 text-xs text-slate-500">{m.verdict}</p>
              </Card>))}
          </div>
          <p className="text-sm font-medium">{d.agreement}</p>
          <Card title="How well did each model do on data it had not seen?">
            <div className="overflow-x-auto"><table className="w-full">
              <thead><tr className="border-b border-slate-200 dark:border-slate-800"><th className="th">Model</th><th className="th text-right">Test accuracy</th>
                <th className="th text-right">No-skill baseline</th><th className="th text-right">AUC</th><th className="th text-right">z-score</th><th className="th text-right">Test periods</th><th className="th">Edge?</th></tr></thead>
              <tbody>{d.models.map((m) => (
                <tr key={m.name} className="border-b border-slate-100 dark:border-slate-800/60"><td className="td font-medium">{m.name}</td>
                  <td className="td text-right tabular-nums">{fmtNumber(m.accuracy * 100, 1)}%</td><td className="td text-right tabular-nums">{fmtNumber(m.baseline_accuracy * 100, 1)}%</td>
                  <td className="td text-right tabular-nums">{m.auc == null ? "N/A" : fmtNumber(m.auc, 3)}</td><td className="td text-right tabular-nums">{fmtNumber(m.z_score, 1)}</td>
                  <td className="td text-right">{m.folds}</td>
                  <td className="td"><span className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${m.demonstrated_edge ? "bg-teal-100 text-teal-700" : "bg-slate-100 text-slate-500 dark:bg-slate-800"}`}>{m.demonstrated_edge ? "Demonstrated" : "None shown"}</span></td></tr>))}</tbody></table></div>
            <p className="mt-3 text-xs text-slate-500">Accuracy = share of correct up/down calls on later, unseen data across {d.models[0].folds} walk-forward test periods. AUC 0.5 = pure chance.
              An edge is only declared when the accuracy gain is statistically meaningful (z ≥ 2, AUC ≥ 0.55, and better than baseline in most test periods).
              Trained on {d.rows_used} days ({d.train_start} to {d.train_end}); {fmtNumber(d.share_of_up_periods * 100, 0)}% of 5-day periods ended higher.</p>
          </Card>
          <div className="grid gap-4 md:grid-cols-2">{d.models.map((m) => <Card key={m.name} title={`What drives ${m.name}`}><Drivers model={m} /></Card>)}</div>
          <p className="text-xs text-slate-500">Inputs: {d.features.join(", ")}. {d.disclaimer}</p>
        </>)}
    </div>
  );
}
