import { fmtCompact, fmtNumber } from "../utils/format.js";

export default function ProfileCard({ data }) {
  const p = data.profile;
  const facts = [
    ["Sector", p.sector], ["Industry", p.industry], ["Country", p.country], ["Exchange", p.exchange],
    ["Currency", p.currency], ["Employees", p.fullTimeEmployees ? fmtNumber(p.fullTimeEmployees, 0) : null],
    ["Market cap", p.marketCap ? fmtCompact(p.marketCap) : null], ["Trailing P/E", p.trailingPE ? fmtNumber(p.trailingPE) : null],
    ["52-week high", p.fiftyTwoWeekHigh ? fmtNumber(p.fiftyTwoWeekHigh) : null], ["52-week low", p.fiftyTwoWeekLow ? fmtNumber(p.fiftyTwoWeekLow) : null],
  ].filter(([, v]) => v);
  return (
    <div className="space-y-4">
      <div>
        <h3 className="text-lg font-semibold">{p.longName || p.shortName}</h3>
        {p.website && <a href={p.website} target="_blank" rel="noreferrer" className="text-sm text-brand-500 hover:underline">{p.website}</a>}
      </div>
      <dl className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {facts.map(([k, v]) => <div key={k}><dt className="text-xs uppercase text-slate-500">{k}</dt><dd className="font-medium">{v}</dd></div>)}
      </dl>
      {p.longBusinessSummary && <p className="text-sm leading-relaxed text-slate-600 dark:text-slate-300">{p.longBusinessSummary}</p>}
      <p className="text-xs text-slate-500">Source: {data.source}</p>
    </div>
  );
}
