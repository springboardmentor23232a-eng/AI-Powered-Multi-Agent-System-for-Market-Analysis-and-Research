import React, { useState, useEffect, useRef, useMemo } from 'react';
import {
  ArrowLeft,
  Download,
  Building2,
  BarChart3,
  TrendingUp,
  MessageSquare,
  Shield,
  AlertTriangle,
  CheckCircle2,
  ArrowUpRight,
  FileText,
  Info,
  Sparkles,
  ChevronRight,
  ChevronDown,
  ChevronUp,
  Target,
  LineChart,
  Bookmark,
  ExternalLink,
  Clock,
  RefreshCw,
  HelpCircle,
  Globe,
  Newspaper,
  Scale,
} from 'lucide-react';
import { api } from '../api/client';
import StockLogo from './StockLogo';
import ExportModal from './ExportModal';
import StockCharts from './StockCharts';
import ReportUnderstandingGuide from './ReportUnderstandingGuide';
import { getStockCurrency, formatLargeMoney } from '../constants/markets';

const METRIC_HELP = {
  pe_ratio:
    'P/E Ratio: Compares current share price to trailing 12-month earnings per share. Lower multiples can indicate cheaper valuation while higher multiples reflect growth expectations, though norms vary by sector and are not standalone buy/sell rules. Unavailable indicates negative or unreported earnings, not zero.',
  forward_pe:
    'Forward P/E: Share price divided by consensus next-12-month estimated earnings per share. Helps compare current valuation against expected profit growth, though forecasts can change. Unavailable means analyst estimates were not reported rather than zero.',
  price_to_book:
    'P/B Ratio: Compares market value to accounting book equity per share. Roughly 1.0x aligns with net asset value; banks and capital-heavy businesses are often compared by P/B vs ROE rather than fixed cutoffs. Unavailable indicates missing book-value data.',
  roe:
    'Return on Equity (ROE): Annual net income divided by shareholders’ equity, measuring profit efficiency on equity capital. Readings above ~15% often indicate strong capital returns depending on leverage and industry context. Unavailable reflects missing earnings or equity figures, never zero.',
  revenue_growth:
    'Revenue Growth (YoY): Year-over-year percentage change in total revenue. Positive figures signal top-line expansion and negative figures contraction; context such as cyclicality or acquisitions matters. Unavailable means prior-period comparison data was not available.',
  profit_margins:
    'Net Profit Margin: Percentage of revenue remaining as net profit after operating expenses, interest, and taxes. Higher margins suggest stronger pricing power or cost discipline relative to industry peers. Unavailable means source margins were missing rather than 0%.',
  debt_to_equity:
    'Debt-to-Equity: Compares total financial debt to shareholders’ equity to gauge financial leverage. Higher ratios imply greater debt reliance, though utilities and financials carry structurally higher leverage than software firms. Unavailable or Not Applicable reflects reporting structure, not zero.',
  free_cash_flow:
    'Free Cash Flow: Operating cash flow minus capital expenditures. Positive cash generation funds dividends, buybacks, or debt reduction, whereas negative figures can stem from heavy reinvestment or losses. Financial institutions often report Unavailable/Not Applicable.',
  rsi_14:
    'RSI (14-Day): Momentum oscillator on a 0–100 scale measuring recent gain/loss speed. Reference zones: above 70 often signals overbought stretch and below 30 oversold pressure, though strong trends can stay elevated without reversing. Unavailable means insufficient price history.',
  macd:
    'MACD (12, 26, 9): Trend-following momentum gauge comparing 12-day and 26-day EMAs against a 9-day signal line. Crossovers above the signal line suggest improving momentum and below it softening momentum; confirm with broader trend context. Unavailable reflects too few bars.',
  ema:
    'EMA (12 / 20 / 26 / 50): Exponential Moving Averages weight recent closing prices more heavily to track short- and medium-term trend direction. Price holding above rising EMAs reflects positive momentum, while choppy markets can whip-saw signals. Unavailable means insufficient history.',
  sma:
    'SMA (50 / 200): Simple Moving Averages track medium-term (50-day) and long-term (200-day) average price. Price above SMA-200 or SMA-50 crossing above SMA-200 (Golden Cross) reflects structural trend strength, though SMAs lag turns. Unavailable means history is shorter than the window.',
  volatility:
    'Annualized Volatility: Standard deviation of daily returns scaled to ~252 trading days. Around 15–20% typically reflects calmer blue-chip movement while >35% signals wider uncertainty, varying across sectors. Unavailable indicates missing return history, not zero volatility.',
  max_drawdown:
    'Maximum Drawdown: Largest peak-to-trough percentage decline across the analysed historical window. Quantifies worst historical loss depth as context for downside tolerance rather than predicting future ceilings. Unavailable reflects insufficient historical bars.',
  support_resistance:
    'Support & Resistance: Historical price zones where buying interest (Support) or selling pressure (Resistance) previously slowed price moves. Useful reference levels rather than hard walls—strong catalysts can break either boundary. Unavailable means range bounds could not be established.',
  risk_severity:
    'Risk Severity Score (0–10): Composite FinCrew rating combining historical volatility, maximum drawdown, balance-sheet risk, and cross-agent uncertainty. As rough context: <3.5 lower risk, 3.5–6.5 moderate, >6.5 elevated risk—never an automated trade instruction.',
  base_case:
    'Base Case Scenario: Central modeled 12-month outcome assuming prevailing revenue, margin, and technical trends continue without sudden macro shocks. Serves as a structured baseline, not a price guarantee.',
  bear_case:
    'Bearish Case Scenario: Moderate downside projection factoring potential multiple compression, slower growth, or margin pressure anchored to historical volatility. Helps evaluate downside resilience rather than forecasting certain loss.',
  severe_stress_case:
    'Severe Stress Case: Tail-risk downside model capturing sharp market drawdowns or simultaneous operational and macro shocks. Intended to highlight extreme risk bounds rather than normal expectations.',
  sentiment_score:
    'Sentiment Score (-1.0 to +1.0): Normalized average polarity across analysed news articles. Values above +0.15 tilt bullish, below -0.15 tilt bearish, and near 0.00 reflect neutral or offsetting positive/negative coverage.',
  market_cap:
    'Market Capitalization: Total share-market value of all outstanding shares (Current Price × Share Count), indicating company scale and institutional liquidity.',
  beta:
    'Beta: Statistical sensitivity of stock returns compared to the broader market index (= 1.00). Above 1.00 indicates larger price swings than the market; below 1.00 indicates steadier, more defensive movement.',
  factual_data:
    'Factual Data: Direct market prices, company profiles, financial statements, and news items retrieved from data providers and publishers. Displayed as Unavailable—never fabricated as zero—when missing.',
  calculated_metrics:
    'Calculated Metrics: Ratios, moving averages, RSI, MACD, volatility, drawdowns, and scenarios computed mathematically by FinCrew specialist agents. Marked Not Applicable when accounting rules make a metric unsuitable for the sector.',
  ai_interpretation:
    'AI Interpretation: Qualitative synthesis generated by the configured LLM strictly from verified factual data and calculated metrics. Assists understanding and never replaces factual figures or independent judgment.',
};

function MetricHelpTip({
  topic,
  align = 'center',
  onDark = false,
  valueLabel = null,
  category = null,
}) {
  const tip = METRIC_HELP[topic];
  const [open, setOpen] = useState(false);
  const containerRef = useRef(null);

  useEffect(() => {
    if (!open) return undefined;
    const handleOutside = (e) => {
      if (containerRef.current && !containerRef.current.contains(e.target)) {
        setOpen(false);
      }
    };
    const handleEsc = (e) => {
      if (e.key === 'Escape') setOpen(false);
    };
    document.addEventListener('mousedown', handleOutside);
    document.addEventListener('touchstart', handleOutside);
    document.addEventListener('keydown', handleEsc);
    return () => {
      document.removeEventListener('mousedown', handleOutside);
      document.removeEventListener('touchstart', handleOutside);
      document.removeEventListener('keydown', handleEsc);
    };
  }, [open]);

  if (!tip) return null;

  const posClass =
    align === 'left'
      ? 'left-0'
      : align === 'right'
      ? 'right-0'
      : 'left-1/2 -translate-x-1/2';

  return (
    <span
      ref={containerRef}
      onMouseEnter={() => setOpen(true)}
      onMouseLeave={() => setOpen(false)}
      className="relative inline-flex items-center ml-1 align-middle shrink-0"
    >
      <button
        type="button"
        aria-label={tip}
        aria-expanded={open}
        onClick={(e) => {
          e.preventDefault();
          e.stopPropagation();
          setOpen((prev) => !prev);
        }}
        className={`w-3.5 h-3.5 rounded-full inline-flex items-center justify-center transition focus:outline-none focus:ring-2 focus:ring-[#C5F500] cursor-pointer ${
          open
            ? 'bg-[#C5F500] text-[#111318]'
            : onDark
            ? 'bg-white/15 hover:bg-[#C5F500] text-gray-200 hover:text-[#111318]'
            : 'bg-gray-200/80 hover:bg-[#C5F500] text-gray-600 hover:text-[#111318]'
        }`}
      >
        <Info className="w-2.5 h-2.5" />
      </button>
      {open && (
        <span
          role="tooltip"
          className={`absolute bottom-full ${posClass} mb-2 w-72 max-w-[calc(100vw-2.5rem)] p-3 rounded-xl bg-[#17191F] text-white text-[11px] font-normal normal-case leading-snug shadow-xl border border-white/10 z-40 text-left space-y-1.5`}
        >
          {(valueLabel || category) && (
            <span className="flex items-center justify-between gap-2 border-b border-white/10 pb-1">
              {valueLabel && <span className="font-black text-[#C5F500]">{valueLabel}</span>}
              {category && (
                <span className="px-1.5 py-0.5 rounded bg-white/10 text-[9px] font-bold uppercase text-gray-200">
                  {category}
                </span>
              )}
            </span>
          )}
          <span className="block">{tip}</span>
        </span>
      )}
    </span>
  );
}

function NewsArticleRow({ art }) {
  const [expanded, setExpanded] = useState(false);
  const sentRaw = (art.sentiment || 'NEUTRAL').toUpperCase();
  const sentDisplay =
    sentRaw === 'BULLISH' || sentRaw === 'POSITIVE'
      ? 'POSITIVE'
      : sentRaw === 'BEARISH' || sentRaw === 'NEGATIVE'
      ? 'NEGATIVE'
      : 'NEUTRAL';
  const badgeStyle =
    sentDisplay === 'POSITIVE'
      ? 'bg-[#E8F8EA] text-[#1E7E34] border-[#C3E6CB]'
      : sentDisplay === 'NEGATIVE'
      ? 'bg-rose-50 text-rose-700 border-rose-200'
      : 'bg-gray-100 text-gray-600 border-gray-200';
  const pubDateOnly = art.published_at ? String(art.published_at).slice(0, 10) : null;
  const pubTimeFull = art.published_at ? String(art.published_at).slice(0, 19).replace('T', ' ') : null;
  const rawSummary = art.summary || 'Short summary was not provided by the publisher.';
  const isLongSummary = rawSummary.length > 220;
  const href = art.url || art.link;

  return (
    <article className="p-4 rounded-2xl bg-gray-50/75 border border-gray-100 hover:border-gray-200 transition space-y-2">
      <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-2">
        <div className="space-y-1.5 min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className={`px-2 py-0.5 rounded-full text-[10px] font-black border shrink-0 ${badgeStyle}`}>
              {sentDisplay}
            </span>
            {art.source_type && (
              <span className="px-2 py-0.5 rounded-full text-[10px] font-black bg-indigo-50 text-indigo-700 border border-indigo-200">
                {String(art.source_type).replace(/_/g, ' ')}
              </span>
            )}
            {art.event_category && art.event_category !== 'GENERAL' && (
              <span className="px-2 py-0.5 rounded-full text-[10px] font-black bg-blue-50 text-blue-700 border border-blue-200">
                {String(art.event_category).replace(/_/g, ' ')}
              </span>
            )}
            <span className="text-[11px] font-semibold text-gray-500 inline-flex items-center gap-1.5">
              <span>{art.publisher || 'Unavailable'}</span>
              <span className="text-gray-300">•</span>
              <span
                className="inline-flex items-center gap-1"
                title={pubTimeFull ? `${pubTimeFull} UTC` : 'Publication timestamp unavailable'}
              >
                <Clock className="w-3 h-3 text-gray-400" />
                {pubTimeFull ? `${pubTimeFull} UTC` : pubDateOnly || 'No date'}
              </span>
            </span>
          </div>

          <h5 className="text-xs sm:text-sm font-black text-[#111318] leading-snug break-words">
            {art.title || 'Untitled Financial Article'}
          </h5>
        </div>

        {href ? (
          <a
            href={href}
            target="_blank"
            rel="noopener noreferrer"
            className="self-start px-3.5 py-1.5 rounded-full bg-white border border-gray-200 hover:border-[#111318] text-xs font-black text-[#111318] hover:text-emerald-700 inline-flex items-center gap-1.5 transition shrink-0"
          >
            <span>Source</span>
            <ExternalLink className="w-3 h-3" />
          </a>
        ) : (
          <span className="text-[11px] text-gray-400 italic shrink-0">URL unavailable</span>
        )}
      </div>

      <p className={`text-xs text-gray-700 leading-relaxed ${!expanded && isLongSummary ? 'line-clamp-2' : ''}`}>
        {rawSummary}
      </p>

      {isLongSummary && (
        <button
          type="button"
          onClick={() => setExpanded((prev) => !prev)}
          className="text-xs font-black text-emerald-700 hover:text-[#111318] underline underline-offset-2 cursor-pointer transition"
        >
          {expanded ? 'Read Less' : 'Read More'}
        </button>
      )}
    </article>
  );
}

function formatSupportingMetric(key, val, ticker = '', explicitCurrency = null) {
  if (val === null || val === undefined || val === '') return 'Unavailable';
  const { symbol, currency } = getStockCurrency(ticker, explicitCurrency);

  if (typeof val === 'number') {
    if (
      [
        'free_cash_flow',
        'total_cash',
        'total_debt',
        'net_debt',
        'market_cap',
        'total_revenue',
        'ebitda',
        'net_income',
      ].includes(key)
    ) {
      return formatLargeMoney(val, ticker, explicitCurrency);
    }
    if (
      [
        'profit_margins',
        'operating_margins',
        'gross_margins',
        'return_on_equity',
        'revenue_growth',
        'earnings_growth',
      ].includes(key)
    ) {
      return `${(val * 100).toFixed(1)}%`;
    }
    if (['yoy_revenue_change_pct', 'yoy_earnings_change_pct'].includes(key)) {
      return `${val >= 0 ? '+' : ''}${val.toFixed(1)}%`;
    }
    if (key === 'dividend_yield') {
      const pct = val < 0.2 ? (val * 100).toFixed(2) : val.toFixed(2);
      return `${pct}%`;
    }
    if (key === 'debt_to_equity') {
      return `${val.toFixed(2)}%`;
    }
    if (['annualized_volatility_pct', 'max_drawdown_pct'].includes(key)) {
      return `${val.toFixed(2)}%`;
    }
    if (['pe_ratio', 'forward_pe', 'price_to_book', 'enterprise_to_ebitda', 'current_ratio'].includes(key)) {
      return `${val.toFixed(2)}x`;
    }
    if (
      [
        'current_price',
        'support_level',
        'resistance_level',
        'sma_50',
        'sma_200',
        'ema_12',
        'ema_20',
        'ema_26',
        'ema_50',
      ].includes(key)
    ) {
      return `${symbol}${val.toFixed(2)} ${currency}`;
    }
    if (['price_change_30d_pct', 'price_change_90d_pct'].includes(key)) {
      return `${val >= 0 ? '+' : ''}${val.toFixed(2)}%`;
    }
    if (key === 'volume') {
      if (val >= 1e9) return `${(val / 1e9).toFixed(2)}B`;
      if (val >= 1e6) return `${(val / 1e6).toFixed(2)}M`;
      if (val >= 1e3) return `${(val / 1e3).toFixed(1)}K`;
      return val.toLocaleString();
    }
    return Number.isInteger(val) ? val.toLocaleString() : val.toFixed(2);
  }
  return String(val);
}

function parseExecutiveSummary(summary) {
  if (!summary) return { numberedPoints: [], thesis: null, otherText: null };
  const lines = summary.split(/\n\n+/).map((l) => l.trim()).filter(Boolean);

  const numberedPoints = [];
  let thesis = null;
  const remaining = [];

  for (const line of lines) {
    if (
      line.startsWith('FinCrew Investment Committee Consensus') ||
      line.startsWith('Consensus Rating:')
    ) {
      continue;
    }
    const match = line.match(/^(\d+)\.\s*([^:]+):\s*(.*)$/s);
    if (match) {
      numberedPoints.push({
        number: match[1],
        title: match[2].trim(),
        content: match[3].trim(),
      });
      continue;
    }
    if (line.toLowerCase().startsWith('investment thesis:')) {
      thesis = line.replace(/^investment thesis:\s*/i, '').trim();
      continue;
    }
    remaining.push(line);
  }

  return {
    numberedPoints,
    thesis,
    otherText: remaining.length > 0 ? remaining.join('\n\n') : null,
  };
}

