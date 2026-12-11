import React, { useMemo, useState } from 'react';
import createPlotlyComponent from 'react-plotly.js/factory';
import Plotly from 'plotly.js-dist-min';
import {
  Newspaper,
  ExternalLink,
  Clock,
  AlertTriangle,
  CheckCircle2,
  TrendingUp,
  TrendingDown,
  Minus,
  Sparkles,
  Scale,
  HelpCircle,
  Filter,
  Building2,
  ShieldAlert,
  Briefcase,
  Coins,
  LineChart,
  RefreshCw,
} from 'lucide-react';

const Plot = createPlotlyComponent(Plotly);

const SENTIMENT_STYLES = {
  POSITIVE: {
    badge: 'bg-emerald-500/15 text-emerald-400 border-emerald-500/30',
    dot: 'bg-emerald-500',
    icon: TrendingUp,
  },
  NEGATIVE: {
    badge: 'bg-rose-500/15 text-rose-400 border-rose-500/30',
    dot: 'bg-rose-500',
    icon: TrendingDown,
  },
  NEUTRAL: {
    badge: 'bg-slate-500/15 text-slate-400 border-slate-500/30',
    dot: 'bg-slate-400',
    icon: Minus,
  },
};

const getCategoryIcon = (category = '') => {
  if (category.includes('Earnings')) return Coins;
  if (category.includes('Acquisitions')) return Briefcase;
  if (category.includes('Regulatory')) return ShieldAlert;
  if (category.includes('Expansion')) return Building2;
  if (category.includes('Analyst')) return LineChart;
  return Newspaper;
};

