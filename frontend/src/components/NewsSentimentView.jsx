/**
 * Displays News & Sentiment Agent results:
 * - Overall Sentiment, Score, Duplicates Filtered & Percentage Distribution Chart
 * - Official Announcements / Filings & Corporate Events Summary
 * - Conflicting Reports & Outdated / Unverified Information Warnings
 * - Rich News Cards with Importance, Confidence, Impact Explanation & Source Links
 */
import { useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  AlertTriangle,
  Building2,
  Code2,
  ExternalLink,
  GitCompare,
  Info,
  Newspaper,
} from "lucide-react";

export default function NewsSentimentView({ data, loading, onRun }) {
  const [showTrace, setShowTrace] = useState(false);

  if (loading) {
    return (
      <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-8 text-center text-sm text-slate-400">
        Running News &amp; Sentiment Agent (retrieving news, filings, events, and sentiment)...
      </div>
    );
  }

  if (!data) {
    return (
      <div className="rounded-2xl border border-dashed border-slate-800 bg-slate-900/40 p-8 text-center">
        <p className="text-sm text-slate-400 mb-3">
          Run the News &amp; Sentiment Agent to collect financial news, official announcements,
          corporate events, and sentiment classifications.
        </p>
        <button
          type="button"
          onClick={onRun}
          className="rounded-lg bg-emerald-500 px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-emerald-400"
        >
          Run News &amp; Sentiment Agent
        </button>
      </div>
    );
  }

  const out = data.output || {};
  const dist = out.sentiment_distribution || {};
  const pct = out.sentiment_percentages || {};
  const total = out.article_count || 0;

  const calcPct = (key) =>
    pct[key] !== undefined
      ? pct[key]
      : total > 0
      ? Number((((dist[key] || 0) / total) * 100).toFixed(1))
      : 0;

  const chartData = [
    { name: "Positive", pct: calcPct("Positive"), count: dist.Positive || 0, color: "#10b981" },
    { name: "Neutral", pct: calcPct("Neutral"), count: dist.Neutral || 0, color: "#94a3b8" },
    { name: "Negative", pct: calcPct("Negative"), count: dist.Negative || 0, color: "#f43f5e" },
  ];

  const badgeClass =
    out.overall_sentiment === "Positive"
      ? "bg-emerald-500/15 text-emerald-400 border-emerald-500/30"
      : out.overall_sentiment === "Negative"
      ? "bg-rose-500/15 text-rose-400 border-rose-500/30"
      : "bg-amber-500/15 text-amber-400 border-amber-500/30";

  const eventsSummary = Object.entries(out.corporate_events_summary || {});
  const officialAnnouncements = out.official_announcements || [];
  const conflictingReports = out.conflicting_reports || [];
  const uncertaintyWarnings = out.uncertainty_warnings || [];

  return (
    <div className="space-y-5">
      {/* Header & Sentiment Distribution (%) */}
      <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="flex flex-wrap items-center gap-2.5">
              <Newspaper className="h-5 w-5 text-emerald-400" />
              <h3 className="text-base font-semibold text-white">
                News &amp; Sentiment Agent — {out.company_name || out.ticker}
              </h3>
              <span
                className={`rounded-full border px-2.5 py-0.5 text-xs font-semibold ${badgeClass}`}
              >
                {out.overall_sentiment}
              </span>
            </div>
            <p className="mt-1 text-xs text-slate-400">
              Articles Analyzed: {total} • Duplicates Filtered: {out.duplicates_removed || 0} •
              Avg Score: {out.average_sentiment_score ?? 0} (-1.0 to +1.0)
            </p>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setShowTrace((s) => !s)}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 px-3 py-1.5 text-xs text-slate-300 hover:bg-slate-800"
            >
              <Code2 className="h-3.5 w-3.5" />
              {showTrace ? "Hide" : "Show"} Input/Output JSON
            </button>
            <button
              type="button"
              onClick={onRun}
              className="rounded-lg bg-emerald-500 px-3 py-1.5 text-xs font-semibold text-slate-950 hover:bg-emerald-400"
            >
              Refresh
            </button>
          </div>
        </div>

        {/* Percentage Breakdown Pills */}
        <div className="mt-4 grid grid-cols-3 gap-3 text-xs">
          {chartData.map((c) => (
            <div
              key={c.name}
              className="rounded-xl border border-slate-800 bg-slate-950/60 p-3 flex items-center justify-between"
            >
              <span className="text-slate-300 font-medium">{c.name}</span>
              <span className="font-bold text-white">
                {c.pct}% <span className="text-slate-400 font-normal">({c.count})</span>
              </span>
            </div>
          ))}
        </div>

        {/* Sentiment Distribution Percentage Chart */}
        <div className="mt-4 h-44 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={chartData}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
              <XAxis dataKey="name" tick={{ fill: "#94a3b8", fontSize: 11 }} />
              <YAxis
                domain={[0, 100]}
                tickFormatter={(v) => `${v}%`}
                tick={{ fill: "#94a3b8", fontSize: 11 }}
                width={45}
              />
              <Tooltip
                contentStyle={{
                  backgroundColor: "#0f172a",
                  borderColor: "#334155",
                  borderRadius: "8px",
                  fontSize: "12px",
                }}
                formatter={(value, _name, props) => [
                  `${value}% (${props.payload.count} article${props.payload.count === 1 ? "" : "s"})`,
                  "Share",
                ]}
              />
              <Bar dataKey="pct" name="Share (%)" radius={[6, 6, 0, 0]}>
                {chartData.map((entry) => (
                  <Cell key={entry.name} fill={entry.color} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>

        {/* Corporate Events Detected */}
        {eventsSummary.length > 0 && (
          <div className="mt-4 pt-3 border-t border-slate-800">
            <div className="text-xs font-semibold text-slate-300 mb-2">
              Corporate Events &amp; Topics Detected
            </div>
            <div className="flex flex-wrap gap-2">
              {eventsSummary.map(([cat, count]) => (
                <span
                  key={cat}
                  className="rounded-full border border-slate-700 bg-slate-950 px-2.5 py-1 text-[11px] text-slate-200"
                >
                  {cat}: <strong className="text-emerald-400">{count}</strong>
                </span>
              ))}
            </div>
          </div>
        )}
      </div>

      {/* Conflicting Information & Uncertainty Warnings */}
      {(conflictingReports.length > 0 || uncertaintyWarnings.length > 0) && (
        <div className="rounded-2xl border border-amber-500/30 bg-amber-500/10 p-4 space-y-2.5 text-xs">
          <div className="flex items-center gap-2 font-semibold text-amber-300">
            <AlertTriangle className="h-4 w-4 shrink-0" />
            Source Conflicts &amp; Data Reliability Warnings
          </div>
          {conflictingReports.map((c, idx) => (
            <div key={idx} className="rounded-xl border border-amber-500/20 bg-slate-950/60 p-3">
              <div className="flex items-center gap-1.5 font-semibold text-amber-200">
                <GitCompare className="h-3.5 w-3.5" />
                {c.topic}
              </div>
              <p className="mt-1 text-slate-300">{c.detail}</p>
            </div>
          ))}
          {uncertaintyWarnings.length > 0 && (
            <ul className="list-disc pl-5 space-y-1 text-amber-200/90">
              {uncertaintyWarnings.map((w, idx) => (
                <li key={idx}>{w}</li>
              ))}
            </ul>
          )}
        </div>
      )}

      {/* Official Company Announcements & Filings */}
      {officialAnnouncements.length > 0 && (
        <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5 space-y-3">
          <div className="flex items-center gap-2 text-sm font-semibold text-white">
            <Building2 className="h-4 w-4 text-sky-400" />
            Official Filings &amp; Corporate Calendar ({officialAnnouncements.length})
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5 text-xs">
            {officialAnnouncements.map((ann, idx) => (
              <div
                key={idx}
                className="rounded-xl border border-slate-800 bg-slate-950/60 p-3 flex items-start justify-between gap-2"
              >
                <div className="min-w-0">
                  <div className="flex items-center gap-2">
                    <span className="rounded bg-sky-500/15 px-2 py-0.5 text-[10px] font-semibold text-sky-300">
                      {ann.type}
                    </span>
                    <span className="text-[11px] text-slate-400">{ann.date || "N/A"}</span>
                  </div>
                  <div className="mt-1 font-medium text-white">{ann.title}</div>
                  <div className="mt-0.5 text-[11px] text-slate-500">{ann.source}</div>
                </div>
                {ann.url && (
                  <a
                    href={ann.url}
                    target="_blank"
                    rel="noreferrer"
                    className="shrink-0 text-sky-400 hover:text-sky-300"
                    title="Open official link"
                  >
                    <ExternalLink className="h-3.5 w-3.5" />
                  </a>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Articles Feed */}
      <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5 space-y-3">
        <h4 className="text-sm font-semibold text-white">
          Financial News &amp; Investor Impact ({out.articles?.length || 0})
        </h4>

        {!out.articles?.length ? (
          <p className="text-xs text-slate-400">
            No recent news articles were found for {out.ticker}.
          </p>
        ) : (
          <div className="space-y-3">
            {out.articles.map((art, idx) => {
              const sentPill =
                art.sentiment_label === "Positive"
                  ? "bg-emerald-500/15 text-emerald-400"
                  : art.sentiment_label === "Negative"
                  ? "bg-rose-500/15 text-rose-400"
                  : "bg-slate-800 text-slate-300";

              const impPill =
                art.importance === "High"
                  ? "bg-rose-500/15 text-rose-300 border border-rose-500/30"
                  : art.importance === "Medium"
                  ? "bg-amber-500/15 text-amber-300 border border-amber-500/30"
                  : "bg-slate-800 text-slate-300";

              const confPill =
                art.confidence_level === "High"
                  ? "text-emerald-400"
                  : art.confidence_level === "Low"
                  ? "text-rose-400"
                  : "text-amber-400";

              return (
                <div
                  key={idx}
                  className="rounded-xl border border-slate-800 bg-slate-950/60 p-4 space-y-2.5"
                >
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div className="flex-1 min-w-0">
                      {art.url ? (
                        <a
                          href={art.url}
                          target="_blank"
                          rel="noreferrer"
                          className="text-xs font-semibold text-white hover:text-emerald-400 inline-flex items-center gap-1.5"
                        >
                          <span>{art.title}</span>
                          <ExternalLink className="h-3 w-3 shrink-0" />
                        </a>
                      ) : (
                        <div className="text-xs font-semibold text-white">
                          {art.title}
                        </div>
                      )}

                      {art.summary && (
                        <p className="mt-1 text-xs text-slate-300 leading-relaxed">
                          {art.summary}
                        </p>
                      )}
                    </div>

                    <div className="flex flex-wrap items-center gap-1.5 shrink-0">
                      <span className={`rounded-full px-2.5 py-0.5 text-[10px] font-semibold ${sentPill}`}>
                        {art.sentiment_label} ({art.sentiment_score})
                      </span>
                      {art.importance && (
                        <span className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${impPill}`}>
                          {art.importance} Importance
                        </span>
                      )}
                      {art.event_category && (
                        <span className="rounded-full border border-slate-700 bg-slate-900 px-2 py-0.5 text-[10px] text-sky-300">
                          {art.event_category}
                        </span>
                      )}
                    </div>
                  </div>

                  {art.potential_impact && (
                    <div className="rounded-lg border border-slate-800/80 bg-slate-900/70 px-3 py-2 text-[11px] text-slate-300 flex items-start gap-2">
                      <Info className="h-3.5 w-3.5 text-sky-400 shrink-0 mt-0.5" />
                      <span>
                        <strong className="text-slate-200">Investor Impact:</strong>{" "}
                        {art.potential_impact}
                      </span>
                    </div>
                  )}

                  {art.warnings?.length > 0 && (
                    <div className="text-[11px] text-amber-300 flex items-start gap-1.5">
                      <AlertTriangle className="h-3.5 w-3.5 shrink-0 mt-0.5" />
                      <span>{art.warnings.join(" ")}</span>
                    </div>
                  )}

                  <div className="flex flex-wrap items-center gap-3 text-[11px] text-slate-500">
                    <span>Source: {art.publisher}</span>
                    <span>Published: {art.published_at}</span>
                    <span>Freshness: {art.freshness_status || "Recent"}</span>
                    <span>
                      Confidence:{" "}
                      <strong className={confPill}>
                        {art.confidence_level || "Medium"}
                      </strong>
                    </span>
                    <span>Feed: {art.origin}</span>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* Input -> Processing -> Output Trace */}
      {showTrace && (
        <div className="rounded-2xl border border-slate-800 bg-slate-950 p-4 text-xs">
          <div className="font-semibold text-emerald-400 mb-2">
            Agent Execution Trace (Input → Processing → Output JSON)
          </div>
          <pre className="overflow-x-auto text-[11px] text-slate-300 max-h-96">
            {JSON.stringify(data, null, 2)}
          </pre>
        </div>
      )}
    </div>
  );
}
