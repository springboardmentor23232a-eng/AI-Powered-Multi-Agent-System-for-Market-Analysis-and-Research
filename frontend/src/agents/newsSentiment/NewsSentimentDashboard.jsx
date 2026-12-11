import React, { useState, useEffect, useCallback, useRef } from 'react';
import {
  Newspaper,
  Search,
  RefreshCw,
  ExternalLink,
  Calendar,
  Building2,
  FileText,
  Sparkles,
  TrendingUp,
  BarChart3,
  AlertTriangle,
} from 'lucide-react';
import Spinner from '../../components/ui/Spinner';
import PDFExportButton from '../../components/ui/PDFExportButton';
import CompanyAutocompleteInput from '../../components/ui/CompanyAutocompleteInput';
import {
  fetchFinancialNews,
  fetchOfficialAnnouncements,
  fetchCorporateEvents,
  fetchFinancialDevelopments,
  fetchNewsSentimentClassification,
  fetchConflictsAndUncertainty,
} from './services/newsService';

const QUICK_TICKERS = ['INFY.NS', 'TCS.NS', 'AAPL', 'MSFT', 'NVDA', 'RELIANCE.NS'];
const DAY_OPTIONS = [7, 14, 30];
const LIMIT_OPTIONS = [10, 20, 30];

function formatPublishedDate(isoStr) {
  if (!isoStr) return 'Unavailable';
  try {
    const d = new Date(isoStr);
    if (Number.isNaN(d.getTime())) return isoStr;
    return d.toLocaleDateString('en-US', {
      year: 'numeric',
      month: 'short',
      day: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
    });
  } catch {
    return isoStr;
  }
}

const PUBLISHER_BRANDS = [
  { match: /reuters/i, label: 'Reuters', abbr: 'R', bg: 'bg-orange-600', text: 'text-white' },
  { match: /bloomberg/i, label: 'Bloomberg', abbr: 'B', bg: 'bg-slate-900', text: 'text-white' },
  { match: /cnbc/i, label: 'CNBC', abbr: 'CN', bg: 'bg-blue-700', text: 'text-white' },
  { match: /financial times|\bft\b/i, label: 'Financial Times', abbr: 'FT', bg: 'bg-amber-100', text: 'text-amber-900' },
  { match: /wall street journal|\bwsj\b/i, label: 'WSJ', abbr: 'WSJ', bg: 'bg-slate-800', text: 'text-white' },
  { match: /yahoo/i, label: 'Yahoo Finance', abbr: 'Y!', bg: 'bg-violet-700', text: 'text-white' },
  { match: /marketwatch/i, label: 'MarketWatch', abbr: 'MW', bg: 'bg-emerald-700', text: 'text-white' },
  { match: /seeking alpha/i, label: 'Seeking Alpha', abbr: 'SA', bg: 'bg-amber-600', text: 'text-white' },
  { match: /barron/i, label: "Barron's", abbr: 'BR', bg: 'bg-slate-700', text: 'text-white' },
  { match: /benzinga/i, label: 'Benzinga', abbr: 'BZ', bg: 'bg-blue-600', text: 'text-white' },
  { match: /sec\s*edgar|sec\.gov/i, label: 'SEC EDGAR', abbr: 'SEC', bg: 'bg-blue-900', text: 'text-white' },
  { match: /\bnse\b/i, label: 'NSE India', abbr: 'NSE', bg: 'bg-indigo-700', text: 'text-white' },
  { match: /\bbse\b/i, label: 'BSE India', abbr: 'BSE', bg: 'bg-blue-800', text: 'text-white' },
];

function PublisherBadge({ source }) {
  const raw = (source || '').trim();
  const brand = raw ? PUBLISHER_BRANDS.find((b) => b.match.test(raw)) : null;

  return (
    <div className="inline-flex items-center gap-2 min-w-0">
      {brand ? (
        <span
          className={`inline-flex h-6 min-w-[24px] px-1.5 items-center justify-center rounded-md text-[10px] font-bold tracking-tight shrink-0 ${brand.bg} ${brand.text}`}
          aria-hidden="true"
        >
          {brand.abbr}
        </span>
      ) : (
        <span
          className="inline-flex h-6 w-6 items-center justify-center rounded-md bg-slate-200 text-slate-700 shrink-0"
          aria-hidden="true"
        >
          <Newspaper className="h-3.5 w-3.5" />
        </span>
      )}
      <span className="text-xs font-semibold text-slate-900 truncate">
        {raw || 'Verified Source'}
      </span>
    </div>
  );
}

const CARD_SURFACE_CLASS =
  'bg-[#F4F7FB] border border-slate-200/90 rounded-[18px] shadow-[6px_6px_14px_#CBD2DF,-6px_-6px_14px_#FFFFFF] hover:shadow-[8px_8px_18px_#C3CBD9,-8px_-8px_18px_#FFFFFF] transition-shadow';

const TAB_LABELS = {
  news: 'financial news',
  announcements: 'official announcements',
  events: 'corporate events',
  developments: 'financial developments',
  classify: 'sentiment classifications',
  conflicts: 'conflicts & uncertainty analysis',
};

