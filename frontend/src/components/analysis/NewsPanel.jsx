import React from 'react';
import { Newspaper, ExternalLink, Clock, AlertTriangle, TrendingUp, TrendingDown, Minus } from 'lucide-react';

export default function NewsPanel({ news }) {
  if (!news) return null;

  const breakdown = news.sentiment_breakdown || {};
  const articles = news.articles || [];
  const corpEvents = news.corporate_events || [];
  const conflictingReports = news.conflicting_reports || [];
  const overall = news.overall_sentiment || 'Neutral';

  const badgeClass =
    overall === 'Positive'
      ? 'bg-emerald-50 text-emerald-800 border-emerald-200'
      : overall === 'Negative'
      ? 'bg-rose-50 text-rose-800 border-rose-200'
      : 'bg-amber-50 text-amber-800 border-amber-200';

  const SentIcon =
    overall === 'Positive' ? TrendingUp : overall === 'Negative' ? TrendingDown : Minus;

  return (
    <div className="space-y-6">
      <div className="glass-panel p-6 rounded-3xl space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3 pb-3 border-b border-[#E4E1D8]">
          <div className="flex items-center gap-2.5">
            <div className="p-2 rounded-xl bg-amber-50 border border-amber-200 text-amber-700">
              <Newspaper className="w-5 h-5" />
            </div>
            <div>
              <h3 className="font-display text-base font-bold text-slate-900">News & Sentiment Analysis Agent</h3>
              <p className="text-xs font-mono text-slate-500">
                {breakdown.total_articles || 0} recent headlines & announcements analyzed
              </p>
            </div>
          </div>

          <span className={`inline-flex items-center gap-1.5 text-xs font-mono font-bold px-3.5 py-1.5 rounded-full border ${badgeClass}`}>
            <SentIcon className="w-4 h-4" />
            {overall.toUpperCase()}
          </span>
        </div>

        <p className="text-sm text-slate-700 leading-relaxed">{news.explanation}</p>

        <div className="grid grid-cols-3 gap-3">
          <div className="p-3.5 rounded-2xl bg-emerald-50/70 border border-emerald-200">
            <span className="text-[10px] font-mono font-semibold text-emerald-700 uppercase block">Positive</span>
            <span className="font-mono text-xl font-extrabold text-emerald-800">{breakdown.positive || 0}</span>
          </div>
          <div className="p-3.5 rounded-2xl bg-rose-50/70 border border-rose-200">
            <span className="text-[10px] font-mono font-semibold text-rose-700 uppercase block">Negative</span>
            <span className="font-mono text-xl font-extrabold text-rose-800">{breakdown.negative || 0}</span>
          </div>
          <div className="p-3.5 rounded-2xl bg-[#FAF9F5] border border-[#E4E1D8]">
            <span className="text-[10px] font-mono font-semibold text-slate-500 uppercase block">Neutral</span>
            <span className="font-mono text-xl font-extrabold text-slate-800">{breakdown.neutral || 0}</span>
          </div>
        </div>

        {(breakdown.conflicting_signals || conflictingReports.length > 0) && (
          <div className="p-3.5 rounded-2xl bg-amber-50 border border-amber-200 text-xs text-amber-900 space-y-1">
            <div className="flex items-center gap-2 font-semibold">
              <AlertTriangle className="w-4 h-4 text-amber-700 flex-shrink-0" />
              <span>Conflicting Reports & Uncertainty</span>
            </div>
            {conflictingReports.length > 0 ? (
              conflictingReports.map((msg, i) => <p key={i} className="pl-6">{msg}</p>)
            ) : (
              <p className="pl-6">Conflicting positive and negative headlines detected across recent coverage.</p>
            )}
          </div>
        )}

        {corpEvents.length > 0 && (
          <div className="pt-2 space-y-2">
            <div className="text-xs font-mono font-bold text-slate-600 uppercase">
              Detected Corporate Events ({breakdown.official_announcements || news.official_announcements || 0} Official Announcements)
            </div>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              {corpEvents.map((ev, idx) => (
                <div key={idx} className="p-3.5 rounded-2xl bg-[#FAF9F5] border border-[#E4E1D8] space-y-1">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-bold text-slate-900">{ev.category}</span>
                    <span className="text-[10px] font-mono font-bold px-2 py-0.5 rounded-full bg-emerald-50 text-[#0A624C] border border-emerald-200">
                      {ev.count} item{ev.count > 1 ? 's' : ''}
                    </span>
                  </div>
                  <p className="text-xs text-slate-600">{ev.investor_relevance}</p>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>

      {articles.length > 0 && (
        <div className="glass-panel p-6 rounded-3xl space-y-4">
          <h4 className="font-display text-base font-bold text-slate-900 pb-2 border-b border-[#E4E1D8]">
            Source Articles & Corporate Events
          </h4>
          <div className="divide-y divide-[#EDEAE0]">
            {articles.map((art, idx) => {
              const sStyle =
                art.sentiment === 'Positive'
                  ? 'bg-emerald-50 text-emerald-800 border-emerald-200'
                  : art.sentiment === 'Negative'
                  ? 'bg-rose-50 text-rose-800 border-rose-200'
                  : 'bg-stone-100 text-slate-700 border-stone-200';
              return (
                <div key={idx} className="py-4 flex flex-col sm:flex-row sm:items-start justify-between gap-3">
                  <div className="space-y-1.5 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className={`text-[10px] font-mono font-bold px-2 py-0.5 rounded-full border ${sStyle}`}>
                        {art.sentiment.toUpperCase()}
                      </span>
                      {art.events?.map((ev) => (
                        <span
                          key={ev}
                          className="text-[10px] font-mono px-2 py-0.5 rounded bg-[#FAF9F5] text-slate-600 border border-[#E4E1D8]"
                        >
                          {ev}
                        </span>
                      ))}
                      <span className="text-[11px] font-mono text-slate-500">{art.publisher}</span>
                    </div>

                    <h5 className="text-sm font-bold text-slate-900 leading-snug">{art.title}</h5>
                    {art.summary && <p className="text-xs text-slate-600 leading-relaxed">{art.summary}</p>}
                    {art.investor_impact && (
                      <p className="text-[11px] font-medium text-[#0A624C] bg-emerald-50/60 px-2.5 py-1 rounded-lg border border-emerald-100">
                        Investor Impact: {art.investor_impact}
                      </p>
                    )}
                    {art.published_at && (
                      <p className="text-[11px] font-mono text-slate-400 flex items-center gap-1">
                        <Clock className="w-3 h-3" />
                        {new Date(art.published_at).toLocaleString()}
                      </p>
                    )}
                  </div>

                  {art.source_url && (
                    <a
                      href={art.source_url}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1 px-3 py-1.5 rounded-xl bg-[#FAF9F5] hover:bg-[#EFECE4] border border-[#DCD8CD] text-xs font-mono font-semibold text-[#0A624C] flex-shrink-0"
                    >
                      <span>READ</span>
                      <ExternalLink className="w-3.5 h-3.5" />
                    </a>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}