function normalizeSpecialistTitle(rawTitle) {
  const lower = String(rawTitle || '').toLowerCase();
  if (lower.includes('market profile') || lower.includes('market research')) return 'Market Research Agent';
  if (lower.includes('fundamental') || lower.includes('financial')) return 'Financial Analysis Agent';
  if (lower.includes('technical')) return 'Technical Analysis Agent';
  if (lower.includes('sentiment')) return 'Sentiment Analysis Agent';
  if (lower.includes('risk')) return 'Risk Analysis Agent';
  if (lower.includes('supervisor') || lower.includes('conflict') || lower.includes('limitation')) {
    return 'Supervisor Conflict & Limitations Review';
  }
  return rawTitle;
}

function SectionCard({ tag, title = null, subtitle = null, badges = null, rightAction = null, children }) {
  const headingPrimary = tag || title;
  const headingBeside = tag && title ? title : null;

  return (
    <section className="w-full rounded-[22px] bg-white border border-gray-100 shadow-[0_3px_16px_rgba(0,0,0,0.03)] p-4 sm:p-5 space-y-3.5 animate-fadeIn">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2.5 pb-3 border-b border-gray-100">
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-baseline gap-x-2.5 gap-y-1">
            <span className="inline-flex items-center gap-2">
              <span className="w-1 h-4 rounded-full bg-[#9bd946] shrink-0 self-center" aria-hidden="true" />
              <h3 className="text-sm sm:text-base font-black text-[#111318] tracking-tight uppercase">
                {headingPrimary}
              </h3>
            </span>
            {headingBeside && (
              <>
                <span className="text-gray-300 font-light hidden sm:inline" aria-hidden="true">|</span>
                <span className="text-xs sm:text-[13px] font-normal text-gray-500 leading-snug">
                  {headingBeside}
                </span>
              </>
            )}
          </div>
          {subtitle && (
            <p className="text-[11px] text-gray-500 font-normal mt-1">{subtitle}</p>
          )}
        </div>

        {(badges || rightAction) && (
          <div className="flex flex-wrap items-center gap-2 shrink-0">
            {badges}
            {rightAction}
          </div>
        )}
      </div>

      <div className="space-y-3.5">{children}</div>
    </section>
  );
}

function CollapsiblePanel({ title, badge = null, defaultOpen = false, children }) {
  const [open, setOpen] = useState(defaultOpen);
  return (
    <div className="rounded-2xl border border-gray-200/80 bg-gray-50/60 overflow-hidden">
      <button
        type="button"
        onClick={() => setOpen((prev) => !prev)}
        aria-expanded={open}
        className="w-full px-4 sm:px-5 py-3 flex items-center justify-between gap-3 text-left hover:bg-gray-100/70 transition cursor-pointer"
      >
        <div className="flex items-center gap-2 min-w-0">
          <span className="text-xs font-black text-[#111318] tracking-tight">{title}</span>
          {badge != null && (
            <span className="px-2 py-0.5 rounded-full bg-white border border-gray-200 text-[10px] font-black text-gray-600 shrink-0">
              {badge}
            </span>
          )}
        </div>
        <span className="inline-flex items-center gap-2 pr-0.5 text-[11px] font-bold text-gray-500 shrink-0">
          <span>{open ? 'Hide' : 'Expand'}</span>
          {open ? <ChevronUp className="w-3.5 h-3.5 shrink-0" /> : <ChevronDown className="w-3.5 h-3.5 shrink-0" />}
        </span>
      </button>
      {open && (
        <div className="px-4 sm:px-5 pb-4 pt-2.5 border-t border-gray-200/70 space-y-3 bg-white/60">
          {children}
        </div>
      )}
    </div>
  );
}