export default function NewsSentimentDashboard({ ticker, initialTicker = 'AAPL' } = {}) {
  const resolved = ticker || initialTicker || 'AAPL';
  const [activeTab, setActiveTab] = useState('news'); // 'news' | 'announcements'
  const [tickerInput, setTickerInput] = useState(resolved);
  const [activeTicker, setActiveTicker] = useState(resolved);
  const [days, setDays] = useState(7);
  const [limit, setLimit] = useState(20);

  const [data, setData] = useState(null);
  const [announcementsData, setAnnouncementsData] = useState(null);
  const [eventsData, setEventsData] = useState(null);
  const [developmentsData, setDevelopmentsData] = useState(null);
  const [sentimentData, setSentimentData] = useState(null);
  const [conflictsData, setConflictsData] = useState(null);
  const [devImportanceFilter, setDevImportanceFilter] = useState('All');
  const [devImpactFilter, setDevImpactFilter] = useState('All');
  const [sentimentFilter, setSentimentFilter] = useState('All');
  const [conflictStatusFilter, setConflictStatusFilter] = useState('All');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const reqSeqRef = useRef(0);

  const clearLoadedTabs = useCallback(() => {
    setData(null);
    setAnnouncementsData(null);
    setEventsData(null);
    setDevelopmentsData(null);
    setSentimentData(null);
    setConflictsData(null);
    setError(null);
  }, []);

  const selectTargetTicker = useCallback(
    (rawSym) => {
      const clean = (rawSym || '').trim().toUpperCase();
      if (!clean) return;
      setTickerInput(clean);
      if (clean !== activeTicker) {
        clearLoadedTabs();
        setActiveTicker(clean);
      }
    },
    [activeTicker, clearLoadedTabs]
  );

  const loadData = useCallback(async (tab, sym, lookbackDays, maxItems) => {
    const clean = (sym || '').trim().toUpperCase();
    if (!clean) return;
    const seq = ++reqSeqRef.current;
    setLoading(true);
    setError(null);
    try {
      if (tab === 'announcements') {
        const res = await fetchOfficialAnnouncements(clean, Math.max(lookbackDays, 30), maxItems);
        if (seq === reqSeqRef.current) setAnnouncementsData(res);
      } else if (tab === 'events') {
        const res = await fetchCorporateEvents(clean, Math.max(lookbackDays, 30), maxItems);
        if (seq === reqSeqRef.current) setEventsData(res);
      } else if (tab === 'developments') {
        const res = await fetchFinancialDevelopments(clean, Math.max(lookbackDays, 30), maxItems);
        if (seq === reqSeqRef.current) setDevelopmentsData(res);
      } else if (tab === 'classify') {
        const res = await fetchNewsSentimentClassification(clean, Math.max(lookbackDays, 30), maxItems);
        if (seq === reqSeqRef.current) setSentimentData(res);
      } else if (tab === 'conflicts') {
        const res = await fetchConflictsAndUncertainty(clean, Math.max(lookbackDays, 30), maxItems);
        if (seq === reqSeqRef.current) setConflictsData(res);
      } else {
        const res = await fetchFinancialNews(clean, lookbackDays, maxItems);
        if (seq === reqSeqRef.current) setData(res);
      }
    } catch (err) {
      if (seq !== reqSeqRef.current) return;
      setError(err.message || 'Failed to retrieve data.');
      if (tab === 'announcements') setAnnouncementsData(null);
      else if (tab === 'events') setEventsData(null);
      else if (tab === 'developments') setDevelopmentsData(null);
      else if (tab === 'classify') setSentimentData(null);
      else if (tab === 'conflicts') setConflictsData(null);
      else setData(null);
    } finally {
      if (seq === reqSeqRef.current) {
        setLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    loadData(activeTab, activeTicker, days, limit);
  }, [activeTab, activeTicker, days, limit, loadData]);

  const handleSubmit = (e) => {
    if (e && e.preventDefault) e.preventDefault();
    selectTargetTicker(tickerInput);
  };

  // Scope every tab payload strictly to the currently active ticker to prevent cross-ticker leakage
  const scopedData = data?.ticker === activeTicker ? data : null;
  const scopedAnnouncements = announcementsData?.ticker === activeTicker ? announcementsData : null;
  const scopedEvents = eventsData?.ticker === activeTicker ? eventsData : null;
  const scopedDevelopments = developmentsData?.ticker === activeTicker ? developmentsData : null;
  const scopedSentiment = sentimentData?.ticker === activeTicker ? sentimentData : null;
  const scopedConflicts = conflictsData?.ticker === activeTicker ? conflictsData : null;

  const articles = Array.isArray(scopedData?.articles) ? scopedData.articles : [];
  const announcements = Array.isArray(scopedAnnouncements?.announcements) ? scopedAnnouncements.announcements : [];
  const events = Array.isArray(scopedEvents?.events) ? scopedEvents.events : [];
  const developments = (Array.isArray(scopedDevelopments?.developments) ? scopedDevelopments.developments : []).filter((d) => {
    if (devImportanceFilter !== 'All' && d.importance_level !== devImportanceFilter) return false;
    if (devImpactFilter !== 'All' && d.impact_direction !== devImpactFilter) return false;
    return true;
  });
  const classifiedItems = (Array.isArray(scopedSentiment?.items) ? scopedSentiment.items : []).filter((it) => {
    if (sentimentFilter !== 'All' && it.sentiment_label !== sentimentFilter) return false;
    return true;
  });
  const conflictFindings = (Array.isArray(scopedConflicts?.findings) ? scopedConflicts.findings : []).filter((f) => {
    if (conflictStatusFilter !== 'All' && f.status !== conflictStatusFilter) return false;
    return true;
  });

  return (
    <div className="space-y-6 max-w-7xl mx-auto py-2" data-testid="news-sentiment-dashboard">
      {/* Header & Search Controls */}
      <div className={`${CARD_SURFACE_CLASS} p-5 flex flex-col gap-4`}>
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div className="flex items-start sm:items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-blue-50 text-blue-700 border border-blue-200 shrink-0">
              <Newspaper className="h-4.5 w-4.5" />
            </div>
            <div>
              <h1 className="text-base sm:text-lg font-bold text-[#0F172A] tracking-tight flex items-center gap-2 flex-wrap">
                <span>Financial News & Sentiment Agent</span>
                <span className="px-2 py-0.5 rounded-full text-[11px] font-mono font-semibold bg-emerald-100 text-emerald-800 border border-emerald-300">
                  MODULE 5 • ACTIVE
                </span>
              </h1>
              <p className="text-xs text-[#475569] font-medium mt-0.5">
                Financial news, official regulatory announcements, events, developments, sentiment & conflict analysis
              </p>
            </div>
          </div>

          <form onSubmit={handleSubmit} className="flex items-center gap-2 flex-wrap">
            <CompanyAutocompleteInput
              value={tickerInput}
              onChange={setTickerInput}
              onSelect={(item) => {
                selectTargetTicker(item.ticker);
              }}
              placeholder="Search company or ticker (e.g. Infosys, AAPL)"
              ariaLabel="News and Sentiment company or ticker search"
              inputClassName="input-base w-48 sm:w-56 py-2 px-3 text-xs font-mono text-[#0F172A] placeholder-[#64748B]"
            />
            <button
              type="submit"
              className="btn-primary py-2 px-3.5 text-xs font-semibold flex items-center gap-1.5"
            >
              <Search className="h-3.5 w-3.5" />
              <span>Search News</span>
            </button>
            <button
              type="button"
              onClick={() => loadData(activeTab, activeTicker, days, limit)}
              disabled={loading}
              title="Refresh"
              className="btn-secondary p-2 text-slate-700 disabled:opacity-50"
            >
              <RefreshCw className={`h-4 w-4 ${loading ? 'animate-spin text-blue-600' : ''}`} />
            </button>
            <PDFExportButton
              disabled={loading || !(scopedData || scopedAnnouncements || scopedEvents || scopedDevelopments || scopedSentiment || scopedConflicts)}
              buildReport={() => {
                const company =
                  scopedData?.company_name ||
                  scopedAnnouncements?.company_name ||
                  scopedEvents?.company_name ||
                  scopedDevelopments?.company_name ||
                  scopedSentiment?.company_name ||
                  scopedConflicts?.company_name ||
                  activeTicker;
                const allSections = [];
                const allSources = [];
                const seenSourceUrls = new Set();
                const allWarnings = [];

                const addSrc = (title, org, pub, url) => {
                  if (url && !seenSourceUrls.has(url)) {
                    seenSourceUrls.add(url);
                    allSources.push({ title, organization: org, published_at: pub, url });
                  }
                };

                if (scopedData?.articles?.length) {
                  allSections.push({
                    heading: `Financial News (${scopedData.articles.length} articles)`,
                    columns: ['Headline', 'Source', 'Published', 'Summary'],
                    rows: scopedData.articles.map((a) => {
                      addSrc(a.title, a.source, a.published_at, a.url);
                      return [a.title, a.source || 'Source', formatPublishedDate(a.published_at), a.summary || 'N/A'];
                    }),
                  });
                }
                if (scopedAnnouncements?.announcements?.length) {
                  allSections.push({
                    heading: `Official Company Announcements (${scopedAnnouncements.announcements.length})`,
                    columns: ['Title', 'Category', 'Organization', 'Published'],
                    rows: scopedAnnouncements.announcements.map((a) => {
                      addSrc(a.title, a.publishing_organization, a.published_at, a.source_url);
                      return [a.title, a.category, a.publishing_organization || 'Official', formatPublishedDate(a.published_at)];
                    }),
                  });
                }
                if (scopedEvents?.events?.length) {
                  allSections.push({
                    heading: `Corporate Events (${scopedEvents.events.length})`,
                    columns: ['Event', 'Category', 'Event Date', 'Summary'],
                    rows: scopedEvents.events.map((ev) => {
                      addSrc(
                        ev.event_title,
                        ev.source_type === 'official_announcement' ? 'Official Source' : 'Financial News',
                        ev.publication_date,
                        ev.source_url
                      );
                      return [
                        ev.event_title,
                        ev.category || 'Other significant corporate events',
                        ev.event_date || formatPublishedDate(ev.publication_date),
                        ev.summary || 'N/A',
                      ];
                    }),
                  });
                }
                if (scopedDevelopments?.developments?.length) {
                  allSections.push({
                    heading: `Financial Developments (${scopedDevelopments.developments.length})`,
                    columns: ['Development', 'Importance', 'Impact', 'Explanation'],
                    rows: scopedDevelopments.developments.map((d) => {
                      const devExplanation =
                        [d.classification_evidence, d.potential_financial_impact].filter(Boolean).join(' — ') ||
                        d.description ||
                        'N/A';
                      return [
                        d.development_title,
                        d.importance_level,
                        d.impact_direction,
                        devExplanation,
                      ];
                    }),
                  });
                }
                if (scopedSentiment?.items?.length) {
                  allSections.push({
                    heading: `Sentiment Classification (${scopedSentiment.positive_count} Pos / ${scopedSentiment.negative_count} Neg / ${scopedSentiment.neutral_count} Neu)`,
                    columns: ['Title', 'Sentiment', 'Score', 'Confidence', 'Explanation'],
                    rows: scopedSentiment.items.map((it) => {
                      if (it.is_low_confidence) allWarnings.push(`Low confidence sentiment on: ${it.title}`);
                      return [
                        it.title,
                        it.sentiment_label,
                        it.sentiment_score?.toFixed(2),
                        `${((it.confidence || 0) * 100).toFixed(0)}%`,
                        it.explanation || 'N/A',
                      ];
                    }),
                  });
                }
                if (scopedConflicts?.findings?.length) {
                  allSections.push({
                    heading: `Conflicts & Uncertainty (${scopedConflicts.conflicts_count} Conflicts / ${scopedConflicts.uncertainties_count} Uncertain)`,
                    columns: ['Related Event', 'Status', 'Confidence', 'Issue & Explanation'],
                    rows: scopedConflicts.findings.map((f) => {
                      allWarnings.push(`${f.status}: ${f.claim_or_issue}`);
                      return [f.related_event, f.status, f.confidence_level, `${f.claim_or_issue} — ${f.explanation}`];
                    }),
                  });
                }

                return {
                  title: 'News & Sentiment Intelligence Report',
                  sectionName: `Module 5 — Complete Loaded Intelligence (Active: ${activeTab})`,
                  ticker: activeTicker,
                  companyName: company,
                  period: `${days}d lookback`,
                  dataSource: scopedData?.provider_used || scopedAnnouncements?.provider_used || 'Finnhub / yfinance / SEC / NSE',
                  kpis: [
                    { label: 'Financial News Articles', value: scopedData?.articles?.length ?? 'Not loaded' },
                    { label: 'Official Announcements', value: scopedAnnouncements?.announcements?.length ?? 'Not loaded' },
                    { label: 'Corporate Events', value: scopedEvents?.events?.length ?? 'Not loaded' },
                    { label: 'Financial Developments', value: scopedDevelopments?.developments?.length ?? 'Not loaded' },
                    { label: 'Sentiment Breakdown', value: scopedSentiment ? `+${scopedSentiment.positive_count} / -${scopedSentiment.negative_count} / ~${scopedSentiment.neutral_count}` : 'Not loaded' },
                    { label: 'Conflicts / Uncertainties', value: scopedConflicts ? `${scopedConflicts.conflicts_count} / ${scopedConflicts.uncertainties_count}` : 'Not loaded' },
                  ],
                  sections: allSections,
                  sources: allSources.slice(0, 40),
                  warnings: allWarnings.slice(0, 15),
                };
              }}
            />
          </form>
        </div>

        {/* Quick Tickers + Lookback & Limit */}
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pt-3 border-t border-slate-300/70">
          <div className="flex items-center gap-1.5 flex-wrap">
            <span className="text-xs font-mono font-semibold text-[#475569] pr-1">QUICK TICKERS:</span>
            {QUICK_TICKERS.map((sym) => (
              <button
                key={sym}
                type="button"
                onClick={() => selectTargetTicker(sym)}
                className={`px-2.5 py-1 text-xs font-mono rounded-lg transition-colors ${
                  activeTicker === sym
                    ? 'bg-blue-600 text-white font-bold shadow-sm'
                    : 'neu-inset text-[#334155] font-medium hover:text-blue-700'
                }`}
              >
                {sym}
              </button>
            ))}
          </div>

          <div className="flex items-center gap-3 flex-wrap text-xs font-mono">
            <div className="flex items-center gap-1">
              <span className="text-[#475569] font-semibold">LOOKBACK:</span>
              {DAY_OPTIONS.map((d) => (
                <button
                  key={d}
                  type="button"
                  onClick={() => {
                    if (d !== days) {
                      clearLoadedTabs();
                      setDays(d);
                    }
                  }}
                  className={`px-2 py-0.5 rounded-lg transition-colors ${
                    days === d ? 'bg-blue-600 text-white font-bold' : 'text-[#334155] font-medium hover:bg-white'
                  }`}
                >
                  {d}D
                </button>
              ))}
            </div>

            <div className="flex items-center gap-1">
              <span className="text-[#475569] font-semibold">LIMIT:</span>
              {LIMIT_OPTIONS.map((l) => (
                <button
                  key={l}
                  type="button"
                  onClick={() => {
                    if (l !== limit) {
                      clearLoadedTabs();
                      setLimit(l);
                    }
                  }}
                  className={`px-2 py-0.5 rounded-lg transition-colors ${
                    limit === l ? 'bg-blue-600 text-white font-bold' : 'text-[#334155] font-medium hover:bg-white'
                  }`}
                >
                  {l}
                </button>
              ))}
            </div>
          </div>
        </div>
      </div>

      {/* Sub-Tabs: All 6 Tasks */}
      <div className="flex flex-wrap items-center gap-2 neu-inset p-1.5">
        <button
          type="button"
          onClick={() => setActiveTab('news')}
          className={`flex items-center gap-2 px-3.5 py-2 rounded-xl text-xs font-semibold transition-all ${
            activeTab === 'news'
              ? 'bg-blue-600 text-white shadow-sm'
              : 'text-slate-700 hover:text-slate-900 hover:bg-white/70'
          }`}
        >
          <Newspaper className="h-3.5 w-3.5" />
          <span>Financial News</span>
        </button>

        <button
          type="button"
          onClick={() => setActiveTab('announcements')}
          className={`flex items-center gap-2 px-3.5 py-2 rounded-xl text-xs font-semibold transition-all ${
            activeTab === 'announcements'
              ? 'bg-blue-600 text-white shadow-sm'
              : 'text-slate-700 hover:text-slate-900 hover:bg-white/70'
          }`}
        >
          <FileText className="h-3.5 w-3.5" />
          <span>Official Announcements</span>
        </button>

        <button
          type="button"
          onClick={() => setActiveTab('events')}
          className={`flex items-center gap-2 px-3.5 py-2 rounded-xl text-xs font-semibold transition-all ${
            activeTab === 'events'
              ? 'bg-blue-600 text-white shadow-sm'
              : 'text-slate-700 hover:text-slate-900 hover:bg-white/70'
          }`}
        >
          <Sparkles className="h-3.5 w-3.5" />
          <span>Corporate Events</span>
        </button>

        <button
          type="button"
          onClick={() => setActiveTab('developments')}
          className={`flex items-center gap-2 px-3.5 py-2 rounded-xl text-xs font-semibold transition-all ${
            activeTab === 'developments'
              ? 'bg-blue-600 text-white shadow-sm'
              : 'text-slate-700 hover:text-slate-900 hover:bg-white/70'
          }`}
        >
          <TrendingUp className="h-3.5 w-3.5" />
          <span>Financial Developments</span>
        </button>

        <button
          type="button"
          onClick={() => setActiveTab('classify')}
          className={`flex items-center gap-2 px-3.5 py-2 rounded-xl text-xs font-semibold transition-all ${
            activeTab === 'classify'
              ? 'bg-blue-600 text-white shadow-sm'
              : 'text-slate-700 hover:text-slate-900 hover:bg-white/70'
          }`}
        >
          <BarChart3 className="h-3.5 w-3.5" />
          <span>Sentiment Classification</span>
        </button>

        <button
          type="button"
          onClick={() => setActiveTab('conflicts')}
          className={`flex items-center gap-2 px-3.5 py-2 rounded-xl text-xs font-semibold transition-all ${
            activeTab === 'conflicts'
              ? 'bg-blue-600 text-white shadow-sm'
              : 'text-slate-700 hover:text-slate-900 hover:bg-white/70'
          }`}
        >
          <AlertTriangle className="h-3.5 w-3.5" />
          <span>Conflicts & Uncertainty</span>
        </button>
      </div>

      {/* Error State */}
      {error && (
        <div
          role="alert"
          aria-live="assertive"
          className="flex items-start gap-3 rounded-2xl border border-red-300 bg-red-50 px-4 py-3 text-sm font-medium text-red-900 shadow-sm"
        >
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-red-700" aria-hidden="true" />
          <span className="leading-relaxed">{error}</span>
        </div>
      )}

      {/* Loading State */}
      {loading && (
        <div className={`${CARD_SURFACE_CLASS} p-16 flex flex-col items-center justify-center gap-3`}>
          <Spinner size="lg" />
          <span className="text-sm font-medium text-[#334155]">
            Retrieving {TAB_LABELS[activeTab] || 'market intelligence'} for {activeTicker}...
          </span>
        </div>
      )}

      {/* Results Header (Task 1 News) */}
      {activeTab === 'news' && !loading && scopedData && (
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 px-1 text-xs font-mono text-[#475569]">
          <div className="flex items-center gap-2 flex-wrap">
            <Building2 className="h-4 w-4 text-blue-600 shrink-0" />
            <span className="text-sm font-sans font-bold text-[#0F172A]">{scopedData.company_name}</span>
            <span className="font-semibold text-[#334155]">({scopedData.ticker})</span>
            <span className="text-[#475569]">•</span>
            <span className="text-[#334155] font-medium">{scopedData.total_articles} article(s)</span>
            {scopedData.duplicates_removed > 0 && (
              <span className="text-[#475569]">({scopedData.duplicates_removed} duplicate(s) removed)</span>
            )}
          </div>
          <div className="text-[#475569]">
            Provider: <span className="text-blue-700 font-semibold">{scopedData.provider_used}</span>
          </div>
        </div>
      )}

      {/* Empty State (Task 1 News) */}
      {activeTab === 'news' && !loading && !error && scopedData && articles.length === 0 && (
        <div className={`${CARD_SURFACE_CLASS} p-12 border-dashed border-slate-300 text-center space-y-2`}>
          <Newspaper className="h-8 w-8 text-[#475569] mx-auto" />
          <h3 className="text-base font-bold text-[#0F172A]">No Recent Financial News Found</h3>
          <p className="text-sm text-[#475569] max-w-md mx-auto">
            {scopedData.message || `No articles were returned for ${activeTicker} in the last ${days} days.`}
          </p>
        </div>
      )}

      {/* Articles List (Task 1 News) */}
      {activeTab === 'news' && !loading && articles.length > 0 && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
          {articles.map((article, idx) => (
            <article
              key={`${article.url}-${idx}`}
              className={`${CARD_SURFACE_CLASS} p-5 flex flex-col justify-between gap-4`}
            >
              <div className="space-y-3">
                <div className="flex items-center justify-between gap-2 flex-wrap">
                  <PublisherBadge source={article.source} />
                  <span className="flex items-center gap-1.5 text-xs font-mono font-medium text-[#475569]">
                    <Calendar className="h-3.5 w-3.5 text-[#475569]" />
                    {formatPublishedDate(article.published_at)}
                  </span>
                </div>

                <h2 className="text-[15px] font-bold text-[#0F172A] leading-snug">{article.title}</h2>

                {article.summary && (
                  <p className="text-sm text-[#1E293B] leading-relaxed line-clamp-3">
                    {article.summary}
                  </p>
                )}
              </div>

              <div className="pt-3 border-t border-slate-200/90 flex items-center justify-between gap-2 text-xs font-mono">
                <span className="px-2.5 py-0.5 rounded-md bg-blue-100 text-blue-800 border border-blue-200 font-semibold">
                  {article.ticker}
                </span>
                <a
                  href={article.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1.5 text-blue-600 hover:text-blue-800 hover:underline font-semibold"
                >
                  <span>Read Original Article</span>
                  <ExternalLink className="h-3.5 w-3.5" />
                </a>
              </div>
            </article>
          ))}
        </div>
      )}

      {/* Task 2: Official Company Announcements */}
      {activeTab === 'announcements' && !loading && scopedAnnouncements && (
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 px-1 text-xs font-mono text-[#475569]">
          <div className="flex items-center gap-2 flex-wrap">
            <Building2 className="h-4 w-4 text-emerald-700 shrink-0" />
            <span className="text-sm font-sans font-bold text-[#0F172A]">{scopedAnnouncements.company_name}</span>
            <span className="font-semibold text-[#334155]">({scopedAnnouncements.ticker})</span>
            <span className="text-[#475569]">•</span>
            <span className="text-[#334155] font-medium">{scopedAnnouncements.total_announcements} official announcement(s)</span>
            {scopedAnnouncements.duplicates_removed > 0 && (
              <span className="text-[#475569]">({scopedAnnouncements.duplicates_removed} duplicate(s) removed)</span>
            )}
          </div>
          <div className="text-[#475569]">
            Source: <span className="text-emerald-700 font-semibold">{scopedAnnouncements.provider_used}</span>
          </div>
        </div>
      )}

      {activeTab === 'announcements' && !loading && !error && scopedAnnouncements && announcements.length === 0 && (
        <div className={`${CARD_SURFACE_CLASS} p-12 border-dashed border-slate-300 text-center space-y-2`}>
          <FileText className="h-8 w-8 text-[#475569] mx-auto" />
          <h3 className="text-base font-bold text-[#0F172A]">No Official Announcements Found</h3>
          <p className="text-sm text-[#475569] max-w-md mx-auto">
            {scopedAnnouncements.message || `No official filings were returned for ${activeTicker}.`}
          </p>
        </div>
      )}

      {activeTab === 'announcements' && !loading && announcements.length > 0 && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
          {announcements.map((ann, idx) => (
            <article
              key={`${ann.source_url}-${idx}`}
              className={`${CARD_SURFACE_CLASS} p-5 flex flex-col justify-between gap-4`}
            >
              <div className="space-y-3">
                <div className="flex items-center justify-between gap-2 text-xs font-mono flex-wrap">
                  <span className="px-2.5 py-0.5 rounded-full bg-emerald-100 text-emerald-800 border border-emerald-300 font-semibold">
                    {ann.category}
                  </span>
                  <span className="flex items-center gap-1.5 font-medium text-[#475569]">
                    <Calendar className="h-3.5 w-3.5 text-[#475569]" />
                    {formatPublishedDate(ann.published_at)}
                  </span>
                </div>

                <h2 className="text-[15px] font-bold text-[#0F172A] leading-snug">{ann.title}</h2>

                {ann.description && (
                  <p className="text-sm text-[#1E293B] leading-relaxed line-clamp-3">
                    {ann.description}
                  </p>
                )}

                <div className="text-xs font-mono text-[#475569]">
                  Organization:{' '}
                  <span className="font-semibold text-[#334155]">{ann.publishing_organization}</span>
                </div>
              </div>

              <div className="pt-3 border-t border-slate-200/90 flex items-center justify-between gap-2 text-xs font-mono">
                <span className="font-semibold text-[#334155]">{ann.company_name} ({ann.ticker})</span>
                <a
                  href={ann.source_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1.5 text-blue-600 hover:text-blue-800 hover:underline font-semibold"
                >
                  <span>Official Source</span>
                  <ExternalLink className="h-3.5 w-3.5" />
                </a>
              </div>
            </article>
          ))}
        </div>
      )}

      {/* Task 3: Important Corporate Events */}
      {activeTab === 'events' && !loading && scopedEvents && (
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 px-1 text-xs font-mono text-[#475569]">
          <div className="flex items-center gap-2 flex-wrap">
            <Sparkles className="h-4 w-4 text-amber-700 shrink-0" />
            <span className="text-sm font-sans font-bold text-[#0F172A]">{scopedEvents.company_name}</span>
            <span className="font-semibold text-[#334155]">({scopedEvents.ticker})</span>
            <span className="text-[#475569]">•</span>
            <span className="text-[#334155] font-medium">{scopedEvents.total_events} event(s)</span>
            {scopedEvents.duplicates_merged > 0 && (
              <span className="text-[#475569]">({scopedEvents.duplicates_merged} duplicate(s) merged)</span>
            )}
          </div>
          <div className="text-xs text-[#475569] font-medium">
            Evidence-grounded summaries (official filings prioritized)
          </div>
        </div>
      )}

      {activeTab === 'events' && !loading && !error && scopedEvents && events.length === 0 && (
        <div className={`${CARD_SURFACE_CLASS} p-12 border-dashed border-slate-300 text-center space-y-2`}>
          <Sparkles className="h-8 w-8 text-[#475569] mx-auto" />
          <h3 className="text-base font-bold text-[#0F172A]">No Important Corporate Events Found</h3>
          <p className="text-sm text-[#475569] max-w-md mx-auto">
            {scopedEvents.message || `No corporate events were extracted for ${activeTicker}.`}
          </p>
        </div>
      )}

      {activeTab === 'events' && !loading && events.length > 0 && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
          {events.map((ev, idx) => {
            const isOfficial = ev.source_type === 'official_announcement';
            return (
              <article
                key={`${ev.source_url}-${idx}`}
                className={`${CARD_SURFACE_CLASS} p-5 flex flex-col justify-between gap-4`}
              >
                <div className="space-y-3">
                  <div className="flex items-center justify-between gap-2 text-xs font-mono flex-wrap">
                    <span className="px-2.5 py-0.5 rounded-full bg-amber-100 text-amber-900 border border-amber-300 font-semibold">
                      {ev.category}
                    </span>
                    <span
                      className={`px-2.5 py-0.5 rounded-full border font-semibold ${
                        isOfficial
                          ? 'bg-emerald-100 text-emerald-800 border-emerald-300'
                          : 'bg-blue-100 text-blue-800 border-blue-200'
                      }`}
                    >
                      {isOfficial ? 'Official Announcement' : 'Financial News'}
                    </span>
                  </div>

                  <h2 className="text-[15px] font-bold text-[#0F172A] leading-snug">{ev.event_title}</h2>
                  <p className="text-sm text-[#1E293B] leading-relaxed">{ev.summary}</p>

                  {Array.isArray(ev.key_facts) && ev.key_facts.length > 0 && (
                    <ul className="space-y-1 pt-1 text-xs font-mono text-[#475569] list-disc list-inside">
                      {ev.key_facts.map((fact, fIdx) => (
                        <li key={fIdx}>{fact}</li>
                      ))}
                    </ul>
                  )}

                  <div className="grid grid-cols-2 gap-3 pt-2 text-xs font-mono">
                    <div>
                      <span className="text-[11px] font-semibold uppercase tracking-wide text-[#475569] block">EVENT DATE</span>
                      <span className="font-medium text-[#334155]">{ev.event_date || 'Unavailable'}</span>
                    </div>
                    <div>
                      <span className="text-[11px] font-semibold uppercase tracking-wide text-[#475569] block">PUBLICATION DATE</span>
                      <span className="font-medium text-[#334155]">{formatPublishedDate(ev.publication_date)}</span>
                    </div>
                  </div>
                </div>

                <div className="pt-3 border-t border-slate-200/90 flex items-center justify-between gap-2 text-xs font-mono">
                  <span className="font-semibold text-[#334155]">{ev.company_name} ({ev.ticker})</span>
                  <a
                    href={ev.source_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center gap-1.5 text-blue-700 hover:text-blue-900 hover:underline font-semibold"
                  >
                    <span>Source Link</span>
                    <ExternalLink className="h-3.5 w-3.5" />
                  </a>
                </div>
              </article>
            );
          })}
        </div>
      )}

      {/* Task 4: Important Financial Developments */}
      {activeTab === 'developments' && !loading && scopedDevelopments && (
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 px-1 text-xs font-mono text-[#475569]">
          <div className="flex items-center gap-2 flex-wrap">
            <TrendingUp className="h-4 w-4 text-blue-600 shrink-0" />
            <span className="text-sm font-sans font-bold text-[#0F172A]">{scopedDevelopments.company_name}</span>
            <span className="font-semibold text-[#334155]">({scopedDevelopments.ticker})</span>
            <span className="text-[#475569]">•</span>
            <span className="text-[#334155] font-medium">{developments.length} development(s) shown</span>
          </div>

          <div className="flex items-center gap-2 flex-wrap">
            <select
              value={devImportanceFilter}
              onChange={(e) => setDevImportanceFilter(e.target.value)}
              className="input-base py-1.5 px-3 text-xs font-medium text-[#0F172A] w-auto"
            >
              <option value="All">Importance: All</option>
              <option value="High">High</option>
              <option value="Medium">Medium</option>
              <option value="Low">Low</option>
            </select>

            <select
              value={devImpactFilter}
              onChange={(e) => setDevImpactFilter(e.target.value)}
              className="input-base py-1.5 px-3 text-xs font-medium text-[#0F172A] w-auto"
            >
              <option value="All">Impact: All</option>
              <option value="Positive">Positive</option>
              <option value="Negative">Negative</option>
              <option value="Neutral">Neutral</option>
              <option value="Unclear">Unclear</option>
            </select>
          </div>
        </div>
      )}

      {activeTab === 'developments' && !loading && !error && scopedDevelopments && developments.length === 0 && (
        <div className={`${CARD_SURFACE_CLASS} p-12 border-dashed border-slate-300 text-center space-y-2`}>
          <TrendingUp className="h-8 w-8 text-[#475569] mx-auto" />
          <h3 className="text-base font-bold text-[#0F172A]">No Matching Financial Developments</h3>
          <p className="text-sm text-[#475569] max-w-md mx-auto">
            {scopedDevelopments.message || `No financial developments matched for ${activeTicker}.`}
          </p>
        </div>
      )}

      {activeTab === 'developments' && !loading && developments.length > 0 && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
          {developments.map((dev, idx) => {
            const impColor =
              dev.importance_level === 'High'
                ? 'bg-red-100 text-red-800 border-red-300'
                : dev.importance_level === 'Medium'
                ? 'bg-amber-100 text-amber-900 border-amber-300'
                : 'bg-slate-200 text-slate-800 border-slate-300';
            const dirColor =
              dev.impact_direction === 'Positive'
                ? 'bg-emerald-100 text-emerald-800 border-emerald-300'
                : dev.impact_direction === 'Negative'
                ? 'bg-red-100 text-red-800 border-red-300'
                : dev.impact_direction === 'Unclear'
                ? 'bg-amber-100 text-amber-900 border-amber-300'
                : 'bg-slate-200 text-slate-800 border-slate-300';

            return (
              <article
                key={`${dev.source_url}-${idx}`}
                className={`${CARD_SURFACE_CLASS} p-5 flex flex-col justify-between gap-4`}
              >
                <div className="space-y-3">
                  <div className="flex items-center justify-between gap-2 text-xs font-mono flex-wrap">
                    <span className="px-2.5 py-0.5 rounded-full bg-blue-100 text-blue-800 border border-blue-200 font-semibold">
                      {dev.category}
                    </span>
                    <div className="flex items-center gap-1.5">
                      <span className={`px-2.5 py-0.5 rounded-full border font-semibold ${impColor}`}>
                        {dev.importance_level}
                      </span>
                      <span className={`px-2.5 py-0.5 rounded-full border font-semibold ${dirColor}`}>
                        {dev.impact_direction}
                      </span>
                    </div>
                  </div>

                  <h2 className="text-[15px] font-bold text-[#0F172A] leading-snug">{dev.development_title}</h2>
                  <p className="text-sm text-[#1E293B] leading-relaxed">{dev.description}</p>
                  <p className="text-xs text-[#475569] leading-relaxed">
                    <strong className="font-semibold text-[#334155]">Impact Evidence:</strong> {dev.classification_evidence}
                  </p>

                  {Array.isArray(dev.key_facts) && dev.key_facts.length > 0 && (
                    <ul className="space-y-1 text-xs font-mono text-[#475569] list-disc list-inside">
                      {dev.key_facts.map((fact, fIdx) => (
                        <li key={fIdx}>{fact}</li>
                      ))}
                    </ul>
                  )}

                  <div className="grid grid-cols-2 gap-3 pt-2 text-xs font-mono">
                    <div>
                      <span className="text-[11px] font-semibold uppercase tracking-wide text-[#475569] block">EVENT DATE</span>
                      <span className="font-medium text-[#334155]">{dev.event_date || 'Unavailable'}</span>
                    </div>
                    <div>
                      <span className="text-[11px] font-semibold uppercase tracking-wide text-[#475569] block">PUBLICATION DATE</span>
                      <span className="font-medium text-[#334155]">{formatPublishedDate(dev.publication_date)}</span>
                    </div>
                  </div>
                </div>

                <div className="pt-3 border-t border-slate-200/90 flex items-center justify-between gap-2 text-xs font-mono">
                  <span className="font-semibold text-[#334155]">
                    {dev.source_type === 'official_announcement' ? 'Official Announcement' : 'Financial News'}
                  </span>
                  <a
                    href={dev.source_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center gap-1.5 text-blue-700 hover:text-blue-900 hover:underline font-semibold"
                  >
                    <span>Source Link</span>
                    <ExternalLink className="h-3.5 w-3.5" />
                  </a>
                </div>
              </article>
            );
          })}
        </div>
      )}

      {/* Task 5: News Sentiment Classification */}
      {activeTab === 'classify' && !loading && scopedSentiment && (
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 px-1 text-xs font-mono text-[#475569]">
          <div className="flex items-center gap-2 flex-wrap">
            <BarChart3 className="h-4 w-4 text-blue-600 shrink-0" />
            <span className="text-sm font-sans font-bold text-[#0F172A]">{scopedSentiment.company_name}</span>
            <span className="font-semibold text-[#334155]">({scopedSentiment.ticker})</span>
            <span className="text-[#475569]">•</span>
            <span className="px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800 border border-emerald-300 font-semibold">
              +{scopedSentiment.positive_count} Pos
            </span>
            <span className="px-2 py-0.5 rounded-full bg-red-100 text-red-800 border border-red-300 font-semibold">
              -{scopedSentiment.negative_count} Neg
            </span>
            <span className="px-2 py-0.5 rounded-full bg-slate-200 text-slate-800 border border-slate-300 font-semibold">
              {scopedSentiment.neutral_count} Neu
            </span>
          </div>

          <select
            value={sentimentFilter}
            onChange={(e) => setSentimentFilter(e.target.value)}
            className="input-base py-1.5 px-3 text-xs font-medium text-[#0F172A] w-auto"
          >
            <option value="All">Sentiment: All</option>
            <option value="Positive">Positive</option>
            <option value="Negative">Negative</option>
            <option value="Neutral">Neutral</option>
          </select>
        </div>
      )}

      {activeTab === 'classify' && !loading && !error && scopedSentiment && classifiedItems.length === 0 && (
        <div className={`${CARD_SURFACE_CLASS} p-12 border-dashed border-slate-300 text-center space-y-2`}>
          <BarChart3 className="h-8 w-8 text-[#475569] mx-auto" />
          <h3 className="text-base font-bold text-[#0F172A]">No Classified Items Found</h3>
          <p className="text-sm text-[#475569] max-w-md mx-auto">
            {scopedSentiment.message || `No items matched for ${activeTicker}.`}
          </p>
        </div>
      )}

      {activeTab === 'classify' && !loading && classifiedItems.length > 0 && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
          {classifiedItems.map((item) => {
            const lblColor =
              item.sentiment_label === 'Positive'
                ? 'bg-emerald-100 text-emerald-800 border-emerald-300'
                : item.sentiment_label === 'Negative'
                ? 'bg-red-100 text-red-800 border-red-300'
                : 'bg-slate-200 text-slate-800 border-slate-300';

            return (
              <article
                key={item.item_id}
                className={`${CARD_SURFACE_CLASS} p-5 flex flex-col justify-between gap-4`}
              >
                <div className="space-y-3">
                  <div className="flex items-center justify-between gap-2 text-xs font-mono flex-wrap">
                    <span className={`px-2.5 py-0.5 rounded-full border font-semibold ${lblColor}`}>
                      {item.sentiment_label} ({item.sentiment_score >= 0 ? '+' : ''}{item.sentiment_score.toFixed(2)})
                    </span>
                    <span className="text-[#475569] font-medium">
                      Confidence: <strong className="text-[#334155] font-semibold">{(item.confidence * 100).toFixed(0)}%</strong>
                      {item.is_low_confidence && (
                        <span className="ml-1.5 px-2 py-0.5 rounded-full bg-amber-100 text-amber-900 border border-amber-300 font-semibold">
                          Low Confidence
                        </span>
                      )}
                    </span>
                  </div>

                  <h2 className="text-[15px] font-bold text-[#0F172A] leading-snug">{item.title}</h2>
                  <p className="text-sm text-[#1E293B] leading-relaxed">{item.explanation}</p>

                  {Array.isArray(item.evidence) && item.evidence.length > 0 && (
                    <ul className="space-y-1 text-xs font-mono text-[#475569] list-disc list-inside">
                      {item.evidence.map((ev, eIdx) => (
                        <li key={eIdx}>{ev}</li>
                      ))}
                    </ul>
                  )}
                </div>

                <div className="pt-3 border-t border-slate-200/90 flex items-center justify-between gap-2 text-xs font-mono">
                  <span className="font-medium text-[#334155]">{formatPublishedDate(item.published_at)}</span>
                  <a
                    href={item.source_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center gap-1.5 text-blue-700 hover:text-blue-900 hover:underline font-semibold"
                  >
                    <span>Source Link</span>
                    <ExternalLink className="h-3.5 w-3.5" />
                  </a>
                </div>
              </article>
            );
          })}
        </div>
      )}

      {/* Task 7: Conflicting Reports & Uncertain Information */}
      {activeTab === 'conflicts' && !loading && scopedConflicts && (
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 px-1 text-xs font-mono text-[#475569]">
          <div className="flex items-center gap-2 flex-wrap">
            <AlertTriangle className="h-4 w-4 text-red-700 shrink-0" />
            <span className="text-sm font-sans font-bold text-[#0F172A]">{scopedConflicts.company_name}</span>
            <span className="font-semibold text-[#334155]">({scopedConflicts.ticker})</span>
            <span className="text-[#475569]">•</span>
            <span className="px-2 py-0.5 rounded-full bg-red-100 text-red-800 border border-red-300 font-semibold">
              {scopedConflicts.conflicts_count} Conflict(s)
            </span>
            <span className="px-2 py-0.5 rounded-full bg-amber-100 text-amber-900 border border-amber-300 font-semibold">
              {scopedConflicts.uncertainties_count} Uncertain
            </span>
          </div>

          <select
            value={conflictStatusFilter}
            onChange={(e) => setConflictStatusFilter(e.target.value)}
            className="input-base py-1.5 px-3 text-xs font-medium text-[#0F172A] w-auto"
          >
            <option value="All">Status: All</option>
            <option value="Conflicting">Conflicting</option>
            <option value="Unverified">Unverified</option>
            <option value="Insufficient evidence">Insufficient evidence</option>
          </select>
        </div>
      )}

      {activeTab === 'conflicts' && !loading && !error && scopedConflicts && conflictFindings.length === 0 && (
        <div className={`${CARD_SURFACE_CLASS} p-12 border-dashed border-slate-300 text-center space-y-2`}>
          <AlertTriangle className="h-8 w-8 text-[#475569] mx-auto" />
          <h3 className="text-base font-bold text-[#0F172A]">No Conflicting Reports or Uncertain Claims</h3>
          <p className="text-sm text-[#475569] max-w-md mx-auto">
            {scopedConflicts.message || `No conflicts or uncertainties detected for ${activeTicker}.`}
          </p>
        </div>
      )}

      {activeTab === 'conflicts' && !loading && conflictFindings.length > 0 && (
        <div className="space-y-5">
          {conflictFindings.map((finding) => {
            const stColor =
              finding.status === 'Conflicting'
                ? 'bg-red-100 text-red-800 border-red-300'
                : 'bg-orange-100 text-orange-900 border-orange-300';

            return (
              <article
                key={finding.record_id}
                className={`${CARD_SURFACE_CLASS} p-5 space-y-3`}
              >
                <div className="flex items-center justify-between gap-2 text-xs font-mono flex-wrap">
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className={`px-2.5 py-0.5 rounded-full border font-semibold ${stColor}`}>
                      {finding.status}
                    </span>
                    <span className="px-2.5 py-0.5 rounded-full bg-slate-200 text-slate-800 border border-slate-300 font-semibold">
                      {finding.category}
                    </span>
                  </div>
                  <span className="text-[#475569] font-medium">
                    Confidence: <strong className="text-[#334155] font-semibold">{finding.confidence_level}</strong>
                  </span>
                </div>

                <h2 className="text-[15px] font-bold text-[#0F172A] leading-snug">{finding.related_event}</h2>
                <p className="text-xs font-mono font-semibold text-amber-900 bg-amber-100/80 border border-amber-300 rounded-xl px-3.5 py-2.5">
                  {finding.claim_or_issue}
                </p>
                <p className="text-sm text-[#1E293B] leading-relaxed">{finding.explanation}</p>

                <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5 pt-2">
                  {(finding.source_comparisons || []).map((src, sIdx) => (
                    <div
                      key={sIdx}
                      className="p-3.5 neu-inset border border-slate-200/80 space-y-2 text-xs font-mono"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <PublisherBadge source={src.source_organization} />
                        <span className="text-[11px] font-semibold text-[#475569]">
                          {src.source_type === 'official_announcement' ? 'Official Source' : 'News Source'}
                        </span>
                      </div>
                      <div className="text-sm font-sans font-bold text-[#0F172A] leading-snug">{src.title}</div>
                      <div className="text-xs font-sans text-[#475569] leading-relaxed">{src.evidence_excerpt}</div>
                      <div className="flex items-center justify-between pt-2 border-t border-slate-300/60 text-xs text-[#334155]">
                        <span className="font-medium">{formatPublishedDate(src.publication_date)}</span>
                        <a
                          href={src.source_url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="inline-flex items-center gap-1 text-blue-700 hover:text-blue-900 hover:underline font-semibold"
                        >
                          <span>Source Link</span>
                          <ExternalLink className="h-3.5 w-3.5" />
                        </a>
                      </div>
                    </div>
                  ))}
                </div>
              </article>
            );
          })}
        </div>
      )}
    </div>
  );
}
