import { AlertTriangle, CircleSlash, Info } from "lucide-react";
import { Card } from "../ui.jsx";
import { fmtDateTime } from "../../utils/format.js";
import { ANALYSIS_LABEL, KIND } from "../../utils/report.js";

export const Tag = ({ kind }) => {
  const k = KIND[kind] || KIND.mixed;
  return <span title={k.title} className={`ml-1.5 inline-block whitespace-nowrap rounded px-1.5 py-0.5 align-middle text-[10px] font-medium ${k.cls}`}>{k.label}</span>;
};
const Cites = ({ refs }) => (refs?.length ? <span className="ml-1 text-xs">{refs.map((n) => <a key={n} href={`#src-${n}`} className="text-brand-500 hover:underline">[{n}]</a>)}</span> : null);

function Block({ b }) {
  if (b.type === "facts") {
    return (
      <div className="overflow-x-auto"><table className="w-full text-left"><tbody className="divide-y divide-slate-100 dark:divide-slate-800">
        {b.rows.map((r, i) => (
          <tr key={i}><td className="td w-2/5 font-medium">{r.label}</td><td className="td">{String(r.value ?? "unavailable")}<Cites refs={r.refs} /></td><td className="td w-28"><Tag kind={r.kind} /></td></tr>))}
      </tbody></table></div>);
  }
  if (b.type === "text") return <p className="text-sm leading-relaxed">{b.text}<Tag kind={b.kind} /><Cites refs={b.refs} /></p>;
  if (b.type === "bullets") return <ul className="list-disc space-y-1.5 pl-5 text-sm leading-relaxed">{b.items.map((i, k) => <li key={k}>{i.text}<Tag kind={i.kind} /><Cites refs={i.refs} /></li>)}</ul>;
  if (b.type === "table") {
    const typed = b.headers[b.headers.length - 1] === "Type";
    return (
      <div className="overflow-x-auto"><table className="w-full text-left"><thead><tr>{b.headers.map((h) => <th key={h} className="th">{h}</th>)}</tr></thead>
        <tbody className="divide-y divide-slate-100 dark:divide-slate-800">{b.rows.map((row, i) => (
          <tr key={i}>{row.map((c, j) => <td key={j} className="td">{typed && j === row.length - 1 ? <Tag kind={String(c).toLowerCase() === "factual" ? "fact" : String(c).toLowerCase() === "calculated" ? "calc" : "rule"} /> : String(c ?? "")}</td>)}</tr>))}</tbody></table>
        {!typed && <p className="mt-1 text-xs text-slate-500">Table type: <Tag kind={b.kind} /><Cites refs={b.refs} /></p>}</div>);
  }
  return null;
}

/** Renders the structured report from Module 8. Every statement shows whether it is factual, calculated or rule-based. */
export default function ReportDocument({ r }) {
  const miss = r.completeness.missing;
  return (
    <div className="space-y-6">
      <Card>
        <h2 className="text-xl font-bold">{r.title}</h2>
        <p className="mt-1 text-xs text-slate-500">Generated {fmtDateTime(r.generated_at)} · {r.market} · price window {r.period} · news window {r.news_days} days</p>
        <p className="mt-1 text-xs text-slate-500">{r.generator}</p>
        {r.ai && <p className={`mt-1 text-xs ${r.ai.used ? "text-violet-700 dark:text-violet-300" : "text-slate-500"}`}>{r.ai.used
          ? `AI wording: ${r.ai.model}${r.ai.usage ? ` · ${r.ai.usage.prompt_tokens + r.ai.usage.output_tokens} tokens · about $${r.ai.usage.cost_usd.toFixed(4)}` : ""}${r.ai.sentences_dropped ? ` · ${r.ai.sentences_dropped} sentence(s) failed the checks and were dropped` : ""}`
          : r.ai.reason}</p>}
        <p className="mt-3 flex items-start gap-2 text-xs text-slate-600 dark:text-slate-300"><Info className="mt-0.5 h-3.5 w-3.5 shrink-0" /> {r.disclaimer}</p>
        <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-500"><span className="font-medium">How to read the labels:</span>
          {r.legend.map((l) => <span key={l.kind}><Tag kind={l.kind} /> {l.label}</span>)}</div>
        <p className={`mt-3 flex items-center gap-2 text-sm ${miss.length ? "text-amber-700 dark:text-amber-300" : "text-teal-700 dark:text-teal-300"}`}>
          {miss.length ? <AlertTriangle className="h-4 w-4" /> : null}
          {r.completeness.pct}% of the four analyses were available{miss.length ? ` (unavailable: ${miss.map((m) => ANALYSIS_LABEL[m]).join(", ")})` : ""}.</p>
      </Card>

      <Card title="Executive summary"><ul className="list-disc space-y-2 pl-5 text-sm leading-relaxed">
        {r.executive_summary.map((s, i) => <li key={i}>{s.text}<Tag kind={s.kind} /><Cites refs={s.refs} /></li>)}</ul></Card>

      {r.sections.map((s) => (
        <Card key={s.id} title={<span className="flex items-center gap-2">{s.title}{!s.available && <span className="flex items-center gap-1 rounded bg-red-100 px-1.5 py-0.5 text-[10px] font-medium text-red-700 dark:bg-red-500/15 dark:text-red-300"><CircleSlash className="h-3 w-3" /> Unavailable</span>}</span>}>
          <div className="space-y-4">{s.blocks.map((b, i) => <Block key={i} b={b} />)}</div>
        </Card>))}

      <Card title="Limitations and uncertainty"><ul className="list-disc space-y-1.5 pl-5 text-sm">{r.limitations.map((l, i) => <li key={i}>{l}</li>)}</ul></Card>

      <Card title={`Sources (${r.sources.length})`}>
        {!r.sources.length ? <p className="text-sm text-slate-500">No source documents were saved for this report.</p> : (
          <ol className="space-y-2 text-sm">{r.sources.map((s) => (
            <li key={s.n} id={`src-${s.n}`} className="scroll-mt-20"><span className="mr-1.5 font-medium">[{s.n}]</span>
              {s.url ? <a className="text-brand-500 hover:underline" href={s.url} target="_blank" rel="noreferrer">{s.title}</a> : s.title}
              <span className="ml-2 text-xs text-slate-500">{s.type.replace("_", " ")}{s.published_at ? ` · published ${fmtDateTime(s.published_at)}` : ""}{s.retrieved_at ? ` · retrieved ${fmtDateTime(s.retrieved_at)}` : ""}{s.content_hash ? ` · hash ${s.content_hash.slice(0, 12)}` : ""}</span></li>))}</ol>)}
      </Card>
    </div>
  );
}