export default function ReportView({ sessionId, onBack }) {
  const [report, setReport] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  // null = default Company Overview landing view;
  // or one of the 5 specialist agents: 'market' | 'financials' | 'technical' | 'sentiment' | 'risk'
  const [selectedAgent, setSelectedAgent] = useState(null);

  const [showExportModal, setShowExportModal] = useState(false);
  const [watchlistItem, setWatchlistItem] = useState(null);
  const [togglingWatchlist, setTogglingWatchlist] = useState(false);
  const [generatingAi, setGeneratingAi] = useState(false);
  const [aiActionError, setAiActionError] = useState(null);
  const [showReportGuide, setShowReportGuide] = useState(false);
  const [descExpanded, setDescExpanded] = useState(false);
  const [sentimentHeadlinesExpanded, setSentimentHeadlinesExpanded] = useState(false);
  const [sourcesExpanded, setSourcesExpanded] = useState(false);

  useEffect(() => {
    setSelectedAgent(null);
    setDescExpanded(false);
    setSentimentHeadlinesExpanded(false);
    setSourcesExpanded(false);
    loadReportData();
  }, [sessionId]);

  const loadReportData = async () => {
    setLoading(true);
    setError(null);
    try {
      let targetId = sessionId;
      if (!targetId) {
        const sessionsData = await api.listSessions(10, 0);
        const completed = (sessionsData.sessions || []).find((s) => s.status === 'COMPLETED');
        if (completed) {
          targetId = completed.id;
        } else {
          throw new Error('No completed research reports found in your workspace.');
        }
      }

      const [data, wlData] = await Promise.all([
        api.getReport(targetId),
        api.getWatchlist().catch(() => ({ items: [] })),
      ]);
      setReport(data);
      const wlItems = Array.isArray(wlData) ? wlData : wlData?.items || [];
      const foundWl = wlItems.find(
        (item) => item.ticker?.toUpperCase() === data?.ticker?.toUpperCase()
      );
      setWatchlistItem(foundWl || null);
    } catch (err) {
      setError(err.message || 'Failed to load research report.');
    } finally {
      setLoading(false);
    }
  };

  const handleToggleWatchlist = async () => {
    if (!report || togglingWatchlist) return;
    setTogglingWatchlist(true);
    try {
      if (watchlistItem) {
        await api.removeFromWatchlist(watchlistItem.id);
        setWatchlistItem(null);
      } else {
        const market = report.ticker?.endsWith('.NS') || report.ticker?.endsWith('.BO') ? 'IN' : 'US';
        const created = await api.addToWatchlist(report.ticker, report.company_name, market);
        setWatchlistItem(created);
      }
    } catch (err) {
      console.error('Watchlist toggle failed:', err);
    } finally {
      setTogglingWatchlist(false);
    }
  };

  const handleGenerateAiReport = async (regenerate = false) => {
    if (!report || generatingAi) return;
    setGeneratingAi(true);
    setAiActionError(null);
    try {
      const updated = await api.generateAiReport(report.session_id, regenerate);
      setReport(updated);
    } catch (err) {
      setAiActionError(err.message || 'Failed to generate AI research interpretation.');
    } finally {
      setGeneratingAi(false);
    }
  };

  // Extract structured specialist outputs & deduplicated supporting sources
  const fundamental = report?.fundamental_data || {};
  const sup = fundamental.supporting_data || {};
  const marketResearch = fundamental.market_research || {};
  const mrSup = marketResearch.supporting_data || {};
  const technical = report?.technical_data || {};
  const technicalSup = technical.supporting_data || {};
  const sentiment = report?.sentiment_data || {};
  const risk = report?.risk_data || {};
  const supervisor = report?.supervisor_data || {};
  const detectedConflicts = supervisor.detected_conflicts || risk.conflicting_findings || [];

  const aiReport = report?.ai_report_data || {};
  const aiSections = aiReport.report_sections || {};
  const aiStatus = aiReport.ai_status || 'UNAVAILABLE';
  const aiError = aiReport.ai_error || null;
  const secA = aiSections.A_company_overview || {};
  const secB = aiSections.B_fundamental_analysis || {};
  const secC = aiSections.C_technical_analysis || {};
  const secD = aiSections.D_news_and_sentiment || {};
  const secE = aiSections.E_risk_assessment || {};
  const secF = aiSections.F_conflicting_findings || {};
  const secG = aiSections.G_final_ai_interpretation || {};
  const finalAi =
    secG.ai_interpretation && typeof secG.ai_interpretation === 'object'
      ? secG.ai_interpretation
      : null;

  const articles = sentiment.articles || sentiment.supporting_data?.articles || [];

  const deduplicatedSources = useMemo(() => {
    const merged = [
      ...(Array.isArray(aiReport.supporting_sources) ? aiReport.supporting_sources : []),
      ...(Array.isArray(articles) ? articles : []),
    ];
    const seen = new Set();
    const out = [];
    for (const item of merged) {
      if (!item || typeof item !== 'object') continue;
      const key = String(item.url || item.link || item.title || '').trim().toLowerCase();
      if (!key || seen.has(key)) continue;
      seen.add(key);
      out.push(item);
    }
    return out;
  }, [aiReport.supporting_sources, articles]);

  const dataLimitations = useMemo(() => {
    const raw = aiReport.data_limitations_and_uncertainty || risk.data_limitations || [];
    const seen = new Set();
    const normalizedKeys = new Set();
    const out = [];
    for (const item of raw) {
      const txt = String(item || '').trim();
      if (!txt || seen.has(txt)) continue;
      const lower = txt.toLowerCase();
      if (lower.startsWith('missing market metrics:')) {
        const suffix = lower.replace('missing market metrics:', '').trim();
        if (normalizedKeys.has(`missing:${suffix}`)) continue;
      }
      if (lower.startsWith('missing financial/provider fields:')) {
        const suffix = lower.replace('missing financial/provider fields:', '').trim();
        normalizedKeys.add(`missing:${suffix}`);
      }
      seen.add(txt);
      out.push(txt);
    }
    return out;
  }, [aiReport.data_limitations_and_uncertainty, risk.data_limitations]);

  if (loading) {
    return (
      <div className="space-y-6 animate-fadeIn py-8">
        <div className="h-6 w-48 bg-gray-200/80 rounded-xl animate-pulse" />
        <div className="h-44 bg-white rounded-[28px] border border-gray-100 animate-pulse shadow-sm" />
        <div className="h-14 bg-white rounded-full border border-gray-100 animate-pulse" />
        <div className="h-96 bg-white rounded-[28px] border border-gray-100 animate-pulse" />
      </div>
    );
  }

  if (error || !report) {
    return (
      <div className="p-12 max-w-xl mx-auto text-center space-y-4 rounded-[28px] bg-white border border-gray-100 shadow-[0_4px_24px_rgba(0,0,0,0.03)] my-8">
        <div className="w-14 h-14 rounded-2xl bg-rose-50 border border-rose-100 text-rose-600 mx-auto flex items-center justify-center">
          <AlertTriangle className="w-7 h-7" />
        </div>
        <h3 className="text-lg font-black text-[#111318]">Report Unavailable</h3>
        <p className="text-xs text-gray-500 leading-relaxed">
          {error || 'Could not find the requested research report.'}
        </p>
        <button
          onClick={onBack}
          className="px-5 py-2.5 rounded-full bg-[#17191F] hover:bg-black text-white text-xs font-black inline-flex items-center gap-2 cursor-pointer transition shadow-xs"
        >
          <ArrowLeft className="w-4 h-4" />
          <span>Return to Dashboard</span>
        </button>
      </div>
    );
  }

  const currentPrice = report.current_price;
  const targetPrice = report.target_price;
  const confidencePct = Math.round((report.confidence_score || 0) * 100);
  let impliedUpside = null;
  if (currentPrice && targetPrice && currentPrice > 0) {
    impliedUpside = Math.round(((targetPrice - currentPrice) / currentPrice) * 1000) / 10;
  }

  const rec = report.recommendation || 'HOLD';
  const isStrongBuy = rec === 'STRONG_BUY';
  const isBuy = rec === 'BUY' || isStrongBuy;
  const isSell = rec === 'SELL' || rec === 'STRONG_SELL';

  const explicitCurrency = mrSup.currency || marketResearch.currency || null;
  const { symbol: currSymbol, currency: currCode } = getStockCurrency(report.ticker, explicitCurrency);

  const finSectorStr = String(marketResearch.sector || '').toLowerCase();
  const finIndustryStr = String(marketResearch.industry || '').toLowerCase();
  const isFinancialInstitution = Boolean(
    sup.is_financial_institution ||
      finSectorStr.includes('financial') ||
      ['bank', 'insurance', 'credit', 'capital markets'].some((tok) => finIndustryStr.includes(tok))
  );

  const summaryData = parseExecutiveSummary(report.executive_summary);

  const formatMetricValue = (m) => {
    let rawVal = sup[m.key];
    let displayKey = m.key;
    if (m.key === 'net_income' && rawVal === undefined) {
      rawVal = sup.historical_comparison?.[0]?.net_income;
    } else if (m.key === 'net_debt' && rawVal == null && sup.total_debt != null && sup.total_cash != null) {
      rawVal = sup.total_debt - sup.total_cash;
    } else if (m.key === 'revenue_growth' && rawVal == null && sup.yoy_revenue_change_pct != null) {
      rawVal = sup.yoy_revenue_change_pct;
      displayKey = 'yoy_revenue_change_pct';
    } else if (m.key === 'earnings_growth' && rawVal == null && sup.yoy_earnings_change_pct != null) {
      rawVal = sup.yoy_earnings_change_pct;
      displayKey = 'yoy_earnings_change_pct';
    }

    if (
      isFinancialInstitution &&
      m.bankNa &&
      (rawVal === null || rawVal === undefined || (m.key === 'gross_margins' && Number(rawVal) === 0))
    ) {
      return 'Not Applicable';
    }
    if (m.key === 'gross_margins' && rawVal !== null && rawVal !== undefined && Number(rawVal) === 0) {
      return 'Unavailable';
    }
    return formatSupportingMetric(displayKey, rawVal, report.ticker, explicitCurrency);
  };

  const primaryFinancialMetrics = [
    { label: 'Trailing P/E', key: 'pe_ratio', help: 'pe_ratio', align: 'left' },
    { label: 'Forward P/E', key: 'forward_pe', help: 'forward_pe' },
    { label: 'P/B Ratio', key: 'price_to_book', help: 'price_to_book' },
    { label: 'ROE', key: 'return_on_equity', help: 'roe' },
    { label: 'Total Revenue', key: 'total_revenue' },
    { label: 'Net Income', key: 'net_income' },
    { label: 'Revenue Growth', key: 'revenue_growth', help: 'revenue_growth' },
    { label: 'Net Profit Margin', key: 'profit_margins', help: 'profit_margins' },
    { label: 'Free Cash Flow', key: 'free_cash_flow', help: 'free_cash_flow' },
    { label: 'Debt-to-Equity', key: 'debt_to_equity', help: 'debt_to_equity', align: 'right' },
  ];

  const secondaryFinancialMetrics = [
    { label: 'Earnings Growth', key: 'earnings_growth', align: 'left' },
    { label: 'Operating Margin', key: 'operating_margins' },
    { label: 'Gross Margin', key: 'gross_margins', bankNa: true },
    { label: 'EBITDA', key: 'ebitda', bankNa: true },
    { label: 'Total Cash', key: 'total_cash' },
    { label: 'Total Debt', key: 'total_debt' },
    { label: 'Net Debt', key: 'net_debt' },
    { label: 'Current Ratio', key: 'current_ratio', bankNa: true },
    { label: 'Dividend Yield', key: 'dividend_yield', align: 'right' },
  ];

  const ohlcvList = Array.isArray(technicalSup.ohlcv_history) ? technicalSup.ohlcv_history : [];
  const latestBar = ohlcvList.length > 0 ? ohlcvList[ohlcvList.length - 1] : null;
  const prevBar = ohlcvList.length > 1 ? ohlcvList[ohlcvList.length - 2] : null;
  const dailyChangeVal =
    latestBar?.close != null && prevBar?.close != null && Number(prevBar.close) > 0
      ? Number(latestBar.close) - Number(prevBar.close)
      : null;
  const dailyChangePct =
    dailyChangeVal !== null && Number(prevBar.close) > 0
      ? (dailyChangeVal / Number(prevBar.close)) * 100
      : null;

  const latestVolume = mrSup.volume ?? latestBar?.volume ?? null;
  const marketCapVal = mrSup.market_cap ?? sup.market_cap ?? null;
  const marketWebsite =
    typeof mrSup.website === 'string' && /^https?:\/\//i.test(mrSup.website)
      ? mrSup.website
      : null;

  const coreBusinessFinding = (Array.isArray(marketResearch.key_findings) ? marketResearch.key_findings : []).find((f) =>
    String(f).startsWith('Core Business:')
  );
  const companyDescription =
    secA.factual_data?.business_summary ||
    (coreBusinessFinding ? String(coreBusinessFinding).replace(/^Core Business:\s*/i, '').trim() : null) ||
    marketResearch.analysis ||
    null;
  const marketFocusedFindings = (Array.isArray(marketResearch.key_findings) ? marketResearch.key_findings : []).filter(
    (f) => !String(f).startsWith('Core Business:')
  );

  const marketLabel = secA.factual_data?.market || (report.ticker?.endsWith('.NS') || report.ticker?.endsWith('.BO') ? 'IN' : 'US');
  const exchangeLabel =
    secA.factual_data?.exchange ||
    (report.ticker?.endsWith('.NS') ? 'NSE' : report.ticker?.endsWith('.BO') ? 'BSE' : 'US Equity');

  const peersList = Array.isArray(sup.peer_comparison?.peers) ? sup.peer_comparison.peers : [];
  const targetIncludedInPeers = peersList.some(
    (p) => String(p.ticker || '').toUpperCase() === String(report.ticker || '').toUpperCase()
  );
  const peerRowsWithSubject =
    peersList.length > 0 && !targetIncludedInPeers
      ? [
          {
            ticker: report.ticker,
            company_name: report.company_name,
            pe_ratio: sup.pe_ratio ?? null,
            price_to_book: sup.price_to_book ?? null,
            roe: sup.return_on_equity ?? null,
            isSubject: true,
          },
          ...peersList,
        ]
      : peersList.map((p) => ({
          ...p,
          isSubject: String(p.ticker || '').toUpperCase() === String(report.ticker || '').toUpperCase(),
        }));
  const hasHistoricalComparison =
    Array.isArray(sup.historical_comparison) && sup.historical_comparison.length > 0;

  // Sentiment counts & corporate events
  const sentPositiveCount =
    articles.length > 0
      ? articles.filter((a) => ['BULLISH', 'POSITIVE'].includes(String(a.sentiment || '').toUpperCase())).length
      : Number(sentiment.supporting_data?.positive_count ?? sentiment.supporting_data?.positive_headlines_count ?? 0);
  const sentNegativeCount =
    articles.length > 0
      ? articles.filter((a) => ['BEARISH', 'NEGATIVE'].includes(String(a.sentiment || '').toUpperCase())).length
      : Number(sentiment.supporting_data?.negative_count ?? sentiment.supporting_data?.negative_headlines_count ?? 0);
  const sentNeutralCount =
    articles.length > 0
      ? Math.max(0, articles.length - sentPositiveCount - sentNegativeCount)
      : 0;
  const eventArticles = articles.filter(
    (a) =>
      a.source_type === 'OFFICIAL_ANNOUNCEMENT' ||
      ['EARNINGS', 'M_AND_A', 'PRODUCT_LAUNCH', 'REGULATORY'].includes(String(a.event_category || '').toUpperCase())
  );
  const rawEarningsDate = sentiment.supporting_data?.earnings_calendar?.['Earnings Date'];
  const upcomingEarningsLabel =
    Array.isArray(rawEarningsDate) && rawEarningsDate.length > 0
      ? String(rawEarningsDate[0])
      : rawEarningsDate
      ? String(rawEarningsDate)
      : null;

  // Main Agent Navigation: strictly the 5 AI Specialist Agents
  const agentTabs = [
    { id: 'market', label: 'Market', icon: Globe },
    { id: 'financials', label: 'Financials', icon: BarChart3 },
    { id: 'technical', label: 'Technical', icon: TrendingUp },
    { id: 'sentiment', label: 'Sentiment', icon: MessageSquare },
    { id: 'risk', label: 'Risk', icon: Shield },
  ];

  const activeCrossSignal = (
    technical.detected_conditions ||
    technicalSup.detected_conditions ||
    []
  ).find((c) => /golden cross|death cross/i.test(String(c)));

  const visibleSources = sourcesExpanded
    ? deduplicatedSources
    : deduplicatedSources.slice(0, 4);

  // Deterministic plain-English interpretive helpers computed strictly from stored data
  const liquidityNote =
    latestVolume == null
      ? 'Daily share volume was not reported.'
      : Number(latestVolume) >= 5_000_000
      ? `High institutional turnover (${formatSupportingMetric('volume', latestVolume, report.ticker, explicitCurrency)} shares) supports tight trade execution.`
      : Number(latestVolume) >= 500_000
      ? `Active market liquidity (${formatSupportingMetric('volume', latestVolume, report.ticker, explicitCurrency)} shares) provides steady daily trading depth.`
      : `Moderate/thinner volume (${formatSupportingMetric('volume', latestVolume, report.ticker, explicitCurrency)} shares); monitor spreads on larger orders.`;

  const returnComparisonNote =
    technicalSup.price_change_30d_pct != null && technicalSup.price_change_90d_pct != null
      ? technicalSup.price_change_30d_pct > technicalSup.price_change_90d_pct
        ? `Short-term 30D (${technicalSup.price_change_30d_pct >= 0 ? '+' : ''}${technicalSup.price_change_30d_pct.toFixed(1)}%) outpaces the 90D trend (${technicalSup.price_change_90d_pct >= 0 ? '+' : ''}${technicalSup.price_change_90d_pct.toFixed(1)}%).`
        : `30D momentum (${technicalSup.price_change_30d_pct >= 0 ? '+' : ''}${technicalSup.price_change_30d_pct.toFixed(1)}%) trails the 90D pace (${technicalSup.price_change_90d_pct >= 0 ? '+' : ''}${technicalSup.price_change_90d_pct.toFixed(1)}%).`
      : 'Full 30D vs 90D comparison unavailable for the current history window.';

  const betaPlainNote =
    mrSup.beta == null
      ? 'Beta sensitivity was unavailable from the market feed.'
      : Number(mrSup.beta) > 1.1
      ? `Beta ${Number(mrSup.beta).toFixed(2)}: Historically swings wider than the broader benchmark index.`
      : Number(mrSup.beta) < 0.85
      ? `Beta ${Number(mrSup.beta).toFixed(2)}: Historically calmer and less volatile than the broader market.`
      : `Beta ${Number(mrSup.beta).toFixed(2)}: Historically moves roughly in line with the broader market index.`;

  const capTierNote = marketResearch.market_cap_category
    ? `${marketResearch.market_cap_category} scale within ${marketResearch.sector || 'Equities'}.`
    : 'Market-cap classification unavailable.';

  const peValFmt = formatMetricValue({ key: 'pe_ratio' });
  const fwdPeValFmt = formatMetricValue({ key: 'forward_pe' });
  const pbValFmt = formatMetricValue({ key: 'price_to_book' });
  const roeValFmt = formatMetricValue({ key: 'return_on_equity' });
  const marginValFmt = formatMetricValue({ key: 'profit_margins' });
  const revGrowthValFmt = formatMetricValue({ key: 'revenue_growth' });
  const fcfValFmt = formatMetricValue({ key: 'free_cash_flow', bankNa: true });
  const deValFmt = formatMetricValue({ key: 'debt_to_equity' });

  const financialExplanationCards = [
    {
      name: 'Trailing P/E',
      value: peValFmt,
      meaning:
        sup.pe_ratio != null
          ? `Investors currently pay ${currSymbol}${Number(sup.pe_ratio).toFixed(2)} for every ${currSymbol}1 of the company's past 12-month earnings.`
          : 'No positive trailing price-to-earnings ratio was reported by the data provider.',
      whyMatters: 'Helps assess how expensive the stock is relative to realized annual profits.',
      howToRead:
        sup.pe_ratio != null
          ? isFinancialInstitution
            ? 'Compare against peer banks and historical multiples rather than non-financial growth benchmarks.'
            : 'Compare against direct sector peers; a higher multiple can reflect stronger expected growth rather than automatic overvaluation.'
          : 'Check Forward P/E, P/B, and cash-flow trends when trailing earnings are negative or unavailable.',
    },
    {
      name: 'Forward P/E',
      value: fwdPeValFmt,
      meaning:
        sup.forward_pe != null
          ? `Current share price equals ${Number(sup.forward_pe).toFixed(2)}x analyst consensus earnings estimates for the next 12 months.`
          : 'Consensus next-12-month forward earnings estimates were not reported for this ticker.',
      whyMatters: 'Reflects market expectations for upcoming profitability rather than past results alone.',
      howToRead:
        sup.forward_pe != null && sup.pe_ratio != null
          ? Number(sup.forward_pe) < Number(sup.pe_ratio)
            ? `At ${fwdPeValFmt} (below Trailing ${peValFmt}), consensus expects earnings growth over the coming year.`
            : `At ${fwdPeValFmt} (above Trailing ${peValFmt}), consensus prices in softer near-term earnings.`
          : 'Compare expected forward multiples against peer averages once analyst estimates are published.',
    },
    {
      name: 'P/B Ratio',
      value: pbValFmt,
      meaning:
        sup.price_to_book != null
          ? `Market shares trade at ${Number(sup.price_to_book).toFixed(2)}x the company's accounting net asset (book) value per share.`
          : 'Accounting book-value ratio was unavailable from the provider feed.',
      whyMatters: isFinancialInstitution
        ? 'Primary valuation anchor for banks because loans and deposits rest directly on equity book capital.'
        : 'Shows how much premium investors pay above net balance-sheet equity.',
      howToRead:
        sup.price_to_book != null
          ? 'Evaluated alongside ROE—banks and franchises generating higher ROE typically sustain higher P/B multiples.'
          : 'Rely on P/E and historical revenue/profit growth where book equity data is unavailable.',
    },
    {
      name: 'ROE',
      value: roeValFmt,
      meaning:
        sup.return_on_equity != null
          ? `Generates ${(Number(sup.return_on_equity) * 100).toFixed(1)}% annual net profit on each ${currSymbol}100 of shareholders' equity.`
          : 'Return on equity was unavailable due to missing trailing profit or book equity figures.',
      whyMatters: 'Measures how efficiently management converts shareholder capital into net earnings.',
      howToRead:
        sup.return_on_equity != null
          ? Number(sup.return_on_equity) >= 0.15
            ? `${roeValFmt} indicates healthy capital efficiency; verify debt levels to confirm returns are operationally driven.`
            : `${roeValFmt} indicates moderate capital return; benchmark against direct sector peers.`
          : 'Review Net Profit Margin and multi-year Net Income trends in the statements table.',
    },
    {
      name: 'Net Profit Margin',
      value: marginValFmt,
      meaning:
        sup.profit_margins != null
          ? `Company retains ${(Number(sup.profit_margins) * 100).toFixed(1)}% of total revenue as net bottom-line profit.`
          : 'Net profit margin percentage was unavailable in the reported financial feed.',
      whyMatters: 'Indicates pricing power, cost discipline, and cushion against revenue slowdowns.',
      howToRead: isFinancialInstitution
        ? 'For financial institutions, net margin reflects credit costs, fee mix, and funding spread efficiency.'
        : 'Higher and steadier net margins versus peers typically signal stronger competitive positioning.',
    },
    {
      name: 'Revenue Growth',
      value: revGrowthValFmt,
      meaning:
        sup.revenue_growth != null || sup.yoy_revenue_change_pct != null
          ? `Top-line revenue changed by ${revGrowthValFmt} year-over-year in the latest reported period.`
          : 'Year-over-year revenue growth rate was not reported by the provider.',
      whyMatters: 'Tracks whether customer demand and business volume are expanding or slowing.',
      howToRead:
        revGrowthValFmt !== 'Unavailable'
          ? 'Cross-check top-line growth against Net Income in Historical Statements to ensure growth translates into profits.'
          : 'Inspect multi-year Revenue figures in the Historical Financial Statements table.',
    },
    {
      name: 'Free Cash Flow',
      value: fcfValFmt,
      meaning:
        fcfValFmt === 'Not Applicable'
          ? 'Standard industrial Free Cash Flow (Operating Cash Flow minus Capex) is Not Applicable to banking balance sheets.'
          : sup.free_cash_flow != null
          ? `Cash remaining from operations after capital expenditures totals ${fcfValFmt}.`
          : 'Free cash flow figures were unavailable in the current statement feed.',
      whyMatters: 'Measures self-funding cash available for dividends, share buybacks, or debt reduction.',
      howToRead:
        isFinancialInstitution
          ? 'For banks, deposit and loan-book cash movements distort industrial FCF—prioritize ROE, net profit, and solvency instead.'
          : 'Consistently positive FCF indicates strong cash conversion; negative FCF warrants checking capex investment.',
    },
    {
      name: 'Debt-to-Equity',
      value: deValFmt,
      meaning:
        sup.debt_to_equity != null
          ? `Total debt stands at ${Number(sup.debt_to_equity).toFixed(2)}% relative to shareholders' equity.`
          : 'Debt-to-equity ratio was unavailable in the current balance-sheet feed.',
      whyMatters: 'Gauges reliance on borrowed capital and financial resilience during higher interest rates.',
      howToRead: isFinancialInstitution
        ? 'Financial institutions carry structurally higher funding liabilities—compare leverage strictly with banking peers.'
        : 'Lower ratios indicate conservative leverage; compare against sector norms and Total Cash.',
    },
  ];

  return (
    <div className="space-y-4 sm:space-y-5 animate-fadeIn">
      {/* Breadcrumb Navigation */}
      <div className="flex items-center gap-2 text-xs font-bold text-gray-500">
        <button
          onClick={onBack}
          className="hover:text-[#111318] transition cursor-pointer flex items-center gap-1.5"
        >
          <ArrowLeft className="w-3.5 h-3.5" />
          <span>Research Sessions</span>
        </button>
        <ChevronRight className="w-3.5 h-3.5 text-gray-400" />
        <span className="text-gray-400 font-medium">Session #{report.session_id}</span>
        <ChevronRight className="w-3.5 h-3.5 text-gray-400" />
        <span className="text-[#111318] font-black">{report.ticker}</span>
      </div>

      {/* COMPACT COMPANY OVERVIEW HEADER & VALUATION SNAPSHOT */}
      <div className="p-4 sm:p-5 rounded-[22px] bg-white border border-gray-100 shadow-[0_3px_16px_rgba(0,0,0,0.03)] space-y-3">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
          <div className="flex items-start gap-3.5 sm:gap-4 min-w-0">
            <StockLogo ticker={report.ticker} size="lg" />
            <div className="space-y-1 min-w-0">
              <div className="flex items-center gap-2.5 flex-wrap">
                <span className="text-xl sm:text-2xl font-black text-[#111318] tracking-tight">
                  {report.ticker}
                </span>
                <h2 className="text-lg sm:text-xl font-black text-[#111318] tracking-tight truncate">
                  {report.company_name}
                </h2>
                <span className="px-2 py-0.5 rounded-full bg-slate-100 border border-slate-200 text-slate-700 font-black text-[10px] uppercase">
                  {marketLabel} • {exchangeLabel}
                </span>
              </div>

              <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1 text-xs text-gray-500 font-semibold">
                <span>{marketResearch.sector || 'Equities'}</span>
                <span className="text-gray-300">•</span>
                <span>{marketResearch.industry || 'Market Research'}</span>
                <span className="text-gray-300">•</span>
                <span>
                  Mkt Cap:{' '}
                  <strong className="text-[#111318]">
                    {formatSupportingMetric('market_cap', marketCapVal, report.ticker, explicitCurrency)}
                  </strong>
                </span>
                {marketResearch.market_cap_category && (
                  <>
                    <span className="text-gray-300">•</span>
                    <span className="px-2 py-0.5 rounded-full bg-gray-100 text-gray-700 font-bold text-[10px]">
                      {marketResearch.market_cap_category}
                    </span>
                  </>
                )}
              </div>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-3 shrink-0">
            <div className="flex items-center gap-4">
              <div className="text-center space-y-0.5">
                <span className="text-[10px] font-black text-gray-400 uppercase tracking-wider block">
                  Rating
                </span>
                <span
                  className={`inline-block px-3.5 py-1 rounded-full text-xs font-black tracking-wide shadow-xs ${
                    isBuy
                      ? 'bg-[#C5F500] text-[#111318]'
                      : isSell
                      ? 'bg-rose-50 text-rose-700 border border-rose-200'
                      : 'bg-amber-50 text-amber-700 border border-amber-200'
                  }`}
                >
                  {rec.replace('_', ' ')}
                </span>
              </div>

              <div className="text-center space-y-0.5 border-l border-gray-100 pl-4">
                <span className="text-[10px] font-black text-gray-400 uppercase tracking-wider block">
                  Confidence
                </span>
                <span className="text-xl font-black text-[#111318] tracking-tight block">
                  {confidencePct}%
                </span>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2 border-t sm:border-t-0 lg:border-l border-gray-100 pt-2.5 sm:pt-0 lg:pl-4">
              <button
                onClick={() => setShowExportModal(true)}
                className="h-9 px-3.5 rounded-xl bg-[#17191F] hover:bg-black active:scale-[0.98] text-white font-black text-xs flex items-center justify-center gap-1.5 transition shadow-xs cursor-pointer whitespace-nowrap"
              >
                <Download className="w-3.5 h-3.5 text-[#C5F500]" />
                <span>Export</span>
              </button>

              <button
                type="button"
                onClick={handleToggleWatchlist}
                disabled={togglingWatchlist}
                className={`h-9 px-3.5 rounded-xl font-black text-xs flex items-center justify-center gap-1.5 transition border cursor-pointer disabled:opacity-50 whitespace-nowrap ${
                  watchlistItem
                    ? 'bg-[#C5F500]/25 border-[#C5F500] text-[#111318] hover:bg-[#C5F500]/40'
                    : 'bg-white border-gray-200 text-[#111318] hover:bg-gray-50'
                }`}
              >
                <Bookmark className={`w-3.5 h-3.5 ${watchlistItem ? 'fill-[#111318]' : ''}`} />
                <span>{watchlistItem ? 'Saved' : 'Save Stock'}</span>
              </button>
            </div>
          </div>
        </div>

        {/* Compact Price Summary + Daily Change Strip */}
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 pt-3 border-t border-gray-100">
          <div className="p-3.5 rounded-2xl bg-gray-50/80 border border-gray-100 flex items-center justify-between gap-2">
            <div>
              <span className="text-[10px] font-bold text-gray-500 uppercase tracking-wider flex items-center gap-1">
                <LineChart className="w-3.5 h-3.5" />
                Current Price
              </span>
              <div className="text-lg sm:text-xl font-black text-[#111318] tracking-tight mt-0.5">
                {currentPrice !== null && currentPrice !== undefined
                  ? `${currSymbol}${currentPrice.toFixed(2)} ${currCode}`
                  : 'Unavailable'}
              </div>
            </div>
            {dailyChangeVal !== null && dailyChangePct !== null && (
              <span
                className={`px-2.5 py-1 rounded-full text-[11px] font-black whitespace-nowrap border ${
                  dailyChangeVal >= 0
                    ? 'bg-[#E8F8EA] text-[#1E7E34] border-[#C3E6CB]'
                    : 'bg-rose-50 text-rose-700 border-rose-200'
                }`}
                title="Latest trading session change from stored market history"
              >
                {dailyChangeVal >= 0 ? '▲ +' : '▼ '}
                {currSymbol}
                {Math.abs(dailyChangeVal).toFixed(2)} ({dailyChangePct >= 0 ? '+' : ''}
                {dailyChangePct.toFixed(2)}%)
              </span>
            )}
          </div>

          <div className="p-3.5 rounded-2xl bg-gray-50/80 border border-gray-100">
            <span className="text-[10px] font-bold text-gray-500 uppercase tracking-wider flex items-center gap-1">
              <Target className="w-3.5 h-3.5 text-[#2E7D32]" />
              12-Month Target Price
            </span>
            <div className="text-lg sm:text-xl font-black text-[#2E7D32] tracking-tight mt-0.5">
              {targetPrice !== null && targetPrice !== undefined
                ? `${currSymbol}${targetPrice.toFixed(2)} ${currCode}`
                : 'Unavailable'}
            </div>
          </div>

          <div className="p-3.5 rounded-2xl bg-gray-50/80 border border-gray-100 flex items-center justify-between gap-2">
            <div>
              <span className="text-[10px] font-bold text-gray-500 uppercase tracking-wider flex items-center gap-1">
                <ArrowUpRight className="w-3.5 h-3.5 text-[#2E7D32]" />
                Implied Return Potential
              </span>
              <div
                className={`text-lg sm:text-xl font-black tracking-tight mt-0.5 ${
                  impliedUpside !== null && impliedUpside >= 0
                    ? 'text-[#2E7D32]'
                    : impliedUpside !== null
                    ? 'text-rose-600'
                    : 'text-gray-400 font-medium text-sm'
                }`}
              >
                {impliedUpside !== null
                  ? `${impliedUpside >= 0 ? '+' : ''}${impliedUpside}%`
                  : 'Unavailable'}
              </div>
            </div>
            {impliedUpside !== null && (
              <span
                className={`px-2 py-0.5 rounded-full text-[10px] font-black uppercase ${
                  impliedUpside >= 0
                    ? 'bg-[#C5F500] text-[#111318]'
                    : 'bg-rose-100 text-rose-800'
                }`}
              >
                {impliedUpside >= 0 ? 'Upside' : 'Downside'}
              </span>
            )}
          </div>
        </div>

        {/* Concise Company Profile Description */}
        {companyDescription && (
          <div className="pt-2 border-t border-gray-100 flex flex-col sm:flex-row sm:items-start justify-between gap-2 text-xs text-gray-600">
            <p className={`leading-relaxed flex-1 ${!descExpanded && companyDescription.length > 200 ? 'line-clamp-2' : ''}`}>
              {companyDescription}
            </p>
            {companyDescription.length > 200 && (
              <button
                type="button"
                onClick={() => setDescExpanded((prev) => !prev)}
                className="text-[11px] font-black text-[#111318] hover:text-emerald-700 underline underline-offset-2 shrink-0 self-start cursor-pointer"
              >
                {descExpanded ? 'Show Less' : 'Read More'}
              </button>
            )}
          </div>
        )}
      </div>

      {/* MAIN NAVIGATION BAR: STRICTLY THE FIVE AI AGENTS (+ Optional Back to Company Overview & Guide) */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <nav
            aria-label="Specialist AI agents"
            className="flex flex-wrap items-center gap-1.5 p-1.5 rounded-full bg-white border border-gray-200/80 shadow-[0_2px_12px_rgba(0,0,0,0.03)] max-w-full overflow-x-auto"
          >
            {agentTabs.map((tab) => {
              const Icon = tab.icon;
              const isActive = selectedAgent === tab.id;
              return (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => setSelectedAgent(tab.id)}
                  className={`flex items-center gap-2 px-4 sm:px-5 py-2 rounded-full text-xs sm:text-[13px] font-bold transition-all cursor-pointer whitespace-nowrap ${
                    isActive
                      ? 'bg-[#17191F] text-[#C5F500] shadow-xs'
                      : 'text-gray-600 hover:text-[#111318] hover:bg-gray-100'
                  }`}
                >
                  <Icon className={`w-3.5 h-3.5 ${isActive ? 'text-[#C5F500]' : 'text-gray-400'}`} />
                  <span>{tab.label}</span>
                </button>
              );
            })}
          </nav>

          {selectedAgent !== null && (
            <button
              type="button"
              onClick={() => setSelectedAgent(null)}
              className="px-3.5 py-2 rounded-full bg-white hover:bg-gray-50 border border-gray-200/80 text-xs font-bold text-[#111318] inline-flex items-center gap-1.5 transition cursor-pointer shadow-[0_2px_10px_rgba(0,0,0,0.02)]"
            >
              <ArrowLeft className="w-3.5 h-3.5" />
              <span>Company Overview</span>
            </button>
          )}
        </div>

        <button
          type="button"
          onClick={() => setShowReportGuide((prev) => !prev)}
          aria-expanded={showReportGuide}
          className={`px-3.5 py-2 rounded-full text-xs font-bold border transition inline-flex items-center gap-1.5 cursor-pointer shrink-0 ${
            showReportGuide
              ? 'bg-[#17191F] text-[#C5F500] border-[#17191F]'
              : 'bg-white text-[#111318] border-gray-200/80 hover:border-[#C5F500]'
          }`}
        >
          <HelpCircle className="w-3.5 h-3.5" />
          <span>Understanding This Report</span>
        </button>
      </div>

      {/* CONTEXT-AWARE UNDERSTANDING THIS SECTION MODAL */}
      <ReportUnderstandingGuide
        open={showReportGuide}
        onClose={() => setShowReportGuide(false)}
        activeSection={selectedAgent}
        context={{
          ticker: report.ticker,
          companyName: report.company_name,
          currSymbol,
          priceFormatted:
            currentPrice != null ? `${currSymbol}${currentPrice.toFixed(2)} ${currCode}` : 'Unavailable',
          marketCapFormatted: formatSupportingMetric(
            'market_cap',
            marketCapVal,
            report.ticker,
            explicitCurrency
          ),
          volumeFormatted: formatSupportingMetric(
            'volume',
            latestVolume,
            report.ticker,
            explicitCurrency
          ),
          betaValue: mrSup.beta != null ? Number(mrSup.beta) : null,
          betaFormatted: mrSup.beta != null ? Number(mrSup.beta).toFixed(2) : 'Unavailable',
          ret30d:
            technicalSup.price_change_30d_pct != null
              ? `${technicalSup.price_change_30d_pct >= 0 ? '+' : ''}${technicalSup.price_change_30d_pct.toFixed(2)}%`
              : 'Unavailable',
          ret90d:
            technicalSup.price_change_90d_pct != null
              ? `${technicalSup.price_change_90d_pct >= 0 ? '+' : ''}${technicalSup.price_change_90d_pct.toFixed(2)}%`
              : 'Unavailable',
          marketCapCategory: marketResearch.market_cap_category || 'Unavailable',
          sector: marketResearch.sector || 'Unavailable',
          industry: marketResearch.industry || 'Unavailable',
          peValue: sup.pe_ratio ?? null,
          peFmt: peValFmt,
          forwardPeValue: sup.forward_pe ?? null,
          forwardPeFmt: fwdPeValFmt,
          pbValue: sup.price_to_book ?? null,
          pbFmt: pbValFmt,
          roeValue: sup.return_on_equity ?? null,
          roeFmt: roeValFmt,
          revGrowthFmt: revGrowthValFmt,
          marginFmt: marginValFmt,
          fcfFmt: fcfValFmt,
          deFmt: deValFmt,
          peerCount: peersList.length,
          healthScore:
            fundamental.financial_health_score != null
              ? `${fundamental.financial_health_score}/100`
              : 'Unavailable',
          isBank: isFinancialInstitution,
          sma50Fmt:
            technicalSup.sma_50 != null
              ? `${currSymbol}${Number(technicalSup.sma_50).toFixed(2)}`
              : 'Unavailable',
          sma200Fmt:
            technicalSup.sma_200 != null
              ? `${currSymbol}${Number(technicalSup.sma_200).toFixed(2)}`
              : 'Unavailable',
          ema12Fmt:
            technicalSup.ema_12 != null
              ? `${currSymbol}${Number(technicalSup.ema_12).toFixed(2)}`
              : 'Unavailable',
          ema26Fmt:
            technicalSup.ema_26 != null
              ? `${currSymbol}${Number(technicalSup.ema_26).toFixed(2)}`
              : 'Unavailable',
          rsiValue: technicalSup.rsi_14 ?? null,
          rsiFmt:
            technicalSup.rsi_14 != null ? Number(technicalSup.rsi_14).toFixed(1) : 'Unavailable',
          macdFmt:
            technicalSup.macd_line != null
              ? Number(technicalSup.macd_line).toFixed(2)
              : 'Unavailable',
          macdSignalFmt:
            technicalSup.macd_signal != null
              ? Number(technicalSup.macd_signal).toFixed(2)
              : 'Unavailable',
          trendDirection: technical.trend_direction || 'Unavailable',
          momentumState: technical.momentum_state || 'Unavailable',
          goldenOrDeathCross: activeCrossSignal || null,
          sentimentLabel: sentiment.sentiment_label?.replace('_', ' ') || 'Unavailable',
          sentimentScore: sentiment.sentiment_score ?? null,
          sentimentScoreFmt:
            sentiment.sentiment_score != null
              ? `${sentiment.sentiment_score > 0 ? '+' : ''}${sentiment.sentiment_score.toFixed(2)}`
              : 'Unavailable',
          posCount: sentPositiveCount,
          negCount: sentNegativeCount,
          neutralCount: sentNeutralCount,
          sampleSize: sentiment.news_sample_size || articles.length || 0,
          posCatalystCount: sentiment.positive_catalysts?.length || 0,
          negCatalystCount: sentiment.negative_concerns?.length || 0,
          eventCount: eventArticles.length,
          conflictingNews: Boolean(sentiment.conflicting_news_detected),
          upcomingEarnings: upcomingEarningsLabel || 'Unavailable',
          riskLevel: risk.risk_level || 'Unavailable',
          riskScore: risk.risk_score ?? null,
          riskScoreFmt:
            risk.risk_score != null ? `${Number(risk.risk_score).toFixed(1)}/10` : 'Unavailable',
          volatilityFmt:
            (risk.historical_volatility_pct ?? risk.supporting_data?.historical_volatility_pct) != null
              ? `${Number(risk.historical_volatility_pct ?? risk.supporting_data?.historical_volatility_pct).toFixed(2)}%`
              : 'Unavailable',
          drawdownFmt:
            (risk.max_drawdown_pct ?? risk.supporting_data?.max_drawdown_pct) != null
              ? `${Number(risk.max_drawdown_pct ?? risk.supporting_data?.max_drawdown_pct).toFixed(2)}%`
              : 'Unavailable',
          baseScenarioFmt:
            risk.scenarios?.base_case?.projected_price != null
              ? `${currSymbol}${Number(risk.scenarios.base_case.projected_price).toFixed(2)} (${risk.scenarios.base_case.expected_return_pct >= 0 ? '+' : ''}${risk.scenarios.base_case.expected_return_pct}%)`
              : 'Unavailable',
          bearScenarioFmt:
            risk.scenarios?.bear_case?.projected_price != null
              ? `${currSymbol}${Number(risk.scenarios.bear_case.projected_price).toFixed(2)} (${risk.scenarios.bear_case.expected_return_pct >= 0 ? '+' : ''}${risk.scenarios.bear_case.expected_return_pct}%)`
              : 'Unavailable',
          stressScenarioFmt:
            risk.scenarios?.severe_stress_case?.projected_price != null
              ? `${currSymbol}${Number(risk.scenarios.severe_stress_case.projected_price).toFixed(2)} (${risk.scenarios.severe_stress_case.expected_return_pct >= 0 ? '+' : ''}${risk.scenarios.severe_stress_case.expected_return_pct}%)`
              : 'Unavailable',
          sectorRiskCount: risk.sector_risks?.length || 0,
          conflictCount: detectedConflicts.length,
          recommendation: rec.replace('_', ' '),
          confidencePct,
          limitationsCount: dataLimitations.length,
        }}
      />

      {/* ========================================================================== */}
      {/* ACTIVE REPORT CONTENT AREA (Strict Conditional Rendering)                  */}
      {/* ========================================================================== */}
      <div key={selectedAgent || 'overview'} className="space-y-4 sm:space-y-5 animate-fadeIn">
        {/* DEFAULT LANDING VIEW: COMPANY OVERVIEW (Balanced 2-Col + SWOT + Single Sources & Provenance) */}
        {selectedAgent === null && (
          <>
            <SectionCard
              tag="Company Overview"
              title={`${report.company_name} — Committee Thesis, SWOT & Specialist Findings`}
              rightAction={
                <button
                  type="button"
                  onClick={() => handleGenerateAiReport(Boolean(finalAi))}
                  disabled={generatingAi}
                  className="px-3.5 py-1.5 rounded-full bg-[#17191F] hover:bg-black text-white text-[11px] font-black inline-flex items-center gap-1.5 transition cursor-pointer disabled:opacity-60"
                >
                  <RefreshCw className={`w-3 h-3 text-[#C5F500] ${generatingAi ? 'animate-spin' : ''}`} />
                  <span>
                    {generatingAi
                      ? 'Generating AI Analysis...'
                      : finalAi
                      ? 'Regenerate AI Report'
                      : 'Generate AI Report'}
                  </span>
                </button>
              }
            >
              {(aiActionError || (aiStatus !== 'COMPLETED' && aiError)) && (
                <div className="p-3 rounded-xl bg-amber-50 border border-amber-200 text-xs text-amber-900 flex items-start gap-2.5">
                  <AlertTriangle className="w-4 h-4 text-amber-700 shrink-0 mt-0.5" />
                  <div>
                    <strong className="font-black block">
                      AI Narrative {aiStatus === 'UNAVAILABLE' ? 'Not Configured / Unavailable' : 'Generation Issue'}
                    </strong>
                    <span className="leading-relaxed">{aiActionError || aiError}</span>
                  </div>
                </div>
              )}

              {/* Single concise How to Read This Report legend (only in Company Overview) */}
              <div className="p-2.5 rounded-xl bg-slate-50/90 border border-slate-200/70 grid grid-cols-1 md:grid-cols-3 gap-2 text-[11px] text-gray-600">
                <div>
                  <strong className="text-[#111318]">Factual Data:</strong> Provider quotes, statements, and filings.
                </div>
                <div>
                  <strong className="text-[#1E7E34]">Calculated Metrics:</strong> Ratios, indicators, and stress models.
                </div>
                <div>
                  <strong className="text-indigo-700">AI Interpretation:</strong> LLM synthesis of verified evidence.
                </div>
              </div>

              {summaryData.thesis && (
                <div className="p-3.5 sm:p-4 rounded-2xl bg-[#17191F] text-white space-y-1 border border-white/10">
                  <div className="flex items-center gap-1.5 text-[10px] font-black text-[#C5F500] uppercase tracking-wider">
                    <Sparkles className="w-3.5 h-3.5" />
                    <span>Investment Thesis</span>
                  </div>
                  <p className="text-xs sm:text-[13px] text-gray-100 leading-relaxed font-medium">
                    {summaryData.thesis}
                  </p>
                </div>
              )}

              {/* Balanced Two-Column Layout: Left = AI Summary/Rationale | Right = 6 Consolidated Specialist Findings */}
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 items-start">
                <div className="space-y-3">
                  {finalAi ? (
                    <div className="p-3.5 rounded-2xl bg-indigo-50/60 border border-indigo-100 space-y-2.5 text-xs">
                      <div>
                        <span className="text-[10px] font-black uppercase tracking-wider text-indigo-700 block mb-0.5">
                          AI Executive Summary
                        </span>
                        <p className="leading-relaxed font-medium text-[#111318]">
                          {finalAi.executive_summary}
                        </p>
                      </div>
                      {finalAi.overall_interpretation && (
                        <div className="pt-2 border-t border-indigo-100">
                          <span className="text-[10px] font-black uppercase tracking-wider text-indigo-700 block mb-0.5">
                            Committee Interpretation
                          </span>
                          <p className="leading-relaxed text-gray-700">{finalAi.overall_interpretation}</p>
                        </div>
                      )}
                      {finalAi.recommendation_rationale && (
                        <div className="pt-2 border-t border-indigo-100">
                          <span className="text-[10px] font-black uppercase tracking-wider text-indigo-700 block mb-0.5">
                            Recommendation Rationale
                          </span>
                          <p className="leading-relaxed text-gray-700">{finalAi.recommendation_rationale}</p>
                        </div>
                      )}
                      {finalAi.confidence_explanation && (
                        <div className="pt-2 border-t border-indigo-100">
                          <span className="text-[10px] font-black uppercase tracking-wider text-indigo-700 block mb-0.5">
                            Confidence Basis
                          </span>
                          <p className="leading-relaxed text-gray-700">{finalAi.confidence_explanation}</p>
                        </div>
                      )}
                    </div>
                  ) : (
                    summaryData.otherText && (
                      <div className="p-3.5 rounded-2xl bg-gray-50 border border-gray-100 text-xs text-gray-700 leading-relaxed whitespace-pre-line">
                        {summaryData.otherText}
                      </div>
                    )
                  )}
                </div>

                <div className="space-y-3">
                  <h4 className="text-xs font-black text-[#111318] uppercase tracking-wider flex items-center gap-2 pb-1">
                    <Scale className="w-3.5 h-3.5 text-gray-500" />
                    <span>Consolidated Specialist Findings</span>
                  </h4>
                  {summaryData.numberedPoints.length > 0 ? (
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-0.5">
                      {summaryData.numberedPoints.map((pt) => (
                        <div
                          key={pt.number}
                          className="p-3.5 rounded-xl bg-gray-50/85 border border-gray-100 flex items-start gap-2.5"
                        >
                          <div className="w-5 h-5 rounded-full bg-[#C5F500] text-[#111318] font-black text-[10px] flex items-center justify-center shrink-0 mt-0.5">
                            {pt.number}
                          </div>
                          <div className="min-w-0 space-y-1">
                            <h5 className="text-[13px] font-black text-[#111318] leading-snug">
                              {normalizeSpecialistTitle(pt.title)}
                            </h5>
                            <p className="text-[11px] font-normal text-gray-600 leading-relaxed">{pt.content}</p>
                          </div>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <p className="text-xs text-gray-500">
                      Select any specialist agent tab above to inspect detailed charts and analysis.
                    </p>
                  )}
                </div>
              </div>

              {/* Always-Visible 2x2 SWOT Breakdown */}
              {finalAi &&
                (finalAi.key_strengths?.length > 0 ||
                  finalAi.key_weaknesses?.length > 0 ||
                  finalAi.opportunities?.length > 0 ||
                  finalAi.key_risks?.length > 0) && (
                  <div className="space-y-2 pt-2 border-t border-gray-100">
                    <h4 className="text-[11px] font-black text-gray-400 uppercase tracking-wider">
                      SWOT Breakdown
                    </h4>
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 text-xs">
                      <div className="p-3 rounded-xl bg-[#E8F8EA]/70 border border-[#C3E6CB] space-y-1">
                        <span className="text-[10px] font-black uppercase tracking-wider text-[#1E7E34] block">
                          Strengths
                        </span>
                        {finalAi.key_strengths?.length > 0 ? (
                          <ul className="space-y-1 text-[11px] text-gray-700 leading-snug">
                            {finalAi.key_strengths.map((item, i) => (
                              <li key={i}>• {item}</li>
                            ))}
                          </ul>
                        ) : (
                          <p className="text-[11px] text-gray-500 italic">No strengths flagged.</p>
                        )}
                      </div>

                      <div className="p-3 rounded-xl bg-amber-50/70 border border-amber-200/80 space-y-1">
                        <span className="text-[10px] font-black uppercase tracking-wider text-amber-800 block">
                          Weaknesses
                        </span>
                        {finalAi.key_weaknesses?.length > 0 ? (
                          <ul className="space-y-1 text-[11px] text-gray-700 leading-snug">
                            {finalAi.key_weaknesses.map((item, i) => (
                              <li key={i}>• {item}</li>
                            ))}
                          </ul>
                        ) : (
                          <p className="text-[11px] text-gray-500 italic">No weaknesses flagged.</p>
                        )}
                      </div>

                      <div className="p-3 rounded-xl bg-blue-50/60 border border-blue-200/70 space-y-1">
                        <span className="text-[10px] font-black uppercase tracking-wider text-blue-800 block">
                          Opportunities
                        </span>
                        {finalAi.opportunities?.length > 0 ? (
                          <ul className="space-y-1 text-[11px] text-gray-700 leading-snug">
                            {finalAi.opportunities.map((item, i) => (
                              <li key={i}>• {item}</li>
                            ))}
                          </ul>
                        ) : (
                          <p className="text-[11px] text-gray-500 italic">No opportunities flagged.</p>
                        )}
                      </div>

                      <div className="p-3 rounded-xl bg-rose-50/60 border border-rose-200/70 space-y-1">
                        <span className="text-[10px] font-black uppercase tracking-wider text-rose-700 block">
                          Threats
                        </span>
                        {finalAi.key_risks?.length > 0 ? (
                          <ul className="space-y-1 text-[11px] text-gray-700 leading-snug">
                            {finalAi.key_risks.map((item, i) => (
                              <li key={i}>• {item}</li>
                            ))}
                          </ul>
                        ) : (
                          <p className="text-[11px] text-gray-500 italic">No threats flagged.</p>
                        )}
                      </div>
                    </div>
                  </div>
                )}
            </SectionCard>

            {/* Supporting Sources (ONLY in Company Overview) */}
            <section
              id="report-supporting-sources"
              className="w-full rounded-[22px] bg-white border border-gray-100 shadow-[0_3px_16px_rgba(0,0,0,0.03)] p-4 sm:p-5 space-y-3"
            >
              <div className="flex flex-wrap items-center justify-between gap-2.5 pb-2.5 border-b border-gray-100">
                <div className="flex items-center gap-2.5">
                  <div className="w-8 h-8 rounded-xl bg-[#F8FAFC] border border-[#DCE7F6] text-[#111318] flex items-center justify-center shrink-0">
                    <Newspaper className="w-4 h-4" />
                  </div>
                  <div>
                    <h3 className="text-sm font-black text-[#111318] tracking-tight">
                      Supporting Sources
                    </h3>
                    <p className="text-[11px] text-gray-500">
                      Consolidated news articles, dates, and publisher URLs cited across this report
                    </p>
                  </div>
                </div>

                <div className="flex items-center gap-2">
                  <span className="px-2.5 py-0.5 rounded-full text-[10px] font-black uppercase bg-slate-100 text-slate-700 border border-slate-200">
                    {deduplicatedSources.length} {deduplicatedSources.length === 1 ? 'Source' : 'Sources'}
                  </span>
                  {deduplicatedSources.length > 4 && (
                    <button
                      type="button"
                      onClick={() => setSourcesExpanded((prev) => !prev)}
                      className="px-4 py-1.5 rounded-full bg-[#F8FAFC] hover:bg-[#EEF4FF] border border-[#DCE7F6] text-xs font-black text-[#111318] inline-flex items-center gap-2 transition cursor-pointer shrink-0"
                    >
                      <span>{sourcesExpanded ? 'Show Less' : `Show All (${deduplicatedSources.length})`}</span>
                      {sourcesExpanded ? <ChevronUp className="w-3.5 h-3.5 shrink-0" /> : <ChevronDown className="w-3.5 h-3.5 shrink-0" />}
                    </button>
                  )}
                </div>
              </div>

              {deduplicatedSources.length > 0 ? (
                <div className="space-y-2">
                  {visibleSources.map((art, idx) => (
                    <NewsArticleRow key={idx} art={art} />
                  ))}
                </div>
              ) : (
                <p className="text-xs text-gray-500 italic">
                  Detailed news summaries and external URLs were unavailable from the publisher feed for this session.
                </p>
              )}
            </section>

            {/* Report Provenance, Cross-Agent Conflicts & Data Limitations (ONLY in Company Overview) */}
            <section
              id="report-provenance"
              className="w-full rounded-[22px] bg-white border border-gray-100 shadow-[0_3px_16px_rgba(0,0,0,0.03)] p-4 sm:p-5 space-y-3"
            >
              <div className="flex flex-wrap items-center justify-between gap-2 pb-2.5 border-b border-gray-100">
                <div className="flex items-center gap-2">
                  <Info className="w-4 h-4 text-[#111318]" />
                  <h3 className="text-sm font-black text-[#111318] tracking-tight">
                    Report Provenance, Cross-Agent Conflicts &amp; Data Limitations
                  </h3>
                </div>
                <span className="text-[11px] font-semibold text-gray-500">
                  {report.data_source || 'Yahoo Finance (yfinance)'}
                  {report.data_fetched_at ? ` • Retrieved ${String(report.data_fetched_at).slice(0, 19).replace('T', ' ')} UTC` : ''}
                </span>
              </div>

              {(detectedConflicts.length > 0 || secF.ai_interpretation) && (
                <div className="p-3 rounded-xl bg-amber-50/60 border border-amber-200/80 space-y-1 text-xs">
                  <div className="font-black text-amber-950 uppercase tracking-wider text-[10px] flex items-center gap-1.5">
                    <AlertTriangle className="w-3.5 h-3.5 text-amber-700" />
                    <span>Cross-Agent Conflicts ({detectedConflicts.length})</span>
                  </div>
                  {detectedConflicts.length > 0 && (
                    <ul className="space-y-1 text-amber-950 text-[11px]">
                      {detectedConflicts.map((c, idx) => (
                        <li key={idx}>
                          •{' '}
                          {typeof c === 'string' ? (
                            c
                          ) : (
                            <>
                              <strong className="font-black">{c.summary}: </strong>
                              {c.explanation}
                            </>
                          )}
                        </li>
                      ))}
                    </ul>
                  )}
                  {secF.ai_interpretation && (
                    <div className="pt-1 text-[11px] text-gray-800 leading-relaxed">
                      <strong className="text-indigo-700 font-black uppercase text-[10px] mr-1.5">
                        AI Conflict Note:
                      </strong>
                      {secF.ai_interpretation}
                    </div>
                  )}
                </div>
              )}

              {dataLimitations.length > 0 ? (
                <div className="space-y-1.5">
                  <h4 className="text-[10px] font-black text-gray-400 uppercase tracking-wider">
                    Data Limitations, Missing Fields &amp; AI Disclosures ({dataLimitations.length})
                  </h4>
                  <ul className="grid grid-cols-1 md:grid-cols-2 gap-2 text-[11px] text-gray-700">
                    {dataLimitations.map((lim, idx) => (
                      <li
                        key={idx}
                        className="p-2.5 rounded-xl bg-gray-50/80 border border-gray-100 flex items-start gap-2 leading-snug"
                      >
                        <span className="text-gray-400 font-bold shrink-0">•</span>
                        <span className="break-words">{lim}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              ) : (
                <p className="text-xs text-gray-500">
                  All core quantitative fields for the selected analysis window were available from the data provider.
                </p>
              )}
            </section>

            {/* RESEARCH DISCLAIMER FOOTER (ONLY in Company Overview) */}
            <footer className="w-full p-4 rounded-[18px] bg-gray-100/80 border border-gray-200/70 text-[11px] text-gray-600 flex items-start gap-2.5 leading-relaxed">
              <Info className="w-4 h-4 text-gray-500 shrink-0 mt-0.5" />
              <p>
                <strong className="text-[#111318] font-black">Disclaimer: </strong>
                FinCrew research dossiers synthesize verified provider market feeds, deterministic specialist calculations, and AI-generated interpretations strictly for analytical purposes. Committee ratings, target prices, and confidence levels do not constitute personal investment, legal, or tax advice.
              </p>
            </footer>
          </>
        )}

        {/* AGENT 1: MARKET RESEARCH AGENT ONLY */}
        {selectedAgent === 'market' && (
          <SectionCard
            tag="Market Research Agent"
            title={`Market Positioning, Liquidity & Returns for ${report.company_name}`}
          >
            {/* 6 Compact Primary Metrics */}
            <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2.5 text-xs">
              <div className="p-3.5 rounded-2xl bg-gray-50 border border-gray-100">
                <span className="text-gray-400 font-bold block text-[11px]">Current Price</span>
                <span className="font-black text-sm text-[#111318] mt-0.5 block">
                  {currentPrice != null ? `${currSymbol}${currentPrice.toFixed(2)} ${currCode}` : 'Unavailable'}
                </span>
              </div>
              <div className="p-3.5 rounded-2xl bg-[#17191F] text-white border border-white/10">
                <span className="text-gray-300 font-bold flex items-center text-[11px]">
                  Market Cap <MetricHelpTip topic="market_cap" onDark valueLabel={formatSupportingMetric('market_cap', marketCapVal, report.ticker, explicitCurrency)} category="Factual Data" />
                </span>
                <span className="font-black text-sm text-[#C5F500] mt-0.5 block truncate">
                  {formatSupportingMetric('market_cap', marketCapVal, report.ticker, explicitCurrency)}
                </span>
              </div>
              <div className="p-3.5 rounded-2xl bg-gray-50 border border-gray-100">
                <span className="text-gray-400 font-bold block text-[11px]">Trading Volume</span>
                <span className="font-black text-sm text-[#111318] mt-0.5 block">
                  {formatSupportingMetric('volume', latestVolume, report.ticker, explicitCurrency)}
                </span>
              </div>
              <div className="p-3.5 rounded-2xl bg-gray-50 border border-gray-100">
                <span className="text-gray-400 font-bold flex items-center text-[11px]">
                  Beta <MetricHelpTip topic="beta" valueLabel={mrSup.beta != null ? Number(mrSup.beta).toFixed(2) : 'Unavailable'} category="Factual / Stat" />
                </span>
                <span className="font-black text-sm text-[#111318] mt-0.5 block">
                  {mrSup.beta != null ? Number(mrSup.beta).toFixed(2) : 'Unavailable'}
                </span>
              </div>
              <div className="p-3.5 rounded-2xl bg-gray-50 border border-gray-100">
                <span className="text-gray-400 font-bold block text-[11px]">30-Day Return</span>
                <span
                  className={`font-black text-sm mt-0.5 block ${
                    technicalSup.price_change_30d_pct == null
                      ? 'text-gray-400'
                      : technicalSup.price_change_30d_pct >= 0
                      ? 'text-[#1E7E34]'
                      : 'text-rose-700'
                  }`}
                >
                  {technicalSup.price_change_30d_pct != null
                    ? `${technicalSup.price_change_30d_pct >= 0 ? '+' : ''}${technicalSup.price_change_30d_pct.toFixed(2)}%`
                    : 'Unavailable'}
                </span>
              </div>
              <div className="p-3.5 rounded-2xl bg-gray-50 border border-gray-100">
                <span className="text-gray-400 font-bold block text-[11px]">90-Day Return</span>
                <span
                  className={`font-black text-sm mt-0.5 block ${
                    technicalSup.price_change_90d_pct == null
                      ? 'text-gray-400'
                      : technicalSup.price_change_90d_pct >= 0
                      ? 'text-[#1E7E34]'
                      : 'text-rose-700'
                  }`}
                >
                  {technicalSup.price_change_90d_pct != null
                    ? `${technicalSup.price_change_90d_pct >= 0 ? '+' : ''}${technicalSup.price_change_90d_pct.toFixed(2)}%`
                    : 'Unavailable'}
                </span>
              </div>
            </div>

            {/* Compact Liquidity, Beta & Return Context Strip */}
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2.5 text-[11px] text-gray-700">
              <div className="p-3 rounded-xl bg-gray-50/90 border border-gray-100">
                <span className="text-[10px] font-black uppercase text-gray-400 block mb-0.5">Liquidity Reading</span>
                <span>{liquidityNote}</span>
              </div>
              <div className="p-3 rounded-xl bg-gray-50/90 border border-gray-100">
                <span className="text-[10px] font-black uppercase text-gray-400 block mb-0.5">Short vs 90D Returns</span>
                <span>{returnComparisonNote}</span>
              </div>
              <div className="p-3 rounded-xl bg-gray-50/90 border border-gray-100">
                <span className="text-[10px] font-black uppercase text-gray-400 block mb-0.5">Plain-English Beta</span>
                <span>{betaPlainNote}</span>
              </div>
              <div className="p-3 rounded-xl bg-gray-50/90 border border-gray-100">
                <span className="text-[10px] font-black uppercase text-gray-400 block mb-0.5">Market-Cap Tier</span>
                <span>{capTierNote}</span>
              </div>
            </div>

            {/* Balanced 2-Column Main Content: Classification + Top 4 Findings vs Concise Specialist Interpretation */}
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-start">
              <div className="lg:col-span-7 space-y-3">
                <div className="grid grid-cols-2 gap-2.5 text-xs">
                  <div className="p-3 rounded-xl bg-gray-50 border border-gray-100">
                    <span className="text-[10px] font-bold text-gray-400 uppercase block">Market Classification</span>
                    <span className="font-black text-[#111318] mt-0.5 block">
                      {marketResearch.market_cap_category || 'Unavailable'} ({marketLabel} • {exchangeLabel})
                    </span>
                  </div>
                  <div className="p-3 rounded-xl bg-gray-50 border border-gray-100">
                    <span className="text-[10px] font-bold text-gray-400 uppercase block">Sector Positioning</span>
                    <span className="font-bold text-[#111318] mt-0.5 block truncate">
                      {marketResearch.sector || 'Unavailable'} • {marketResearch.industry || 'Equities'}
                    </span>
                  </div>
                </div>

                {marketFocusedFindings.length > 0 && (
                  <div className="space-y-2">
                    <h4 className="text-[11px] font-black text-gray-400 uppercase tracking-wider">
                      Key Market Findings
                    </h4>
                    <ul className="space-y-2">
                      {marketFocusedFindings.slice(0, 4).map((finding, idx) => (
                        <li
                          key={idx}
                          className="p-3 rounded-xl bg-gray-50/80 border border-gray-100 flex items-start gap-2.5 text-xs text-gray-700 leading-relaxed"
                        >
                          <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
                          <span>{finding}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>

              <div className="lg:col-span-5 space-y-3">
                {marketResearch.analysis && (
                  <div className="p-4 rounded-2xl bg-gray-50/75 border border-gray-100 text-xs text-gray-700 leading-relaxed whitespace-pre-line">
                    <span className="text-[10px] font-black uppercase tracking-wider text-gray-400 block mb-1.5">
                      Specialist Market Interpretation
                    </span>
                    {marketResearch.analysis}
                  </div>
                )}
              </div>
            </div>

            {(marketFocusedFindings.length > 4 ||
              secA.ai_interpretation ||
              marketWebsite ||
              (Array.isArray(marketResearch.warnings_and_limitations) &&
                marketResearch.warnings_and_limitations.length > 0)) && (
              <CollapsiblePanel title="Additional Market Insights">
                {marketFocusedFindings.length > 4 && (
                  <ul className="space-y-1.5 text-xs text-gray-700">
                    {marketFocusedFindings.slice(4).map((finding, idx) => (
                      <li key={idx}>• {finding}</li>
                    ))}
                  </ul>
                )}
                {secA.ai_interpretation && (
                  <div className="p-3.5 rounded-xl bg-indigo-50/60 border border-indigo-100 text-xs text-indigo-950 leading-relaxed">
                    <span className="text-[10px] font-black uppercase tracking-wider text-indigo-700 block mb-1">
                      AI-Generated Market Context
                    </span>
                    {secA.ai_interpretation}
                  </div>
                )}
                {marketWebsite && (
                  <div className="text-xs">
                    <a
                      href={marketWebsite}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center gap-1 font-bold text-emerald-700 hover:underline"
                    >
                      <span>Official Company Website</span>
                      <ExternalLink className="w-3 h-3" />
                    </a>
                  </div>
                )}
                {Array.isArray(marketResearch.warnings_and_limitations) &&
                  marketResearch.warnings_and_limitations.length > 0 && (
                    <div className="p-3 rounded-xl bg-amber-50/70 border border-amber-200/80 text-xs text-amber-800 space-y-1">
                      {marketResearch.warnings_and_limitations.map((w, idx) => (
                        <div key={idx}>• {w}</div>
                      ))}
                    </div>
                  )}
              </CollapsiblePanel>
            )}
          </SectionCard>
        )}

        {/* AGENT 2: FINANCIAL ANALYSIS AGENT ONLY */}
        {selectedAgent === 'financials' && (
          <SectionCard
            tag="Financial Analysis Agent"
            title="Financial Health, Valuation Multiples & Peer Benchmarking"
            badges={
              isFinancialInstitution ? (
                <span className="px-2.5 py-1 rounded-full text-[11px] font-bold bg-slate-100 text-slate-700 border border-slate-200">
                  Banking Accounting Rules
                </span>
              ) : null
            }
          >
            {/* Posture Status Strip */}
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
              <div className="p-3.5 rounded-2xl bg-gray-50 border border-gray-100 space-y-0.5">
                <span className="text-gray-400 font-bold block text-[11px]">Valuation Status</span>
                <span className="font-black text-sm text-[#111318] block">
                  {fundamental.valuation_status?.replace('_', ' ') || 'Unavailable'}
                </span>
              </div>
              <div className="p-3.5 rounded-2xl bg-gray-50 border border-gray-100 space-y-0.5">
                <span className="text-gray-400 font-bold block text-[11px]">Profitability Grade</span>
                <span className="font-black text-sm text-emerald-700 block">
                  {fundamental.profitability_grade || 'Unavailable'}
                </span>
              </div>
              <div className="p-3.5 rounded-2xl bg-gray-50 border border-gray-100 space-y-0.5">
                <span className="text-gray-400 font-bold block text-[11px]">Solvency Risk</span>
                <span className="font-black text-sm text-[#111318] block">
                  {fundamental.solvency_risk || 'Unavailable'}
                </span>
              </div>
              <div className="p-3.5 rounded-2xl bg-[#17191F] border border-white/10 space-y-0.5">
                <span className="text-gray-300 font-bold block text-[11px]">Financial Health Score</span>
                <span className="font-black text-base text-[#C5F500] block">
                  {fundamental.financial_health_score !== undefined && fundamental.financial_health_score !== null
                    ? `${fundamental.financial_health_score} / 100`
                    : 'Unavailable'}
                </span>
              </div>
            </div>

            {/* Primary 10 Metrics Grid (uniform height + interactive tooltips) */}
            <div className="space-y-2">
              <h4 className="text-[11px] font-black text-gray-400 uppercase tracking-wider">
                Core Financial &amp; Valuation Metrics
              </h4>
              <div className="grid grid-cols-2 sm:grid-cols-5 gap-2.5">
                {primaryFinancialMetrics.map((m) => {
                  const formattedVal = formatMetricValue(m);
                  const isMuted = formattedVal === 'Not Applicable' || formattedVal === 'Unavailable';
                  return (
                    <div key={m.key} className="p-3 rounded-xl bg-gray-50 border border-gray-100 text-xs">
                      <span className="text-gray-400 font-bold flex items-center text-[11px]">
                        <span className="truncate">{m.label}</span>
                        {m.help && (
                          <MetricHelpTip
                            topic={m.help}
                            align={m.align || 'center'}
                            valueLabel={`${m.label}: ${formattedVal}`}
                            category={
                              ['pe_ratio', 'forward_pe', 'price_to_book', 'return_on_equity', 'profit_margins', 'free_cash_flow', 'debt_to_equity'].includes(m.key)
                                ? 'Calculated / Ratio'
                                : 'Factual Data'
                            }
                          />
                        )}
                      </span>
                      <span
                        className={`font-black text-sm mt-0.5 block truncate ${
                          isMuted ? 'text-gray-500 font-bold text-xs' : 'text-[#111318]'
                        }`}
                      >
                        {formattedVal}
                      </span>
                    </div>
                  );
                })}
              </div>
            </div>

            {/* Clean Individual Financial Metric Explanation Cards */}
            <div className="space-y-2.5">
              <h4 className="text-[11px] font-black text-gray-400 uppercase tracking-wider">
                Key Financial Metric Explanations
              </h4>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
                {financialExplanationCards.map((card) => (
                  <div
                    key={card.name}
                    className="p-3.5 rounded-2xl bg-gray-50/85 border border-gray-100 space-y-1.5"
                  >
                    <div className="flex items-center justify-between gap-2 pb-1 border-b border-gray-200/70">
                      <span className="font-black text-[13px] text-[#111318]">{card.name}</span>
                      <span className="px-2.5 py-0.5 rounded-full bg-white border border-gray-200 font-black text-xs text-[#111318] shrink-0">
                        {card.value}
                      </span>
                    </div>
                    <p className="text-[11px] text-gray-700 leading-snug">
                      <strong className="text-[#111318]">Meaning: </strong>
                      {card.meaning}
                    </p>
                    <p className="text-[11px] text-gray-600 leading-snug">
                      <strong className="text-[#111318]">Why it matters: </strong>
                      {card.whyMatters}
                    </p>
                    <p className="text-[11px] text-gray-600 leading-snug">
                      <strong className="text-[#111318]">How to interpret: </strong>
                      {card.howToRead}
                    </p>
                  </div>
                ))}
              </div>
            </div>

            {/* Side-by-Side Tables: Historical Statements & Peer Benchmarking */}
            {(hasHistoricalComparison || peerRowsWithSubject.length > 0) && (
              <div className="grid grid-cols-1 xl:grid-cols-2 gap-4 items-start">
                {hasHistoricalComparison && (
                  <div className="space-y-2">
                    <h4 className="text-[11px] font-black text-gray-400 uppercase tracking-wider">
                      Historical Financial Statements ({currCode})
                    </h4>
                    <div className="overflow-x-auto rounded-2xl border border-gray-100">
                      <table className="w-full text-left text-xs">
                        <thead className="bg-gray-50 text-gray-500 font-black uppercase text-[10px]">
                          <tr>
                            <th className="py-2.5 px-3.5">Period</th>
                            <th className="py-2.5 px-3.5">Revenue</th>
                            <th className="py-2.5 px-3.5">Op. Inc</th>
                            <th className="py-2.5 px-3.5">Net Inc</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-gray-100">
                          {sup.historical_comparison.map((row, idx) => (
                            <tr key={idx} className="hover:bg-gray-50/70">
                              <td className="py-2.5 px-3.5 font-bold text-[#111318] whitespace-nowrap">{row.period || 'Period'}</td>
                              <td className="py-2.5 px-3.5 font-semibold text-gray-700 whitespace-nowrap">
                                {formatSupportingMetric('total_revenue', row.total_revenue, report.ticker, explicitCurrency)}
                              </td>
                              <td className="py-2.5 px-3.5 font-semibold text-gray-700 whitespace-nowrap">
                                {formatSupportingMetric('total_revenue', row.operating_income, report.ticker, explicitCurrency)}
                              </td>
                              <td className="py-2.5 px-3.5 font-black text-[#111318] whitespace-nowrap">
                                {formatSupportingMetric('total_revenue', row.net_income, report.ticker, explicitCurrency)}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                )}

                {peerRowsWithSubject.length > 0 && (
                  <div className="space-y-2">
                    <div className="flex items-center justify-between gap-2">
                      <h4 className="text-[11px] font-black text-gray-400 uppercase tracking-wider">
                        Sector Peer Comparison
                      </h4>
                      <span className="px-2 py-0.5 rounded-full bg-[#17191F] text-[#C5F500] text-[10px] font-black uppercase">
                        {peersList.length} Peers
                      </span>
                    </div>
                    <div className="overflow-x-auto rounded-2xl border border-gray-100">
                      <table className="w-full text-left text-xs">
                        <thead className="bg-[#17191F] text-gray-300 font-black uppercase text-[10px]">
                          <tr>
                            <th className="py-2.5 px-3.5">Ticker</th>
                            <th className="py-2.5 px-3.5">Company</th>
                            <th className="py-2.5 px-3.5">P/E</th>
                            <th className="py-2.5 px-3.5">P/B</th>
                            <th className="py-2.5 px-3.5">ROE</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-gray-100">
                          {peerRowsWithSubject.map((p) => (
                            <tr
                              key={p.ticker}
                              className={
                                p.isSubject
                                  ? 'bg-[#C5F500]/18 font-semibold'
                                  : 'hover:bg-gray-50/80'
                              }
                            >
                              <td className="py-2.5 px-3.5 font-black text-[#111318] whitespace-nowrap">
                                {p.ticker}
                                {p.isSubject && (
                                  <span className="ml-1.5 px-1.5 py-0.5 rounded bg-[#17191F] text-[#C5F500] text-[9px] font-black uppercase">
                                    Selected
                                  </span>
                                )}
                              </td>
                              <td className="py-2.5 px-3.5 font-semibold text-gray-600 max-w-[140px] truncate">
                                {p.company_name}
                              </td>
                              <td className="py-2.5 px-3.5 font-bold text-[#111318] whitespace-nowrap">
                                {p.pe_ratio != null ? `${Number(p.pe_ratio).toFixed(1)}x` : 'N/A'}
                              </td>
                              <td className="py-2.5 px-3.5 font-bold text-[#111318] whitespace-nowrap">
                                {p.price_to_book != null ? `${Number(p.price_to_book).toFixed(1)}x` : 'N/A'}
                              </td>
                              <td className="py-2.5 px-3.5 font-bold text-emerald-700 whitespace-nowrap">
                                {p.roe != null ? `${(Number(p.roe) * 100).toFixed(1)}%` : 'N/A'}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                )}
              </div>
            )}

            {/* Key Findings & Concise Interpretations Side by Side */}
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 items-start">
              {Array.isArray(fundamental.key_findings) && fundamental.key_findings.length > 0 && (
                <div className="space-y-2">
                  <h4 className="text-[11px] font-black text-gray-400 uppercase tracking-wider">
                    Key Fundamental Findings
                  </h4>
                  <ul className="space-y-2">
                    {fundamental.key_findings.slice(0, 4).map((f, i) => (
                      <li
                        key={i}
                        className="p-3 rounded-xl bg-gray-50/75 border border-gray-100 flex items-start gap-2.5 text-xs text-gray-700 font-medium leading-relaxed"
                      >
                        <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
                        <span>{f}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              <div className="space-y-3">
                {fundamental.analysis && (
                  <div className="p-4 rounded-2xl bg-gray-50/75 border border-gray-100 text-xs text-gray-700 leading-relaxed whitespace-pre-line">
                    <span className="text-[10px] font-black uppercase tracking-wider text-gray-400 block mb-1">
                      Specialist Financial Analysis
                    </span>
                    {fundamental.analysis}
                  </div>
                )}
                {secB.ai_interpretation && (
                  <div className="p-4 rounded-2xl bg-indigo-50/60 border border-indigo-100 text-xs text-indigo-950 leading-relaxed">
                    <span className="text-[10px] font-black uppercase tracking-wider text-indigo-700 block mb-1">
                      AI-Generated Financial Interpretation
                    </span>
                    {secB.ai_interpretation}
                  </div>
                )}
              </div>
            </div>

            {/* Visible Secondary Financial Metrics Strip (Preserving Bank Not-Applicable Rules) */}
            <div className="space-y-2">
              <h4 className="text-[11px] font-black text-gray-400 uppercase tracking-wider">
                Additional Financial &amp; Liquidity Metrics
              </h4>
              <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-5 gap-2.5">
                {secondaryFinancialMetrics.map((m) => {
                  const formattedVal = formatMetricValue(m);
                  const isMuted = formattedVal === 'Not Applicable' || formattedVal === 'Unavailable';
                  return (
                    <div key={m.key} className="p-2.5 rounded-xl bg-gray-50/75 border border-gray-100 text-xs">
                      <span className="text-gray-400 font-bold flex items-center text-[10px]">
                        <span className="truncate">{m.label}</span>
                        {m.help && (
                          <MetricHelpTip
                            topic={m.help}
                            align={m.align || 'center'}
                            valueLabel={`${m.label}: ${formattedVal}`}
                          />
                        )}
                      </span>
                      <span
                        className={`font-black text-xs mt-0.5 block truncate ${
                          isMuted ? 'text-gray-500 font-bold' : 'text-[#111318]'
                        }`}
                      >
                        {formattedVal}
                      </span>
                    </div>
                  );
                })}
              </div>
            </div>

            {((Array.isArray(fundamental.key_findings) && fundamental.key_findings.length > 4) ||
              (Array.isArray(fundamental.warnings_and_limitations) &&
                fundamental.warnings_and_limitations.length > 0)) && (
              <CollapsiblePanel title="Additional Valuation Notes & Accounting Caveats">
                {Array.isArray(fundamental.key_findings) && fundamental.key_findings.length > 4 && (
                  <div className="space-y-1.5 text-xs text-gray-700">
                    {fundamental.key_findings.slice(4).map((f, i) => (
                      <div key={i}>• {f}</div>
                    ))}
                  </div>
                )}

                {Array.isArray(fundamental.warnings_and_limitations) &&
                  fundamental.warnings_and_limitations.length > 0 && (
                    <div className="p-3 rounded-xl bg-amber-50/70 border border-amber-200/80 space-y-1 text-xs text-amber-800">
                      <div className="font-black text-amber-900 uppercase tracking-wider text-[10px] flex items-center gap-1.5">
                        <AlertTriangle className="w-3.5 h-3.5 text-amber-700" />
                        <span>Valuation Warnings &amp; Accounting Notes</span>
                      </div>
                      {fundamental.warnings_and_limitations.map((w, i) => (
                        <div key={i}>• {w}</div>
                      ))}
                    </div>
                  )}
              </CollapsiblePanel>
            )}
          </SectionCard>
        )}

        {/* AGENT 3: TECHNICAL ANALYSIS AGENT ONLY (Chart-Focused) */}
        {selectedAgent === 'technical' && (
          <SectionCard
            tag="Technical Analysis Agent"
            title={`Price Charts, Volume, Moving Averages & Indicators for ${report.ticker}`}
          >
            {/* Compact Primary Indicators Strip */}
            <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-2.5 text-xs">
              <div className="p-3 rounded-xl bg-gray-50 border border-gray-100">
                <span className="text-gray-400 font-bold block text-[11px]">Trend Direction</span>
                <span className="font-black text-xs sm:text-sm text-[#111318] mt-0.5 block">
                  {technical.trend_direction || 'Unavailable'}
                </span>
              </div>
              <div className="p-3 rounded-xl bg-[#17191F] border border-white/10">
                <span className="text-gray-300 font-bold flex items-center text-[11px]">
                  RSI-14 <MetricHelpTip topic="rsi_14" onDark />
                </span>
                <span className="font-black text-sm text-[#C5F500] mt-0.5 block">
                  {technicalSup.rsi_14 != null ? technicalSup.rsi_14.toFixed(1) : 'Unavailable'}
                </span>
              </div>
              <div className="p-3 rounded-xl bg-[#17191F] text-white border border-white/10">
                <span className="text-gray-300 font-bold flex items-center text-[11px]">
                  MACD <MetricHelpTip topic="macd" onDark />
                </span>
                <span className="font-black text-xs sm:text-sm text-[#C5F500] mt-0.5 block truncate">
                  {technicalSup.macd_line != null && technicalSup.macd_signal != null
                    ? `${technicalSup.macd_line.toFixed(2)} / ${technicalSup.macd_signal.toFixed(2)}`
                    : 'Unavailable'}
                </span>
              </div>
              <div className="p-3 rounded-xl bg-gray-50 border border-gray-100">
                <span className="text-gray-400 font-bold flex items-center text-[11px]">
                  SMA 50 / 200 <MetricHelpTip topic="sma" />
                </span>
                <span className="font-black text-xs text-[#111318] mt-0.5 block truncate">
                  {technicalSup.sma_50 ? `${currSymbol}${technicalSup.sma_50.toFixed(0)}` : 'N/A'} /{' '}
                  {technicalSup.sma_200 ? `${currSymbol}${technicalSup.sma_200.toFixed(0)}` : 'N/A'}
                </span>
              </div>
              <div className="p-3 rounded-xl bg-gray-50 border border-gray-100">
                <span className="text-gray-400 font-bold flex items-center text-[11px]">
                  EMA 12 / 26 <MetricHelpTip topic="ema" />
                </span>
                <span className="font-black text-xs text-[#111318] mt-0.5 block truncate">
                  {technicalSup.ema_12 != null && technicalSup.ema_26 != null
                    ? `${currSymbol}${technicalSup.ema_12.toFixed(0)} / ${currSymbol}${technicalSup.ema_26.toFixed(0)}`
                    : 'Unavailable'}
                </span>
              </div>
              <div className="p-3 rounded-xl bg-gray-50 border border-gray-100">
                <span className="text-gray-400 font-bold flex items-center text-[11px]">
                  Volatility <MetricHelpTip topic="volatility" />
                </span>
                <span className="font-black text-xs sm:text-sm text-[#111318] mt-0.5 block">
                  {technicalSup.annualized_volatility_pct != null
                    ? `${technicalSup.annualized_volatility_pct.toFixed(2)}%`
                    : 'Unavailable'}
                </span>
              </div>
              <div className="p-3 rounded-xl bg-gray-50 border border-gray-100">
                <span className="text-gray-400 font-bold flex items-center text-[11px]">
                  Supp / Res <MetricHelpTip topic="support_resistance" align="right" />
                </span>
                <span className="font-black text-xs mt-0.5 block truncate">
                  <span className="text-emerald-700">
                    {technical.key_support ? `${currSymbol}${technical.key_support.toFixed(0)}` : 'N/A'}
                  </span>
                  {' / '}
                  <span className="text-rose-700">
                    {technical.key_resistance ? `${currSymbol}${technical.key_resistance.toFixed(0)}` : 'N/A'}
                  </span>
                </span>
              </div>
            </div>

            {/* Compact Chart & Indicator Reading Summary */}
            <div className="grid grid-cols-1 md:grid-cols-3 gap-2.5 text-[11px] text-gray-700">
              <div className="p-3 rounded-xl bg-gray-50/90 border border-gray-100">
                <span className="text-[10px] font-black uppercase text-gray-400 block mb-0.5">
                  Trend &amp; Moving-Average Alignment
                </span>
                <span>
                  {technical.trend_direction || 'Neutral'} posture
                  {currentPrice != null && technicalSup.sma_50 != null
                    ? currentPrice >= technicalSup.sma_50
                      ? ' — price holds above SMA-50.'
                      : ' — price trades below SMA-50.'
                    : '.'}
                  {activeCrossSignal ? ` (${activeCrossSignal})` : ''}
                </span>
              </div>
              <div className="p-3 rounded-xl bg-gray-50/90 border border-gray-100">
                <span className="text-[10px] font-black uppercase text-gray-400 block mb-0.5">
                  RSI &amp; MACD Momentum
                </span>
                <span>
                  RSI-14{' '}
                  {technicalSup.rsi_14 != null
                    ? technicalSup.rsi_14 >= 70
                      ? `(${technicalSup.rsi_14.toFixed(1)}, Overbought)`
                      : technicalSup.rsi_14 <= 30
                      ? `(${technicalSup.rsi_14.toFixed(1)}, Oversold)`
                      : `(${technicalSup.rsi_14.toFixed(1)}, Neutral zone)`
                    : 'unavailable'}
                  {technicalSup.macd_line != null && technicalSup.macd_signal != null
                    ? technicalSup.macd_line >= technicalSup.macd_signal
                      ? '; MACD above Signal.'
                      : '; MACD below Signal.'
                    : '.'}
                </span>
              </div>
              <div className="p-3 rounded-xl bg-gray-50/90 border border-gray-100">
                <span className="text-[10px] font-black uppercase text-gray-400 block mb-0.5">
                  Volume &amp; Signal Bias
                </span>
                <span>
                  Momentum state: <strong className="text-[#111318]">{technical.momentum_state || 'Neutral'}</strong> •{' '}
                  Latest volume {formatSupportingMetric('volume', latestVolume, report.ticker, explicitCurrency)}.
                </span>
              </div>
            </div>

            {/* Central Interactive Price Chart + Two-Column Sub-Charts & Short Technical Signals */}
            <div className="w-full">
              <StockCharts
                ohlcvHistory={ohlcvList}
                ticker={report.ticker}
                currency={technicalSup.currency || explicitCurrency}
                supportLevel={technical.key_support}
                resistanceLevel={technical.key_resistance}
                extraSubChartSlot={
                  <div className="h-full p-4 rounded-2xl bg-gray-50/70 border border-gray-100 space-y-2.5 flex flex-col justify-between">
                    <div className="space-y-2">
                      <div className="flex items-center justify-between gap-2 text-[11px]">
                        <span className="font-black text-[#111318] uppercase tracking-wider">
                          Key Technical Signals
                        </span>
                        {technical.momentum_state && (
                          <span className="px-2 py-0.5 rounded-full bg-white border border-gray-200 text-[10px] font-black text-gray-700">
                            {technical.momentum_state}
                          </span>
                        )}
                      </div>
                      {Array.isArray(technical.key_findings) && technical.key_findings.length > 0 ? (
                        <ul className="space-y-1.5">
                          {technical.key_findings.slice(0, 4).map((f, i) => (
                            <li
                              key={i}
                              className="flex items-start gap-2 text-xs text-gray-700 font-medium leading-snug"
                            >
                              <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600 shrink-0 mt-0.5" />
                              <span>{f}</span>
                            </li>
                          ))}
                        </ul>
                      ) : (
                        <p className="text-xs text-gray-500">No discrete technical signals flagged.</p>
                      )}
                    </div>

                    {technicalSup.ema_20 != null && technicalSup.ema_50 != null && (
                      <div className="pt-2 border-t border-gray-200/70 flex items-center justify-between text-[11px] text-gray-500">
                        <span className="font-bold">EMA-20 / EMA-50:</span>
                        <span className="font-black text-[#111318]">
                          {currSymbol}{technicalSup.ema_20.toFixed(2)} / {currSymbol}{technicalSup.ema_50.toFixed(2)}
                        </span>
                      </div>
                    )}
                  </div>
                }
              />
            </div>

            {/* Visible Technical Signal Explanations & Conditions */}
            {Array.isArray(technical.detected_conditions || technicalSup.detected_conditions) &&
              (technical.detected_conditions || technicalSup.detected_conditions).length > 0 && (
                <div className="flex flex-wrap items-center gap-1.5">
                  {(technical.detected_conditions || technicalSup.detected_conditions).map((cond, idx) => (
                    <span
                      key={idx}
                      className="px-2.5 py-0.5 rounded-full bg-purple-50 text-purple-800 border border-purple-200 text-[11px] font-bold"
                    >
                      {cond}
                    </span>
                  ))}
                </div>
              )}

            {(technical.analysis || secC.ai_interpretation) && (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5">
                {technical.analysis && (
                  <div className="p-4 rounded-2xl bg-gray-50/75 border border-gray-100 text-xs text-gray-700 leading-relaxed whitespace-pre-line">
                    <span className="text-[10px] font-black uppercase tracking-wider text-gray-400 block mb-1">
                      Specialist Technical Analysis
                    </span>
                    {technical.analysis}
                  </div>
                )}
                {secC.ai_interpretation && (
                  <div className="p-4 rounded-2xl bg-indigo-50/60 border border-indigo-100 text-xs text-indigo-950 leading-relaxed">
                    <span className="text-[10px] font-black uppercase tracking-wider text-indigo-700 block mb-1">
                      AI-Generated Technical Interpretation
                    </span>
                    {secC.ai_interpretation}
                  </div>
                )}
              </div>
            )}

            {Array.isArray(technical.warnings_and_limitations) &&
              technical.warnings_and_limitations.length > 0 && (
                <CollapsiblePanel title="Technical Indicator Caveats" badge={technical.warnings_and_limitations.length}>
                  <div className="p-3 rounded-xl bg-amber-50/70 border border-amber-200/80 space-y-1 text-xs text-amber-800">
                    {technical.warnings_and_limitations.map((w, i) => (
                      <div key={i}>• {w}</div>
                    ))}
                  </div>
                </CollapsiblePanel>
              )}
          </SectionCard>
        )}

        {/* AGENT 4: SENTIMENT ANALYSIS AGENT ONLY */}
        {selectedAgent === 'sentiment' && (
          <SectionCard
            tag="Sentiment Analysis Agent"
            title={`Media Sentiment, Catalysts & Corporate Events for ${report.ticker}`}
          >
            {/* 6 Compact Summary Cards */}
            <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2.5 text-xs">
              <div className="p-3 rounded-2xl bg-gray-50 border border-gray-100 space-y-0.5">
                <span className="text-gray-400 font-bold block text-[11px]">Overall Sentiment</span>
                <span className="font-black text-sm text-[#111318] block">
                  {sentiment.sentiment_label?.replace('_', ' ') || 'Unavailable'}
                </span>
              </div>
              <div className="p-3 rounded-2xl bg-[#17191F] border border-white/10 space-y-0.5">
                <span className="text-gray-300 font-bold flex items-center text-[11px]">
                  Sentiment Score <MetricHelpTip topic="sentiment_score" onDark category="Calculated Metric" />
                </span>
                <span className="font-black text-sm text-[#C5F500] block">
                  {sentiment.sentiment_score !== undefined && sentiment.sentiment_score !== null
                    ? `${sentiment.sentiment_score > 0 ? '+' : ''}${sentiment.sentiment_score.toFixed(2)}`
                    : 'Unavailable'}
                </span>
              </div>
              <div className="p-3 rounded-2xl bg-gray-50 border border-gray-100 space-y-0.5">
                <span className="text-gray-400 font-bold block text-[11px]">Analysed</span>
                <span className="font-black text-sm text-[#111318] block">
                  {sentiment.news_sample_size || articles.length || 0} articles
                </span>
              </div>
              <div className="p-3 rounded-2xl bg-[#E8F8EA] border border-[#C3E6CB] space-y-0.5">
                <span className="text-[#1E7E34] font-bold block text-[11px]">Positive</span>
                <span className="font-black text-sm text-[#1E7E34] block">{sentPositiveCount}</span>
              </div>
              <div className="p-3 rounded-2xl bg-rose-50/80 border border-rose-200/80 space-y-0.5">
                <span className="text-rose-700 font-bold block text-[11px]">Negative</span>
                <span className="font-black text-sm text-rose-700 block">{sentNegativeCount}</span>
              </div>
              <div className="p-3 rounded-2xl bg-gray-50 border border-gray-100 space-y-0.5">
                <span className="text-gray-400 font-bold block text-[11px]">
                  {upcomingEarningsLabel ? 'Next Earnings' : 'Neutral Articles'}
                </span>
                <span className="font-black text-xs sm:text-sm text-[#111318] block truncate" title={upcomingEarningsLabel || 'Neutral count'}>
                  {upcomingEarningsLabel || sentNeutralCount}
                </span>
              </div>
            </div>

            {/* 2-Column Positive vs Negative Catalysts */}
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5">
              <div className="p-4 rounded-2xl bg-[#E8F8EA]/75 border border-[#C3E6CB] space-y-2">
                <h4 className="text-[11px] font-black text-[#1E7E34] uppercase tracking-wider flex items-center gap-1.5">
                  <CheckCircle2 className="w-3.5 h-3.5 text-[#1E7E34]" />
                  <span>Positive Catalysts</span>
                </h4>
                {sentiment.positive_catalysts && sentiment.positive_catalysts.length > 0 ? (
                  <ul className="space-y-1 text-xs text-gray-700 font-medium">
                    {sentiment.positive_catalysts.map((c, i) => (
                      <li key={i}>• {c}</li>
                    ))}
                  </ul>
                ) : (
                  <p className="text-xs text-gray-500 italic">No positive catalysts flagged.</p>
                )}
              </div>

              <div className="p-4 rounded-2xl bg-rose-50/70 border border-rose-200/80 space-y-2">
                <h4 className="text-[11px] font-black text-rose-800 uppercase tracking-wider flex items-center gap-1.5">
                  <AlertTriangle className="w-3.5 h-3.5 text-rose-600" />
                  <span>Negative Catalysts &amp; Concerns</span>
                </h4>
                {sentiment.negative_concerns && sentiment.negative_concerns.length > 0 ? (
                  <ul className="space-y-1 text-xs text-gray-700 font-medium">
                    {sentiment.negative_concerns.map((c, i) => (
                      <li key={i}>• {c}</li>
                    ))}
                  </ul>
                ) : (
                  <p className="text-xs text-gray-500 italic">No negative concerns flagged.</p>
                )}
              </div>
            </div>

            {/* Mixed Sentiment Explanation & Corporate Events */}
            {(sentiment.conflicting_news_detected ||
              (sentPositiveCount > 0 && sentNegativeCount > 0) ||
              upcomingEarningsLabel ||
              (sentiment.uncertainty_flags && sentiment.uncertainty_flags.length > 0)) && (
              <div className="p-3.5 rounded-2xl bg-amber-50/55 border border-amber-200/80 space-y-1.5 text-xs text-amber-950">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-black text-[11px] uppercase tracking-wider">
                    {sentiment.conflicting_news_detected || (sentPositiveCount > 0 && sentNegativeCount > 0)
                      ? 'Mixed Sentiment & Polarity Balance'
                      : 'Corporate Event Context'}
                  </span>
                  {upcomingEarningsLabel && (
                    <span className="px-2 py-0.5 rounded-full bg-white border border-amber-200 text-[10px] font-bold">
                      Next Earnings: {upcomingEarningsLabel}
                    </span>
                  )}
                </div>
                {(sentiment.conflicting_news_detected || (sentPositiveCount > 0 && sentNegativeCount > 0)) && (
                  <p className="text-[11px] leading-snug">
                    Both positive ({sentPositiveCount}) and negative ({sentNegativeCount}) articles are present, so opposing headlines partially offset each other in the aggregate polarity score.
                  </p>
                )}
                {(sentiment.uncertainty_flags || []).map((flag, i) => (
                  <div key={i} className="text-[11px]">• {flag}</div>
                ))}
              </div>
            )}

            {/* Sentiment Headlines with Recency, Source Category, Event Impact & Clickable Links */}
            {articles.length > 0 && (
              <div className="space-y-2">
                <div className="flex items-center justify-between gap-2">
                  <h4 className="text-[11px] font-black text-gray-400 uppercase tracking-wider">
                    Analysed Headlines &amp; Event Impact ({articles.length})
                  </h4>
                  {articles.length > 4 && (
                    <button
                      type="button"
                      onClick={() => setSentimentHeadlinesExpanded((prev) => !prev)}
                      className="text-xs font-black text-[#111318] hover:text-emerald-700 underline underline-offset-2 cursor-pointer"
                    >
                      {sentimentHeadlinesExpanded ? 'Show Top 4' : `View All (${articles.length})`}
                    </button>
                  )}
                </div>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
                  {(sentimentHeadlinesExpanded ? articles : articles.slice(0, 4)).map((art, idx) => {
                    const href = art.url || art.link;
                    const sRaw = String(art.sentiment || 'NEUTRAL').toUpperCase();
                    const sLabel =
                      sRaw === 'BULLISH' || sRaw === 'POSITIVE'
                        ? 'POSITIVE'
                        : sRaw === 'BEARISH' || sRaw === 'NEGATIVE'
                        ? 'NEGATIVE'
                        : 'NEUTRAL';
                    const pillCls =
                      sLabel === 'POSITIVE'
                        ? 'bg-[#E8F8EA] text-[#1E7E34] border-[#C3E6CB]'
                        : sLabel === 'NEGATIVE'
                        ? 'bg-rose-50 text-rose-700 border-rose-200'
                        : 'bg-gray-100 text-gray-600 border-gray-200';
                    const sourceRel = art.source_type
                      ? String(art.source_type).replace(/_/g, ' ')
                      : 'Financial Press';
                    const pubDate = art.published_at ? String(art.published_at).slice(0, 10) : null;
                    return (
                      <div
                        key={idx}
                        className="p-3 rounded-xl bg-gray-50/85 border border-gray-100 flex flex-col justify-between gap-2 text-xs"
                      >
                        <div className="space-y-1">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <span className={`px-2 py-0.5 rounded-full text-[9px] font-black border ${pillCls}`}>
                              {sLabel}
                            </span>
                            <span className="px-2 py-0.5 rounded-full text-[9px] font-bold bg-indigo-50 text-indigo-700 border border-indigo-200">
                              {sourceRel}
                            </span>
                            {art.event_category && art.event_category !== 'GENERAL' && (
                              <span className="px-2 py-0.5 rounded-full text-[9px] font-black bg-blue-50 text-blue-700 border border-blue-200">
                                Impact: {String(art.event_category).replace(/_/g, ' ')}
                              </span>
                            )}
                          </div>
                          <div className="font-bold text-[#111318] leading-snug break-words">
                            {art.title || 'Untitled Article'}
                          </div>
                        </div>
                        <div className="flex items-center justify-between gap-2 pt-1 border-t border-gray-200/60 text-[10px] text-gray-500">
                          <span className="truncate">
                            {art.publisher || 'Publisher'} • {pubDate || 'Date unavailable'}
                          </span>
                          {href && (
                            <a
                              href={href}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="inline-flex items-center gap-1 font-black text-[#111318] hover:text-emerald-700 shrink-0"
                            >
                              <span>Source</span>
                              <ExternalLink className="w-3 h-3" />
                            </a>
                          )}
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>
            )}

            {/* Concise Specialist vs AI Interpretation */}
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5">
              {sentiment.analysis && (
                <div className="p-4 rounded-2xl bg-gray-50/75 border border-gray-100 text-xs text-gray-700 leading-relaxed whitespace-pre-line">
                  <span className="text-[10px] font-black uppercase tracking-wider text-gray-400 block mb-1">
                    Specialist Sentiment Analysis
                  </span>
                  {sentiment.analysis}
                </div>
              )}
              {secD.ai_interpretation && (
                <div className="p-4 rounded-2xl bg-indigo-50/60 border border-indigo-100 text-xs text-indigo-950 leading-relaxed">
                  <span className="text-[10px] font-black uppercase tracking-wider text-indigo-700 block mb-1">
                    AI-Generated Sentiment Interpretation
                  </span>
                  {secD.ai_interpretation}
                </div>
              )}
            </div>

            {Array.isArray(sentiment.key_findings) && sentiment.key_findings.length > 0 && (
              <div className="space-y-2">
                <h4 className="text-[11px] font-black text-gray-400 uppercase tracking-wider">
                  Key Sentiment Findings
                </h4>
                <ul className="grid grid-cols-1 md:grid-cols-2 gap-2 text-xs text-gray-700">
                  {sentiment.key_findings.map((f, i) => (
                    <li
                      key={i}
                      className="p-3 rounded-xl bg-gray-50/75 border border-gray-100 flex items-start gap-2 leading-relaxed"
                    >
                      <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600 shrink-0 mt-0.5" />
                      <span>{f}</span>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </SectionCard>
        )}

        {/* AGENT 5: RISK ANALYSIS AGENT ONLY */}
        {selectedAgent === 'risk' && (
          <SectionCard
            tag="Risk Analysis Agent"
            title={`Risk Severity, Volatility, Drawdown & Downside Scenarios for ${report.ticker}`}
          >
            {/* 5 Compact Primary Metrics */}
            <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-2.5 text-xs">
              <div className="p-3.5 rounded-2xl bg-gray-50 border border-gray-100 space-y-0.5">
                <span className="text-gray-400 font-bold block text-[11px]">Risk Classification</span>
                <span className="font-black text-sm text-[#111318] block">
                  {risk.risk_level || 'Unavailable'}
                </span>
              </div>
              <div className="p-3.5 rounded-2xl bg-[#17191F] border border-white/10 space-y-0.5">
                <span className="text-gray-300 font-bold flex items-center text-[11px]">
                  Risk Severity Score <MetricHelpTip topic="risk_severity" onDark />
                </span>
                <span className="font-black text-base text-[#C5F500] block">
                  {risk.risk_score !== undefined && risk.risk_score !== null
                    ? `${risk.risk_score.toFixed(1)} / 10`
                    : 'Unavailable'}
                </span>
              </div>
              <div className="p-3.5 rounded-2xl bg-gray-50 border border-gray-100 space-y-0.5">
                <span className="text-gray-400 font-bold flex items-center text-[11px]">
                  Annualized Volatility <MetricHelpTip topic="volatility" />
                </span>
                <span className="font-black text-sm text-[#111318] block">
                  {(risk.historical_volatility_pct ?? risk.supporting_data?.historical_volatility_pct) != null
                    ? `${Number(risk.historical_volatility_pct ?? risk.supporting_data?.historical_volatility_pct).toFixed(2)}%`
                    : 'Unavailable'}
                </span>
              </div>
              <div className="p-3.5 rounded-2xl bg-gray-50 border border-gray-100 space-y-0.5">
                <span className="text-gray-400 font-bold flex items-center text-[11px]">
                  Max Drawdown <MetricHelpTip topic="max_drawdown" />
                </span>
                <span className="font-black text-sm text-rose-700 block">
                  {(risk.max_drawdown_pct ?? risk.supporting_data?.max_drawdown_pct) != null
                    ? `${Number(risk.max_drawdown_pct ?? risk.supporting_data?.max_drawdown_pct).toFixed(2)}%`
                    : 'Unavailable'}
                </span>
              </div>
              <div className="p-3.5 rounded-2xl bg-gray-50 border border-gray-100 space-y-0.5">
                <span className="text-gray-400 font-bold block text-[11px]">Cross-Agent Conflicts</span>
                <span className="font-black text-sm text-[#111318] block">
                  {detectedConflicts.length} flagged
                </span>
              </div>
            </div>

            {/* Scenario Modeling: 3 Compact Comparison Cards */}
            {risk.scenarios && Object.keys(risk.scenarios).length > 0 && (
              <div className="space-y-2">
                <h4 className="text-[11px] font-black text-gray-400 uppercase tracking-wider">
                  12-Month Scenario Modeling
                </h4>
                <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                  {['base_case', 'bear_case', 'severe_stress_case'].map((key) => {
                    const sc = risk.scenarios[key];
                    if (!sc) return null;
                    const isStress = key === 'severe_stress_case';
                    const isBear = key === 'bear_case';
                    return (
                      <div
                        key={key}
                        className={`p-3.5 rounded-2xl border text-xs space-y-1.5 ${
                          isStress
                            ? 'bg-rose-50/70 border-rose-200'
                            : isBear
                            ? 'bg-amber-50/70 border-amber-200'
                            : 'bg-emerald-50/60 border-emerald-200'
                        }`}
                      >
                        <div className="font-black text-[#111318] uppercase tracking-wider text-[10px] flex items-center">
                          <span>{sc.label}</span>
                          <MetricHelpTip topic={key} align={isStress ? 'right' : 'left'} />
                        </div>
                        <div className="text-base font-black text-[#111318]">
                          {sc.projected_price != null ? `${currSymbol}${Number(sc.projected_price).toFixed(2)}` : 'N/A'}{' '}
                          <span className={`text-xs font-bold ${sc.expected_return_pct >= 0 ? 'text-emerald-700' : 'text-rose-700'}`}>
                            ({sc.expected_return_pct >= 0 ? '+' : ''}{sc.expected_return_pct}%)
                          </span>
                        </div>
                        <p className="text-[11px] text-gray-700 leading-relaxed">{sc.drivers}</p>
                      </div>
                    );
                  })}
                </div>
              </div>
            )}

            {/* 2-Column Primary Risk Factors & Sector-Specific Risks */}
            {(risk.primary_risk_factors?.length > 0 || risk.sector_risks?.length > 0) && (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5">
                {risk.primary_risk_factors?.length > 0 && (
                  <div className="p-4 rounded-2xl bg-gray-50/80 border border-gray-100 space-y-2 text-xs">
                    <h4 className="font-black text-[#111318] uppercase tracking-wider text-[10px]">
                      Primary Downside Risk Factors
                    </h4>
                    <ul className="space-y-1.5 text-gray-700">
                      {risk.primary_risk_factors.slice(0, 4).map((rf, i) => (
                        <li key={i} className="flex items-start gap-2">
                          <span className="w-1.5 h-1.5 rounded-full bg-rose-500 shrink-0 mt-1.5" />
                          <span>{rf}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                {risk.sector_risks?.length > 0 && (
                  <div className="p-4 rounded-2xl bg-gray-50/80 border border-gray-100 space-y-2 text-xs">
                    <h4 className="font-black text-[#111318] uppercase tracking-wider text-[10px]">
                      Sector-Specific Risks
                    </h4>
                    <ul className="space-y-1.5 text-gray-700">
                      {risk.sector_risks.map((sr, i) => (
                        <li key={i}>• {sr}</li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>
            )}

            {/* Measurable Historical Downside vs Modeled Scenario Assumptions */}
            <div className="grid grid-cols-1 md:grid-cols-3 gap-2.5 text-[11px] text-gray-700">
              <div className="p-3 rounded-xl bg-gray-50/90 border border-gray-100">
                <span className="text-[10px] font-black uppercase text-gray-400 block mb-0.5">
                  Measurable Historical Downside
                </span>
                <span>
                  Volatility and Maximum Drawdown measure observed past price dispersion across the selected trading window.
                </span>
              </div>
              <div className="p-3 rounded-xl bg-gray-50/90 border border-gray-100">
                <span className="text-[10px] font-black uppercase text-gray-400 block mb-0.5">
                  Modeled Scenarios (Not Guarantees)
                </span>
                <span>
                  Base, Bearish, and Severe Stress outcomes represent conditional sensitivity paths rather than guaranteed target prices.
                </span>
              </div>
              <div className="p-3 rounded-xl bg-gray-50/90 border border-gray-100">
                <span className="text-[10px] font-black uppercase text-gray-400 block mb-0.5">
                  Qualitative Risk Drivers
                </span>
                <span>
                  Sector-specific exposures and cross-agent conflicts ({detectedConflicts.length} logged) add qualitative caution beyond price history.
                </span>
              </div>
            </div>

            {/* Calculated Risk Assessment vs AI Risk Interpretation */}
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5">
              {risk.analysis && (
                <div className="p-4 rounded-2xl bg-gray-50/75 border border-gray-100 text-xs text-gray-700 leading-relaxed whitespace-pre-line">
                  <span className="text-[10px] font-black uppercase tracking-wider text-gray-400 block mb-1">
                    Calculated Risk Assessment
                  </span>
                  {risk.analysis}
                </div>
              )}

              {secE.ai_interpretation && (
                <div className="p-4 rounded-2xl bg-indigo-50/60 border border-indigo-100 text-xs text-indigo-950 leading-relaxed">
                  <span className="text-[10px] font-black uppercase tracking-wider text-indigo-700 block mb-1">
                    AI-Generated Risk Interpretation
                  </span>
                  {secE.ai_interpretation}
                </div>
              )}
            </div>

            {risk.bear_case_scenario && (
              <div className="p-3.5 rounded-2xl bg-rose-50/60 border border-rose-200/80 space-y-1">
                <h4 className="text-[10px] font-black text-rose-900 uppercase tracking-wider flex items-center gap-1.5">
                  <AlertTriangle className="w-3.5 h-3.5 text-rose-600" />
                  <span>Bear Case Stress Test Summary</span>
                </h4>
                <p className="text-xs text-rose-950 leading-relaxed font-medium">
                  {risk.bear_case_scenario}
                </p>
              </div>
            )}

            {risk.key_findings?.length > 0 && (
              <div className="space-y-2">
                <h4 className="text-[11px] font-black text-gray-400 uppercase tracking-wider">
                  Key Risk Findings
                </h4>
                <ul className="grid grid-cols-1 md:grid-cols-2 gap-2 text-xs text-gray-700">
                  {risk.key_findings.map((f, i) => (
                    <li
                      key={i}
                      className="p-3 rounded-xl bg-gray-50/75 border border-gray-100 flex items-start gap-2 leading-relaxed"
                    >
                      <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600 shrink-0 mt-0.5" />
                      <span>{f}</span>
                    </li>
                  ))}
                </ul>
              </div>
            )}

            {risk.primary_risk_factors?.length > 4 && (
              <CollapsiblePanel
                title="Additional Downside Risk Factors"
                badge={risk.primary_risk_factors.length - 4}
              >
                <ul className="space-y-1.5 text-xs text-gray-700">
                  {risk.primary_risk_factors.slice(4).map((rf, i) => (
                    <li key={i}>• {rf}</li>
                  ))}
                </ul>
              </CollapsiblePanel>
            )}
          </SectionCard>
        )}
      </div>

      {/* Export Modal */}
      {showExportModal && (
        <ExportModal
          sessionId={report.session_id}
          ticker={report.ticker}
          companyName={report.company_name}
          onClose={() => setShowExportModal(false)}
        />
      )}
    </div>
  );
}