const NewsSentimentView = ({ data, loading, ticker, isDark, onRefresh }) => {
  const [sentimentFilter, setSentimentFilter] = useState('ALL');
  const [categoryFilter, setCategoryFilter] = useState('ALL');

  const articles = data?.articles || [];
  const dist = data?.sentiment_distribution || {};
  const categoryBreakdown = data?.category_breakdown || {};
  const timelinePoints = data?.timeline_points || [];
  const eventDetails = data?.corporate_event_details || [];
  const conflictingReports = data?.conflicting_reports || [];
  const uncertainInfo = data?.uncertain_information || [];

  const categories = useMemo(() => {
    const set = new Set(articles.map((a) => a.category).filter(Boolean));
    return ['ALL', ...Array.from(set)];
  }, [articles]);

  const filteredArticles = useMemo(() => {
    return articles.filter((art) => {
      const matchSent = sentimentFilter === 'ALL' || art.sentiment === sentimentFilter;
      const matchCat = categoryFilter === 'ALL' || art.category === categoryFilter;
      return matchSent && matchCat;
    });
  }, [articles, sentimentFilter, categoryFilter]);

  const gridColor = isDark ? '#1e293b' : '#e2e8f0';
  const textColor = isDark ? '#94a3b8' : '#475569';
  const hoverLabel = {
    bgcolor: isDark ? '#0f172a' : '#ffffff',
    bordercolor: isDark ? '#38bdf8' : '#0284c7',
    font: { color: isDark ? '#f8fafc' : '#0f172a', family: 'monospace', size: 12 },
  };

  if (loading && !data) {
    return (
      <div className={`p-12 rounded-2xl border text-center font-mono text-xs ${
        isDark ? 'bg-slate-900 border-slate-800 text-slate-400' : 'bg-white border-slate-200 text-slate-500'
      }`}>
        <Newspaper className="h-8 w-8 animate-pulse mx-auto mb-3 text-sky-500" />
        <p className="font-bold uppercase tracking-wider">Fetching Live Financial News & Sentiment for {ticker}...</p>
        <p className="mt-1 opacity-75">Scanning corporate announcements, M&A, regulatory updates & conflicts</p>
      </div>
    );
  }

  if (!data) return null;

  const avgScore = dist.average_score ?? 0;
  const isBullish = avgScore >= 0.2;
  const isBearish = avgScore <= -0.2;
  const heroTone = isBullish
    ? 'border-emerald-500/30 bg-emerald-500/5'
    : isBearish
    ? 'border-rose-500/30 bg-rose-500/5'
    : 'border-sky-500/30 bg-sky-500/5';

  return (
    <div className="space-y-6">
      {/* 1. Hero Sentiment Pulse Banner */}
      <div className={`p-5 sm:p-6 rounded-2xl border shadow-sm ${
        isDark ? `bg-slate-900 ${heroTone}` : `bg-white ${heroTone}`
      }`}>
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="space-y-1.5 max-w-3xl">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-[11px] font-mono font-bold uppercase tracking-wider px-2.5 py-0.5 rounded-full bg-sky-500/15 text-sky-400 border border-sky-500/30">
                News & Sentiment Intelligence // {data.ticker}
              </span>
              <span className={`text-[11px] font-mono font-bold px-2.5 py-0.5 rounded-full border ${
                isBullish
                  ? 'bg-emerald-500/15 text-emerald-400 border-emerald-500/30'
                  : isBearish
                  ? 'bg-rose-500/15 text-rose-400 border-rose-500/30'
                  : 'bg-amber-500/15 text-amber-400 border-amber-500/30'
              }`}>
                {data.overall_sentiment}
              </span>
              {data.data_source && (
                <span className="text-[11px] font-mono text-slate-400">
                  Source: {data.data_source}
                </span>
              )}
            </div>
            <p className={`text-sm leading-relaxed pt-1 ${isDark ? 'text-slate-200' : 'text-slate-700'}`}>
              {data.sentiment_summary}
            </p>
          </div>

          <div className="flex items-center gap-3">
            <div className={`px-4 py-2.5 rounded-xl border text-center min-w-[120px] ${
              isDark ? 'bg-slate-950/70 border-slate-800' : 'bg-slate-50 border-slate-200'
            }`}>
              <div className="text-[10px] font-mono uppercase text-slate-400">Polarity Index</div>
              <div className={`text-2xl font-mono font-bold ${
                isBullish ? 'text-emerald-400' : isBearish ? 'text-rose-400' : 'text-sky-400'
              }`}>
                {avgScore >= 0 ? `+${avgScore.toFixed(2)}` : avgScore.toFixed(2)}
              </div>
              <div className="text-[10px] font-mono text-slate-500">Scale -1.0 to +1.0</div>
            </div>

            {onRefresh && (
              <button
                type="button"
                onClick={onRefresh}
                disabled={loading}
                className={`p-2.5 rounded-xl border transition cursor-pointer ${
                  isDark
                    ? 'bg-slate-950 border-slate-800 text-slate-300 hover:border-sky-500/50 hover:text-sky-400'
                    : 'bg-white border-slate-200 text-slate-700 hover:border-sky-500 hover:text-sky-600'
                }`}
                title="Refresh Live News Feed"
              >
                <RefreshCw className={`h-4 w-4 ${loading ? 'animate-spin' : ''}`} />
              </button>
            )}
          </div>
        </div>

        {/* 4 Sentiment KPI Pills */}
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 mt-5">
          <div className={`p-3 rounded-xl border ${isDark ? 'bg-slate-950/60 border-slate-800' : 'bg-slate-50 border-slate-200'}`}>
            <div className="text-[10px] font-mono uppercase text-slate-400">Total Articles</div>
            <div className={`text-xl font-mono font-bold mt-0.5 ${isDark ? 'text-white' : 'text-slate-900'}`}>
              {dist.total_articles ?? 0}
            </div>
          </div>
          <div className="p-3 rounded-xl border border-emerald-500/20 bg-emerald-500/5">
            <div className="text-[10px] font-mono uppercase text-emerald-400">Positive</div>
            <div className="text-xl font-mono font-bold mt-0.5 text-emerald-400">
              {dist.positive_count ?? 0}
            </div>
          </div>
          <div className="p-3 rounded-xl border border-rose-500/20 bg-rose-500/5">
            <div className="text-[10px] font-mono uppercase text-rose-400">Negative</div>
            <div className="text-xl font-mono font-bold mt-0.5 text-rose-400">
              {dist.negative_count ?? 0}
            </div>
          </div>
          <div className="p-3 rounded-xl border border-slate-500/20 bg-slate-500/5">
            <div className="text-[10px] font-mono uppercase text-slate-400">Neutral</div>
            <div className={`text-xl font-mono font-bold mt-0.5 ${isDark ? 'text-slate-300' : 'text-slate-700'}`}>
              {dist.neutral_count ?? 0}
            </div>
          </div>
        </div>
      </div>

      {/* 2. Interactive Plotly Charts Row */}
      {articles.length > 0 && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          {/* Polarity Timeline */}
          <div className={`p-4 sm:p-5 rounded-2xl border shadow-sm ${
            isDark ? 'bg-slate-900 border-slate-800' : 'bg-white border-slate-200'
          }`}>
            <div className="flex items-center justify-between mb-2">
              <h3 className={`text-xs font-mono font-bold uppercase tracking-wider ${isDark ? 'text-white' : 'text-slate-900'}`}>
                Article Sentiment Polarity Trajectory
              </h3>
              <span className="text-[10px] font-mono text-slate-400">Oldest → Latest</span>
            </div>
            <Plot
              data={[
                {
                  type: 'bar',
                  x: timelinePoints.map((p) => `#${p.index}`),
                  y: timelinePoints.map((p) => p.score),
                  text: timelinePoints.map((p) => `${p.title}<br>Category: ${p.category}`),
                  marker: {
                    color: timelinePoints.map((p) =>
                      p.score > 0 ? '#10b981' : p.score < 0 ? '#f43f5e' : '#64748b'
                    ),
                  },
                  hovertemplate: '<b>%{text}</b><br>Polarity: %{y:+.2f}<extra></extra>',
                },
              ]}
              layout={{
                autosize: true,
                height: 250,
                margin: { l: 44, r: 16, t: 10, b: 32 },
                paper_bgcolor: 'rgba(0,0,0,0)',
                plot_bgcolor: 'rgba(0,0,0,0)',
                font: { color: textColor, family: 'monospace', size: 10 },
                hoverlabel: hoverLabel,
                xaxis: { gridcolor: gridColor, title: { text: 'Article Sequence', font: { size: 10 } } },
                yaxis: {
                  range: [-1.05, 1.05],
                  gridcolor: gridColor,
                  zeroline: true,
                  zerolinecolor: '#64748b',
                  title: { text: 'Score', font: { size: 10 } },
                },
              }}
              config={{ responsive: true, displaylogo: false }}
              style={{ width: '100%', height: '250px' }}
              useResizeHandler={true}
            />
          </div>

          {/* Corporate Event Category Breakdown */}
          <div className={`p-4 sm:p-5 rounded-2xl border shadow-sm ${
            isDark ? 'bg-slate-900 border-slate-800' : 'bg-white border-slate-200'
          }`}>
            <div className="flex items-center justify-between mb-2">
              <h3 className={`text-xs font-mono font-bold uppercase tracking-wider ${isDark ? 'text-white' : 'text-slate-900'}`}>
                Corporate Announcement & Topic Mix
              </h3>
              <span className="text-[10px] font-mono text-slate-400">Live Categorization</span>
            </div>
            <Plot
              data={[
                {
                  type: 'pie',
                  hole: 0.52,
                  labels: Object.keys(categoryBreakdown),
                  values: Object.values(categoryBreakdown),
                  textinfo: 'label+percent',
                  textfont: { size: 10, color: isDark ? '#e2e8f0' : '#0f172a' },
                  hovertemplate: '<b>%{label}</b><br>Articles: %{value} (%{percent})<extra></extra>',
                  marker: {
                    colors: ['#0ea5e9', '#10b981', '#f59e0b', '#8b5cf6', '#f43f5e', '#64748b'],
                  },
                },
              ]}
              layout={{
                autosize: true,
                height: 250,
                margin: { l: 10, r: 10, t: 10, b: 10 },
                paper_bgcolor: 'rgba(0,0,0,0)',
                plot_bgcolor: 'rgba(0,0,0,0)',
                font: { color: textColor, family: 'monospace', size: 10 },
                hoverlabel: hoverLabel,
                showlegend: false,
              }}
              config={{ responsive: true, displaylogo: false }}
              style={{ width: '100%', height: '250px' }}
              useResizeHandler={true}
            />
          </div>
        </div>
      )}

      {/* 3. Conflicting Reports & Uncertain Information Radar */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Conflicting Reports */}
        <div className={`p-5 rounded-2xl border shadow-sm ${
          isDark ? 'bg-slate-900 border-slate-800' : 'bg-white border-slate-200'
        }`}>
          <div className="flex items-center space-x-2 mb-3">
            <Scale className="h-4 w-4 text-amber-500" />
            <h3 className={`text-xs font-mono font-bold uppercase tracking-wider ${isDark ? 'text-white' : 'text-slate-900'}`}>
              Conflicting Reports Detection
            </h3>
          </div>
          {conflictingReports.length > 0 ? (
            <ul className="space-y-2.5">
              {conflictingReports.map((item, idx) => (
                <li
                  key={idx}
                  className="p-3 rounded-xl border border-amber-500/25 bg-amber-500/10 text-xs leading-relaxed text-amber-300 flex items-start space-x-2"
                >
                  <AlertTriangle className="h-4 w-4 text-amber-400 shrink-0 mt-0.5" />
                  <span className={isDark ? 'text-amber-200' : 'text-amber-900'}>{item}</span>
                </li>
              ))}
            </ul>
          ) : (
            <div className="p-3.5 rounded-xl border border-emerald-500/20 bg-emerald-500/5 text-xs flex items-center space-x-2">
              <CheckCircle2 className="h-4 w-4 text-emerald-500 shrink-0" />
              <span className={isDark ? 'text-emerald-200' : 'text-emerald-800'}>
                No major conflicting narratives detected across current headlines.
              </span>
            </div>
          )}
        </div>

        {/* Uncertain / Speculative Information */}
        <div className={`p-5 rounded-2xl border shadow-sm ${
          isDark ? 'bg-slate-900 border-slate-800' : 'bg-white border-slate-200'
        }`}>
          <div className="flex items-center space-x-2 mb-3">
            <HelpCircle className="h-4 w-4 text-sky-500" />
            <h3 className={`text-xs font-mono font-bold uppercase tracking-wider ${isDark ? 'text-white' : 'text-slate-900'}`}>
              Uncertain & Speculative Information Audit
            </h3>
          </div>
          {uncertainInfo.length > 0 ? (
            <ul className="space-y-2.5">
              {uncertainInfo.map((item, idx) => (
                <li
                  key={idx}
                  className="p-3 rounded-xl border border-sky-500/25 bg-sky-500/10 text-xs leading-relaxed flex items-start space-x-2"
                >
                  <AlertTriangle className="h-4 w-4 text-sky-400 shrink-0 mt-0.5" />
                  <span className={isDark ? 'text-sky-100' : 'text-sky-900'}>{item}</span>
                </li>
              ))}
            </ul>
          ) : (
            <div className="p-3.5 rounded-xl border border-emerald-500/20 bg-emerald-500/5 text-xs flex items-center space-x-2">
              <CheckCircle2 className="h-4 w-4 text-emerald-500 shrink-0" />
              <span className={isDark ? 'text-emerald-200' : 'text-emerald-800'}>
                Retrieved articles use direct reporting without speculative rumor markers.
              </span>
            </div>
          )}
        </div>
      </div>

      {/* 4. Corporate Events Spotlight ("Why It Matters to Investors") */}
      {eventDetails.length > 0 && (
        <div className={`p-5 rounded-2xl border shadow-sm ${
          isDark ? 'bg-slate-900 border-slate-800' : 'bg-white border-slate-200'
        }`}>
          <div className="flex items-center space-x-2 mb-4">
            <Sparkles className="h-4 w-4 text-sky-500" />
            <h3 className={`text-xs font-mono font-bold uppercase tracking-wider ${isDark ? 'text-white' : 'text-slate-900'}`}>
              Key Corporate Events & Investor Impact
            </h3>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {eventDetails.map((ev, idx) => {
              const IconComp = getCategoryIcon(ev.category);
              const style = SENTIMENT_STYLES[ev.sentiment] || SENTIMENT_STYLES.NEUTRAL;
              return (
                <div
                  key={idx}
                  className={`p-4 rounded-xl border flex flex-col justify-between gap-3 ${
                    isDark ? 'bg-slate-950/70 border-slate-800' : 'bg-slate-50 border-slate-200'
                  }`}
                >
                  <div className="space-y-2">
                    <div className="flex items-center justify-between gap-2">
                      <span className="inline-flex items-center space-x-1.5 text-[11px] font-mono font-semibold text-sky-400">
                        <IconComp className="h-3.5 w-3.5" />
                        <span>{ev.category}</span>
                      </span>
                      <span className={`text-[10px] font-mono font-bold px-2 py-0.5 rounded-full border ${style.badge}`}>
                        {ev.sentiment}
                      </span>
                    </div>
                    <h4 className={`text-sm font-semibold leading-snug ${isDark ? 'text-white' : 'text-slate-900'}`}>
                      {ev.title}
                    </h4>
                    <p className={`text-xs leading-relaxed p-2.5 rounded-lg border ${
                      isDark ? 'bg-slate-900 border-slate-800 text-slate-300' : 'bg-white border-slate-200 text-slate-600'
                    }`}>
                      <span className="font-mono font-bold text-sky-400">Why It Matters: </span>
                      {ev.why_it_matters}
                    </p>
                  </div>
                  <div className="flex items-center justify-between text-[11px] font-mono text-slate-400 pt-1">
                    <span>{ev.publisher} • {ev.published_at}</span>
                    <a
                      href={ev.source_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center space-x-1 text-sky-400 hover:text-sky-300"
                    >
                      <span>Source</span>
                      <ExternalLink className="h-3 w-3" />
                    </a>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* 5. Filterable Live News Feed with Source Citations */}
      <div className={`p-5 rounded-2xl border shadow-sm ${
        isDark ? 'bg-slate-900 border-slate-800' : 'bg-white border-slate-200'
      }`}>
        <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
          <div className="flex items-center space-x-2">
            <Newspaper className="h-4 w-4 text-sky-500" />
            <h3 className={`text-xs font-mono font-bold uppercase tracking-wider ${isDark ? 'text-white' : 'text-slate-900'}`}>
              Live Financial News Feed & Citations ({filteredArticles.length})
            </h3>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {['ALL', 'POSITIVE', 'NEGATIVE', 'NEUTRAL'].map((s) => (
              <button
                key={s}
                type="button"
                onClick={() => setSentimentFilter(s)}
                className={`px-2.5 py-1 rounded-lg text-[11px] font-mono font-semibold border cursor-pointer transition ${
                  sentimentFilter === s
                    ? 'bg-sky-600 text-white border-sky-500'
                    : isDark
                    ? 'bg-slate-950 border-slate-800 text-slate-400 hover:text-white'
                    : 'bg-slate-100 border-slate-200 text-slate-600 hover:text-slate-900'
                }`}
              >
                {s}
              </button>
            ))}

            <div className="flex items-center space-x-1">
              <Filter className="h-3.5 w-3.5 text-slate-400" />
              <select
                value={categoryFilter}
                onChange={(e) => setCategoryFilter(e.target.value)}
                className={`text-[11px] font-mono px-2.5 py-1 rounded-lg border outline-none ${
                  isDark ? 'bg-slate-950 border-slate-800 text-slate-300' : 'bg-slate-100 border-slate-200 text-slate-700'
                }`}
              >
                {categories.map((cat) => (
                  <option key={cat} value={cat}>
                    {cat === 'ALL' ? 'All Categories' : cat}
                  </option>
                ))}
              </select>
            </div>
          </div>
        </div>

        {filteredArticles.length === 0 ? (
          <div className="p-8 text-center text-xs font-mono text-slate-400">
            No articles match the selected filter.
          </div>
        ) : (
          <div className="space-y-3">
            {filteredArticles.map((art, idx) => {
              const style = SENTIMENT_STYLES[art.sentiment] || SENTIMENT_STYLES.NEUTRAL;
              const SentIcon = style.icon;
              return (
                <div
                  key={idx}
                  className={`p-4 rounded-xl border transition ${
                    isDark
                      ? 'bg-slate-950/60 border-slate-800 hover:border-slate-700'
                      : 'bg-slate-50 border-slate-200 hover:border-slate-300'
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className={`inline-flex items-center space-x-1 text-[10px] font-mono font-bold px-2 py-0.5 rounded-full border ${style.badge}`}>
                        <SentIcon className="h-3 w-3" />
                        <span>{art.sentiment} ({art.sentiment_score >= 0 ? `+${art.sentiment_score}` : art.sentiment_score})</span>
                      </span>
                      <span className={`text-[10px] font-mono px-2 py-0.5 rounded-full border ${
                        isDark ? 'bg-slate-900 border-slate-700 text-slate-300' : 'bg-white border-slate-300 text-slate-700'
                      }`}>
                        {art.category}
                      </span>
                      {art.is_uncertain && (
                        <span
                          className="text-[10px] font-mono px-2 py-0.5 rounded-full border bg-amber-500/15 text-amber-400 border-amber-500/30"
                          title={art.uncertainty_reason || 'Speculative language detected'}
                        >
                          Speculative / Unconfirmed
                        </span>
                      )}
                    </div>
                    <div className="flex items-center space-x-1.5 text-[11px] font-mono text-slate-400">
                      <Clock className="h-3 w-3" />
                      <span>{art.published_at}</span>
                    </div>
                  </div>

                  <h4 className={`text-sm font-semibold leading-snug mb-1.5 ${isDark ? 'text-white' : 'text-slate-900'}`}>
                    {art.title}
                  </h4>

                  {art.summary && (
                    <p className={`text-xs leading-relaxed mb-2 ${isDark ? 'text-slate-400' : 'text-slate-600'}`}>
                      {art.summary}
                    </p>
                  )}

                  <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-slate-800/40 text-[11px] font-mono">
                    <span className="text-slate-400">
                      Publisher: <strong className={isDark ? 'text-slate-200' : 'text-slate-800'}>{art.publisher}</strong>
                    </span>
                    <a
                      href={art.source_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center space-x-1 text-sky-400 hover:text-sky-300 font-semibold"
                    >
                      <span>Read Original Article</span>
                      <ExternalLink className="h-3 w-3" />
                    </a>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* 6. Mandatory Disclaimer */}
      <div className={`p-3.5 rounded-xl border text-[11px] font-mono flex items-center space-x-2 ${
        isDark ? 'bg-slate-900/60 border-slate-800 text-slate-400' : 'bg-slate-50 border-slate-200 text-slate-500'
      }`}>
        <AlertTriangle className="h-4 w-4 text-amber-500 shrink-0" />
        <span>{data.disclaimer}</span>
      </div>
    </div>
  );
};

export default NewsSentimentView;
