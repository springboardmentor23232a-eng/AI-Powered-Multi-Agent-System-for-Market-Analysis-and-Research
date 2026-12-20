import { useEffect, useState } from "react";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import api, { errorMessage } from "../api";

const number = new Intl.NumberFormat(undefined, { maximumFractionDigits: 2 });
const percent = (value) => value == null ? "Unavailable" : `${number.format(value)}%`;

function RiskChart({ title, data, field, color }) {
  if (!data.some((row) => row[field] != null)) return null;
  return (
    <section className="min-w-0 rounded-lg border p-4">
      <h5 className="mb-3 font-semibold">{title}</h5>
      <ResponsiveContainer width="100%" height={225}>
        <LineChart data={data}>
          <CartesianGrid strokeDasharray="3 3" />
          <XAxis dataKey="date" tickFormatter={(date) => date.slice(0, 7)} minTickGap={24} />
          <YAxis tickFormatter={(value) => `${value}%`} width={48} />
          <Tooltip formatter={(value) => [percent(value), title]} />
          <Line type="linear" dataKey={field} stroke={color} strokeWidth={2} dot={false} />
        </LineChart>
      </ResponsiveContainer>
    </section>
  );
}

export default function RiskAnalysis({ ticker }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    api.get(`/stocks/${encodeURIComponent(ticker)}/risk-analysis`, { signal: controller.signal, timeout: 45000 })
      .then(({ data: result }) => { if (!controller.signal.aborted) setData(result); })
      .catch((err) => { if (!controller.signal.aborted) setError(errorMessage(err)); });
    return () => controller.abort();
  }, [ticker, attempt]);

  if (error) return (
    <div className="mt-5 text-sm">
      <p role="alert" className="text-red-700">{error}</p>
      <button className="mt-2 rounded-lg border px-3 py-1" onClick={() => { setError(""); setAttempt(attempt + 1); }}>Retry</button>
    </div>
  );
  if (!data) return <p role="status" className="mt-5 text-sm text-gray-500">Loading risk analysis…</p>;

  const { market_risk: market, financial_risk: financial, reliability, evidence } = data;
  return (
    <div className="mt-5 space-y-5 text-sm text-gray-900">
      <section className="space-y-2">
        <h4 className="font-semibold">Historical market risk</h4>
        {market ? (
          <>
            <p className="text-gray-600">{market.sessions} completed trading sessions through {market.as_of}. Calculated from adjusted closing prices.</p>
            <div className="grid gap-3 sm:grid-cols-2">
              <div className="rounded-lg border p-4">
                <p>Annualized historical volatility</p>
                <p className="text-xl font-semibold">{percent(market.annualized_volatility_pct)}</p>
              </div>
              <div className="rounded-lg border p-4">
                <p>Maximum drawdown</p>
                <p className="text-xl font-semibold">{percent(market.max_drawdown_pct)}</p>
                {market.peak_date && <p className="text-gray-600">Peak {market.peak_date} · Trough {market.trough_date}</p>}
              </div>
              <RiskChart data={market.series} title="21-session annualized volatility" field="volatility_pct" color="#2563eb" />
              <RiskChart data={market.series} title="Drawdown from prior peak" field="drawdown_pct" color="#be123c" />
            </div>
          </>
        ) : <p className="text-gray-500">Adjusted price history is unavailable.</p>}
      </section>
      <section className="space-y-2">
        <h4 className="font-semibold">Alternative scenarios over 21 trading sessions</h4>
        {market?.scenarios?.length ? (
          <>
            <p className="text-gray-600">Based on {market.scenario_sample_count} overlapping historical 21-session returns. These scenarios show what a holding worth 100 today would be worth after each illustrated move.</p>
            <div className="grid gap-2 sm:grid-cols-3">
              {market.scenarios.map((scenario) => (
                <div className="rounded-lg border p-3" key={scenario.name}>
                  <p className="font-semibold">{scenario.name} · {percent(scenario.change_pct)}</p>
                  <p>Value of 100 becomes {number.format(100 + scenario.change_pct)}</p>
                  <p className="text-gray-600">Historical percentile {scenario.percentile}</p>
                </div>
              ))}
            </div>
          </>
        ) : <p className="text-gray-600">Scenario estimates require at least 30 historical 21-session returns.</p>}
      </section>
      <section className="space-y-2">
        <h4 className="font-semibold">Financial risks</h4>
        {financial.period ? (
          <>
            <p className="text-gray-600">Annual period ended {financial.period}. Thresholds are screening rules.</p>
            <ul className="grid gap-2 sm:grid-cols-2">
              {financial.checks.map((check) => (
                <li className="rounded-lg border p-3" key={check.name}>
                  <p className="font-semibold">{check.name} · {check.value == null ? "Unavailable" : number.format(check.value)}</p>
                  <p className={check.status === "flagged" ? "text-amber-800" : "text-gray-600"}>
                    {check.status === "flagged" ? "Flagged" : check.status === "within_threshold" ? "Within threshold" : "Insufficient data"}
                    {" · "}Flag if {check.direction} {check.threshold}
                  </p>
                  {check.status === "flagged" && <p className="mt-1">{check.explanation}</p>}
                </li>
              ))}
            </ul>
          </>
        ) : <p className="text-gray-500">Annual statements are unavailable.</p>}
      </section>
      <section className="space-y-2">
        <h4 className="font-semibold">Sector exposure</h4>
        {data.sector && <p className="text-gray-600">{[data.sector, data.industry].filter(Boolean).join(" · ")}</p>}
        <p>{data.sector_exposure ?? "Sector risk guidance is unavailable for this listing."}</p>
      </section>
      <section className="space-y-2 rounded-lg border p-4">
        <h4 className="font-semibold">Research evidence coverage <span className="font-normal capitalize">· {reliability.status}</span></h4>
        <ul className="space-y-1">
          <li>Price history · <span className="capitalize">{reliability.price_status}</span></li>
          <li>Financial statements · <span className="capitalize">{reliability.financial_status}</span> · {reliability.financial_quality.error_count} consistency errors, {reliability.financial_quality.warning_count} warnings</li>
          <li>Saved news · <span className="capitalize">{reliability.news_status}</span> · {reliability.media_records} media records, {reliability.official_records} official records, {reliability.records_with_conflicts} with potential conflicts</li>
        </ul>
        {reliability.news_status === "unavailable" && <p>Open the News &amp; Sentiment Analysis tab to retrieve and save recent coverage.</p>}
        <p className="text-gray-600">Coverage reflects the freshness and completeness of the inputs and any potential conflicts in saved reports.</p>
      </section>
      {evidence && (
        <>
          <section className="space-y-2">
            <h4 className="font-semibold">Cross-agent findings</h4>
            <p className="text-gray-600">
              The technical signal uses the 21-session price return ({percent(evidence.technical_return_pct)}).
              {" "}The news signal requires a majority sentiment across at least three dated media reports. {evidence.news_article_count} reports qualified.
              {evidence.news_window_start && ` Comparison dates: ${evidence.news_window_start} through ${evidence.news_window_end}.`}
            </p>
            <ul className="space-y-2">
              {evidence.comparisons.map(({ agents, findings, status }) => (
                <li key={JSON.stringify([agents, findings])} className="rounded-lg border p-3">
                  <p className="font-semibold">{agents.join(" and ")} · {
                    status === "divergent" ? "Potential disagreement" :
                    status === "aligned" ? "Directionally aligned" : "Insufficient directional evidence"
                  }</p>
                  <p className="capitalize">{findings.map((finding, index) => `${agents[index]}: ${finding ?? "Unavailable"}`).join(" · ")}</p>
                </li>
              ))}
            </ul>
          </section>
          <section className="space-y-2">
            <h4 className="font-semibold">Missing or outdated information</h4>
            {evidence.issues.length ? (
              <ul className="list-disc space-y-1 pl-5">
                {evidence.issues.map(({ kind, source, message }, index) => (
                  <li key={`${source}-${index}`}><strong>{kind} · {source}</strong> · {message}</li>
                ))}
              </ul>
            ) : <p>All reviewed inputs met the coverage and freshness checks.</p>}
          </section>
          <section className="space-y-2">
            <h4 className="font-semibold">Uncertainty and limitations</h4>
            <ul className="list-disc space-y-1 pl-5">
              {evidence.limitations.map((limitation) => <li key={limitation}>{limitation}</li>)}
            </ul>
          </section>
        </>
      )}
    </div>
  );
}
