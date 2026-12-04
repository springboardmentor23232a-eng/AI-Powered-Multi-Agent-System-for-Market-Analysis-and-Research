import { useMemo, useState } from 'react';
import {
  AlertTriangle,
  Building2,
  Calendar,
  Clock,
  ExternalLink,
  FileText,
  Info,
  Minus,
  Newspaper,
  Scale,
  ShieldAlert,
  TrendingDown,
  TrendingUp,
} from 'lucide-react';

function SentimentPill({ sentiment, signalStrength }) {
  const norm = (sentiment || 'neutral').toLowerCase();
  const cls =
    norm === 'positive'
      ? 'news-sent-pill pos'
      : norm === 'negative'
      ? 'news-sent-pill neg'
      : norm === 'mixed'
      ? 'news-sent-pill mix'
      : 'news-sent-pill neu';
  const Icon = norm === 'positive' ? TrendingUp : norm === 'negative' ? TrendingDown : Minus;

  return (
    <span className={cls} title={signalStrength ? `Evidence strength: ${signalStrength}` : undefined}>
      <Icon size={12} />
      <span>{norm.charAt(0).toUpperCase() + norm.slice(1)}</span>
    </span>
  );
}

export function NewsReportContent({ report }) {
  const [sentimentFilter, setSentimentFilter] = useState('all'); // 'all' | 'positive' | 'negative' | 'neutral'
  const [eventFilter, setEventFilter] = useState('all');
  const [showPeerContext, setShowPeerContext] = useState(false);

  const meta = report?.meta || {};
  const overview = report?.sentiment_overview || {};
  const breakdown = report?.event_breakdown || {};
  const officialAnnouncements = report?.official_announcements || [];
  const newsArticles = report?.news_articles || [];
  const peerIndustryNews = report?.peer_and_industry_news || [];
  const eventSummaries = report?.event_summaries || [];
  const conflictReport = report?.conflicts_and_uncertainties || {};
  const sourceDiagnostics = meta?.source_diagnostics || [];
  const feedAvail = meta?.feed_availability_summary || {};
  const filterStats = meta?.filtering_summary || {};
  const methodology = meta?.analysis_methodology || {};

  const allCompanyItems = useMemo(
    () => [...officialAnnouncements, ...newsArticles],
    [officialAnnouncements, newsArticles]
  );

  const activeCompanyItems = useMemo(
    () =>
      allCompanyItems.filter((item) => {
        if (eventFilter !== 'all' && item.event_category !== eventFilter) return false;
        if (sentimentFilter !== 'all' && (item.sentiment || '').toLowerCase() !== sentimentFilter) return false;
        return true;
      }),
    [allCompanyItems, eventFilter, sentimentFilter]
  );

  const activeStats = useMemo(() => {
    const isUnfiltered = eventFilter === 'all' && sentimentFilter === 'all';
    const items = activeCompanyItems;
    const total = items.length;
    const c = { positive: 0, negative: 0, neutral: 0, mixed: 0 };
    for (const item of items) {
      const s = (item.sentiment || 'neutral').toLowerCase();
      c[s in c ? s : 'neutral'] += 1;
    }

    if (total === 0) {
      return {
        total: 0,
        counts: c,
        percentages: { positive: 0, negative: 0, neutral: 0, mixed: 0 },
        netScore: 0,
        overallLabel: 'No Matching Items',
        summaryText: `No company-specific articles matched the active filter within the ${meta.lookback_days || 30}-day lookback window.`,
      };
    }

    const posPct = Number(((c.positive / total) * 100).toFixed(1));
    const negPct = Number(((c.negative / total) * 100).toFixed(1));
    const mixPct = Number(((c.mixed / total) * 100).toFixed(1));
    const neuPct = Number(Math.max(0, 100 - posPct - negPct - mixPct).toFixed(1));
    const net = Number(((c.positive - c.negative) / total).toFixed(4));
    let label = 'Neutral';
    if (c.mixed > 0 && c.mixed >= Math.max(c.positive, c.negative)) label = 'Mixed';
    else if (c.positive > 0 && c.negative > 0 && Math.abs(posPct - negPct) <= 12) label = 'Mixed';
    else if (net >= 0.25 && c.positive > c.negative) label = 'Positive';
    else if (net >= 0.12 && c.positive > c.negative) label = 'Slightly Positive';
    else if (net <= -0.25 && c.negative > c.positive) label = 'Negative';
    else if (net <= -0.12 && c.negative > c.positive) label = 'Slightly Negative';

    const scopeParts = [];
    if (eventFilter !== 'all') scopeParts.push(eventFilter);
    if (sentimentFilter !== 'all') scopeParts.push(`${sentimentFilter} tone`);
    const summaryText = isUnfiltered && overview?.executive_summary
      ? overview.executive_summary
      : `Filtered view (${scopeParts.join(' · ')}): ${total} reconciled item${total === 1 ? '' : 's'} — ${c.positive} positive (${posPct}%), ${c.neutral} neutral (${neuPct}%), ${c.mixed} mixed (${mixPct}%), and ${c.negative} negative (${negPct}%). Net directional score: ${net >= 0 ? '+' : ''}${net.toFixed(2)}.`;

    return {
      total,
      counts: c,
      percentages: { positive: posPct, negative: negPct, neutral: neuPct, mixed: mixPct },
      netScore: net,
      overallLabel: isUnfiltered && overview?.overall_sentiment ? overview.overall_sentiment : label,
      summaryText,
    };
  }, [activeCompanyItems, eventFilter, sentimentFilter, overview, meta.lookback_days]);

  const applyFilters = (item) => {
    if (eventFilter !== 'all' && item.event_category !== eventFilter) return false;
    if (sentimentFilter !== 'all' && (item.sentiment || '').toLowerCase() !== sentimentFilter) return false;
    return true;
  };

  const filteredSummaries = useMemo(() => {
    return eventSummaries.filter((s) => {
      if (eventFilter !== 'all' && s.event_category !== eventFilter) return false;
      if (sentimentFilter !== 'all' && (s.sentiment || '').toLowerCase() !== sentimentFilter) return false;
      return true;
    });
  }, [eventSummaries, eventFilter, sentimentFilter]);

  const filteredOfficial = useMemo(
    () => officialAnnouncements.filter(applyFilters),
    [officialAnnouncements, eventFilter, sentimentFilter]
  );
  const filteredNews = useMemo(
    () => newsArticles.filter(applyFilters),
    [newsArticles, eventFilter, sentimentFilter]
  );
  const filteredConflicts = useMemo(() => {
    const raw = conflictReport.conflicts || [];
    if (eventFilter === 'all') return raw;
    return raw.filter((c) => c.event_category === eventFilter);
  }, [conflictReport.conflicts, eventFilter]);

  const overallSlug = activeStats.overallLabel.toLowerCase().replace(/\s+/g, '-');

  return (
    <div className="news-report-body compact-report-flow">
      {/* A. SENTIMENT OVERVIEW BANNER */}
      <section className="report-section-block tight-section">
        <div className="news-overview-top">
          <div>
            <div className="eyebrow">NEWS &amp; SENTIMENT OVERVIEW</div>
            <h3>
              {meta.company_name || meta.ticker} ({meta.ticker}) — Media &amp; Official Disclosure Tone
            </h3>
            <p className="muted-caption" style={{ marginTop: 4 }}>
              Method: <strong>{methodology.label || 'Automated Financial Sentiment & Corporate Event Analysis'}</strong> ·{' '}
              Lookback Window: <strong>{meta.lookback_days || 30} days</strong>
              {meta.retrieved_at && ` · Retrieved: ${new Date(meta.retrieved_at).toLocaleString()}`}
            </p>
          </div>
          <div className={`news-overall-badge ${overallSlug}`}>
            <span className="eyebrow" style={{ marginBottom: 2 }}>
              {eventFilter === 'all' ? 'OVERALL COMPANY SENTIMENT' : `${eventFilter.toUpperCase()} SENTIMENT`}
            </span>
            <strong>{activeStats.overallLabel}</strong>
            <small>
              Net Score: {activeStats.netScore >= 0 ? '+' : ''}{Number(activeStats.netScore).toFixed(2)}
            </small>
          </div>
        </div>

        {feedAvail?.is_partial_coverage && (
          <div className="alert info" style={{ marginTop: 12 }}>
            <AlertTriangle size={15} />{' '}
            <span>
              <strong>Partial Feed Coverage:</strong>{' '}
              {(feedAvail.failed_or_unavailable_sources || []).join(', ')} returned an error or was unavailable during this run. Results reflect remaining contributing feeds ({(feedAvail.contributing_sources || []).join(', ') || 'none'}).
            </span>
          </div>
        )}

        <p className="news-exec-summary">{activeStats.summaryText}</p>
        <p className="muted-caption" style={{ marginTop: 6 }}>
          Sentiment distribution reflects % share across Positive / Neutral / Mixed / Negative items; Net Sentiment Score measures directional balance (-1.00 to +1.00) and does not imply price appreciation.
        </p>

        {/* Stacked percentage bar */}
        <div className="news-sentiment-bar-wrap">
          <div className="news-sentiment-bar" aria-label="Sentiment distribution">
            {activeStats.percentages.positive > 0 && (
              <div className="bar-pos" style={{ width: `${activeStats.percentages.positive}%` }} title={`Positive: ${activeStats.percentages.positive}%`} />
            )}
            {activeStats.percentages.neutral > 0 && (
              <div className="bar-neu" style={{ width: `${activeStats.percentages.neutral}%` }} title={`Neutral: ${activeStats.percentages.neutral}%`} />
            )}
            {activeStats.percentages.mixed > 0 && (
              <div className="bar-mix" style={{ width: `${activeStats.percentages.mixed}%` }} title={`Mixed: ${activeStats.percentages.mixed}%`} />
            )}
            {activeStats.percentages.negative > 0 && (
              <div className="bar-neg" style={{ width: `${activeStats.percentages.negative}%` }} title={`Negative: ${activeStats.percentages.negative}%`} />
            )}
          </div>
          <div className="news-sentiment-metrics">
            <div className="nsm-card pos">
              <span>Positive</span>
              <strong>{activeStats.counts.positive || 0} ({activeStats.percentages.positive || 0}%)</strong>
            </div>
            <div className="nsm-card neu">
              <span>Neutral</span>
              <strong>{activeStats.counts.neutral || 0} ({activeStats.percentages.neutral || 0}%)</strong>
            </div>
            <div className="nsm-card mix">
              <span>Mixed</span>
              <strong>{activeStats.counts.mixed || 0} ({activeStats.percentages.mixed || 0}%)</strong>
            </div>
            <div className="nsm-card neg">
              <span>Negative</span>
              <strong>{activeStats.counts.negative || 0} ({activeStats.percentages.negative || 0}%)</strong>
            </div>
            <div className="nsm-card tot">
              <span>{eventFilter === 'all' && sentimentFilter === 'all' ? 'Company-Specific Items' : 'Filtered Items'}</span>
              <strong>{activeStats.total} Items</strong>
            </div>
          </div>

          {overview.corporate_business_sentiment && (
            <div className="dual-sentiment-strip">
              <div className="dual-dim-box">
                <span>Corporate &amp; Filing Tone</span>
                <strong>
                  {overview.corporate_business_sentiment.overall_sentiment} ({overview.corporate_business_sentiment.count} items · Net{' '}
                  {overview.corporate_business_sentiment.net_sentiment_score >= 0 ? '+' : ''}
                  {Number(overview.corporate_business_sentiment.net_sentiment_score).toFixed(2)})
                </strong>
              </div>
              {overview.market_investor_sentiment && (
                <div className="dual-dim-box">
                  <span>Market &amp; Analyst Commentary Tone</span>
                  <strong>
                    {overview.market_investor_sentiment.overall_sentiment} ({overview.market_investor_sentiment.count} items · Net{' '}
                    {overview.market_investor_sentiment.net_sentiment_score >= 0 ? '+' : ''}
                    {Number(overview.market_investor_sentiment.net_sentiment_score).toFixed(2)})
                  </strong>
                </div>
              )}
            </div>
          )}
        </div>
      </section>

      {/* B. CORPORATE EVENT BREAKDOWN & FILTERS */}
      <section className="report-section-block tight-section">
        <div className="ta-section-head">
          <div>
            <div className="eyebrow">CORPORATE EVENT IDENTIFICATION</div>
            <h3>Company-Specific Event Breakdown</h3>
          </div>
          <button
            type="button"
            className={`ta-mini-pill ${eventFilter === 'all' ? 'on' : ''}`}
            onClick={() => {
              setEventFilter('all');
              setSentimentFilter('all');
            }}
          >
            All News ({allCompanyItems.length})
          </button>
        </div>

        <div className="event-breakdown-grid">
          {Object.entries(breakdown.counts || {
            'Official Disclosures': breakdown.official_disclosures_count || 0,
            'Earnings Announcements': breakdown.earnings_count || 0,
            'Acquisitions and Mergers': breakdown.mergers_acquisitions_count || 0,
            'Regulatory Developments': breakdown.regulatory_count || 0,
            'General Corporate News': breakdown.general_news_count || 0,
          })
            .filter(([lbl, cnt]) => cnt > 0 || ['Official Disclosures', 'Earnings Announcements', 'Acquisitions and Mergers', 'Regulatory Developments'].includes(lbl))
            .map(([label, count]) => (
              <button
                key={label}
                type="button"
                className={`event-cat-card ${eventFilter === label ? 'active' : ''}`}
                onClick={() => setEventFilter((prev) => (prev === label ? 'all' : label))}
              >
                <span className="ec-title">{label}</span>
                <strong className="ec-count">{count}</strong>
                <small>{eventFilter === label ? 'Active filter (click for All)' : 'Click to filter report'}</small>
              </button>
            ))}
        </div>

        <div className="news-filter-bar">
          <span className="muted-caption">Filter by tone:</span>
          {['all', 'positive', 'neutral', 'mixed', 'negative'].map((s) => (
            <button
              key={s}
              type="button"
              className={`ta-mini-pill ${sentimentFilter === s ? 'on' : ''}`}
              onClick={() => setSentimentFilter(s)}
            >
              {s === 'all' ? 'All Tones' : s.charAt(0).toUpperCase() + s.slice(1)}
            </button>
          ))}
        </div>
      </section>

      {/* C. IMPORTANT EVENT SUMMARIES (FACTS VS INTERPRETATION) */}
      <section className="report-section-block tight-section">
        <div className="tight-section-header">
          <div className="eyebrow">STRUCTURED EVENT SUMMARIZATION</div>
          <h3>Key Corporate Event Summaries</h3>
          <p className="muted-caption">
            Separates verified source statements from analytical investor context.
          </p>
        </div>
        {filteredSummaries.length === 0 ? (
          <div className="alert info">
            <Info size={15} /> No event summaries match the current filter within the {meta.lookback_days || 30}-day window.
          </div>
        ) : (
          <div className="event-summary-list">
            {filteredSummaries.map((sum, idx) => (
              <article key={idx} className="event-summary-card compact-card">
                <div className="esc-header">
                  <div className="esc-tags">
                    <span className={`item-type-tag ${sum.item_type_label === 'Official Announcement' ? 'official' : 'news'}`}>
                      {sum.item_type_label}
                    </span>
                    <span className="event-type-tag">{sum.event_subtype || sum.event_category}</span>
                    {sum.evidence_label && <span className="evidence-tag">{sum.evidence_label}</span>}
                    {sum.event_stage && (
                      <span className="event-stage-tag">{sum.event_stage}</span>
                    )}
                  </div>
                  <SentimentPill sentiment={sum.sentiment} signalStrength={sum.signal_strength} />
                </div>
                <h4>{sum.event_title}</h4>
                <div className="esc-body-grid">
                  <div className="esc-box factual">
                    <span className="box-label">Reported Facts</span>
                    <p>{sum.what_happened}</p>
                    <small className="stated-reason">{sum.disclosed_financials || sum.stated_reason}</small>
                  </div>
                  <div className="esc-box interpretation">
                    <span className="box-label">Investor Relevance &amp; Implications</span>
                    <p>{sum.investor_relevance}</p>
                    <small>{sum.supported_implications}</small>
                  </div>
                </div>
                {sum.item_uncertainties?.length > 0 && (
                  <div className="item-uncertainty-list">
                    {sum.item_uncertainties.map((uNote, uIdx) => (
                      <span key={uIdx} className="item-uncertainty-pill">
                        <AlertTriangle size={12} /> {uNote}
                      </span>
                    ))}
                  </div>
                )}
                <div className="esc-footer">
                  <span>
                    <Building2 size={13} /> {sum.source_name}
                    {sum.corroborating_articles?.length > 0 && (
                      <>
                        {' · Also verified via '}
                        {sum.corroborating_articles.map((ca, cIdx) => (
                          <span key={cIdx}>
                            {cIdx > 0 && ', '}
                            {ca.source_url ? (
                              <a href={ca.source_url} target="_blank" rel="noopener noreferrer" className="news-source-link inline-corr">
                                {ca.source_name} <ExternalLink size={10} />
                              </a>
                            ) : (
                              ca.source_name
                            )}
                          </span>
                        ))}
                      </>
                    )}
                  </span>
                  <span>
                    <Calendar size={13} /> {sum.filing_date ? `Filed: ${sum.filing_date}` : `Published: ${sum.published_at || 'Date Unavailable'}`}
                    {sum.event_report_date && ` · Event Date: ${sum.event_report_date}`}
                  </span>
                  {sum.source_url && (
                    <a href={sum.source_url} target="_blank" rel="noopener noreferrer" className="news-source-link">
                      Source Link <ExternalLink size={11} />
                    </a>
                  )}
                </div>
              </article>
            ))}
          </div>
        )}
      </section>

      {/* D. CONFLICTING REPORTS & UNCERTAINTIES */}
      <section className="report-section-block tight-section">
        <div className="tight-section-header">
          <div className="eyebrow">VERIFICATION &amp; CONFLICT ANALYSIS</div>
          <h3>Conflicting Reports &amp; Information Uncertainties</h3>
          <p className="muted-caption">
            {eventFilter === 'all'
              ? (conflictReport.summary_note || 'Checks overlapping event reports for factual contradictions.')
              : `Showing ${filteredConflicts.length} factual conflict group(s) matching ${eventFilter}.`}
          </p>
        </div>

        {filteredConflicts.length > 0 ? (
          <div className="conflict-list">
            {filteredConflicts.map((c, idx) => (
              <div key={idx} className="conflict-card">
                <div className="conflict-head">
                  <Scale size={16} />
                  <strong>{c.conflict_type}</strong>
                  <span className="event-type-tag">{c.event_category}</span>
                  {c.resolution_status && (
                    <span className="conflict-resolution-pill">{c.resolution_status}</span>
                  )}
                </div>
                {c.factual_subject && (
                  <p className="conflict-subject">
                    <strong>Factual subject:</strong> {c.factual_subject}
                  </p>
                )}
                <p className="conflict-diff">{c.exact_difference || c.summary}</p>
                {(c.explanation || c.unverified_aspect) && (
                  <p className="muted-caption" style={{ marginTop: 6 }}>
                    {c.explanation || `Unverified: ${c.unverified_aspect}`}
                  </p>
                )}
                <div className="conflict-pair">
                  {(c.sources || [c.source_a, c.source_b].filter(Boolean)).map((src, sIdx) => (
                    <div key={sIdx} className="cp-side">
                      <div className="cp-meta">
                        <strong>Source {sIdx + 1}: {src.source_name}</strong>
                        <SentimentPill sentiment={src.sentiment} />
                      </div>
                      <p>{src.claim || src.headline}</p>
                      <div className="cp-footer">
                        <small><Calendar size={11} /> {src.published_at || 'Publication Date Unavailable'}</small>
                        {src.source_url && (
                          <a href={src.source_url} target="_blank" rel="noopener noreferrer" className="news-source-link">
                            Original Article <ExternalLink size={11} />
                          </a>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>
        ) : (
          <div className="alert info">
            <Info size={15} /> No verified contradictory claims were identified across retained company coverage.
          </div>
        )}

        {conflictReport.uncertainties?.length > 0 && (
          <div className="uncertainty-list" style={{ marginTop: 12 }}>
            {conflictReport.uncertainties.map((u, idx) => (
              <div key={idx} className="uncertainty-row">
                <AlertTriangle size={15} />
                <div>
                  <strong>{u.uncertainty_type}:</strong>{' '}
                  <span>{u.reason}</span>
                  {u.headline && (
                    <div className="muted-caption" style={{ marginTop: 2 }}>
                      Item: &quot;{u.headline}&quot; ({u.source_name || 'Unknown'})
                    </div>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      {/* E. OFFICIAL COMPANY ANNOUNCEMENTS */}
      <section className="report-section-block tight-section">
        <div className="ta-section-head">
          <div>
            <div className="eyebrow">OFFICIAL DISCLOSURES &amp; FILINGS</div>
            <h3>Official Company Announcements ({filteredOfficial.length})</h3>
          </div>
        </div>
        {filteredOfficial.length === 0 ? (
          <div className="alert info">
            <Info size={15} /> No official announcements matched the active filter within the lookback window.
          </div>
        ) : (
          <div className="news-feed-list">
            {filteredOfficial.map((item, idx) => (
              <div key={idx} className="news-item-card official-card">
                <div className="nic-top">
                  <div className="nic-badges">
                    <span className="item-type-tag official">
                      <FileText size={12} /> Official Announcement{item.filing_type ? ` · ${item.filing_type}` : ''}
                    </span>
                    <span className="event-type-tag">{item.event_subtype || item.event_category}</span>
                    {item.evidence_label && <span className="evidence-tag">{item.evidence_label}</span>}
                    {item.event_stage && <span className="event-stage-tag">{item.event_stage}</span>}
                  </div>
                  <SentimentPill sentiment={item.sentiment} signalStrength={item.signal_strength} />
                </div>
                <h4>{item.headline}</h4>
                {item.description && <p className="nic-desc">{item.description}</p>}
                {item.relevance_reason && (
                  <p className="relevance-note">Relevance: {item.relevance_reason}</p>
                )}
                <div className="nic-footer">
                  <span>{item.source_name}</span>
                  <span><Calendar size={12} /> Published: {item.published_display || 'Publication Date Unavailable'}</span>
                  {item.source_url ? (
                    <a href={item.source_url} target="_blank" rel="noopener noreferrer" className="news-source-link">
                      View Official Filing <ExternalLink size={12} />
                    </a>
                  ) : (
                    <span className="muted-caption">Link unavailable</span>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      {/* F. RELEVANT COMPANY FINANCIAL NEWS ARTICLES */}
      <section className="report-section-block tight-section">
        <div className="ta-section-head">
          <div>
            <div className="eyebrow">COMPANY-SPECIFIC FINANCIAL NEWS</div>
            <h3>Company Financial News Coverage ({filteredNews.length})</h3>
          </div>
          {peerIndustryNews.length > 0 && (
            <button
              type="button"
              className="subtle-btn compact"
              onClick={() => setShowPeerContext((v) => !v)}
            >
              {showPeerContext ? 'Hide Peer & Sector Coverage' : `View Peer & Sector Mentions (${peerIndustryNews.length})`}
            </button>
          )}
        </div>
        {filteredNews.length === 0 ? (
          <div className="alert info">
            <Newspaper size={15} /> No company-specific news articles matched the active filter criteria.
          </div>
        ) : (
          <div className="news-feed-list">
            {filteredNews.map((item, idx) => (
              <div key={idx} className="news-item-card">
                <div className="nic-top">
                  <div className="nic-badges">
                    <span className="item-type-tag news">Financial News</span>
                    <span className="event-type-tag">{item.event_subtype || item.event_category}</span>
                    {item.evidence_label && <span className="evidence-tag">{item.evidence_label}</span>}
                    {item.event_stage && <span className="event-stage-tag">{item.event_stage}</span>}
                  </div>
                  <SentimentPill sentiment={item.sentiment} signalStrength={item.signal_strength} />
                </div>
                <h4>{item.headline}</h4>
                {item.description && !item.headline_only && <p className="nic-desc">{item.description}</p>}
                {item.relevance_reason && (
                  <p className="relevance-note">Relevance: {item.relevance_reason}</p>
                )}
                {item.corroborating_articles?.length > 0 && (
                  <div className="corroboration-note">
                    <strong>Also reported by:</strong>{' '}
                    {item.corroborating_articles.map((ca, cIdx) => (
                      <span key={cIdx}>
                        {cIdx > 0 && ' · '}
                        {ca.source_url ? (
                          <a href={ca.source_url} target="_blank" rel="noopener noreferrer" className="news-source-link">
                            {ca.source_name}
                          </a>
                        ) : (
                          ca.source_name
                        )}
                      </span>
                    ))}
                  </div>
                )}
                <div className="nic-footer">
                  <span>
                    <strong>{item.source_name}</strong>
                    {item.signal_strength && <span className="muted-caption"> · {item.signal_strength}</span>}
                  </span>
                  <span><Calendar size={12} /> Published: {item.published_display || 'Publication Date Unavailable'}</span>
                  {item.source_url ? (
                    <a href={item.source_url} target="_blank" rel="noopener noreferrer" className="news-source-link">
                      Original Article <ExternalLink size={11} />
                    </a>
                  ) : (
                    <span className="muted-caption">Link unavailable</span>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}

        {showPeerContext && peerIndustryNews.length > 0 && (
          <div className="peer-context-wrap" style={{ marginTop: 16 }}>
            <div className="eyebrow">SEPARATED PEER &amp; INDUSTRY COVERAGE (EXCLUDED FROM COMPANY SENTIMENT)</div>
            <div className="news-feed-list" style={{ marginTop: 8 }}>
              {peerIndustryNews.map((item, idx) => (
                <div key={idx} className="news-item-card">
                  <div className="nic-top">
                    <div className="nic-badges">
                      <span className="event-type-tag">
                        {item.relevance_category === 'peer_competitor' ? 'Peer / Competitor' : 'Industry / Market'}
                      </span>
                    </div>
                    <SentimentPill sentiment={item.sentiment} />
                  </div>
                  <h4>{item.headline}</h4>
                  <p className="muted-caption">{item.relevance_reason}</p>
                  <div className="nic-footer">
                    <span>{item.source_name}</span>
                    <span><Calendar size={12} /> {item.published_display}</span>
                    {item.source_url && (
                      <a href={item.source_url} target="_blank" rel="noopener noreferrer" className="news-source-link">
                        Source <ExternalLink size={12} />
                      </a>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}
      </section>

      {/* G. SOURCE RETRIEVAL TRANSPARENCY (PRE-FILTER VS RETAINED) */}
      <section className="report-section-block tight-section">
        <div className="eyebrow">RETRIEVAL-LEVEL SOURCE DIAGNOSTICS (NOT FILTERED BY CATEGORY)</div>
        <h4>Source Retrieval &amp; Filtering Transparency</h4>
        {filterStats.raw_retrieved != null && (
          <p className="muted-caption" style={{ marginTop: 4, marginBottom: 10 }}>
            Raw items fetched: <strong>{filterStats.raw_retrieved}</strong> · Duplicates merged:{' '}
            <strong>{filterStats.duplicates_removed || 0}</strong> · Outside {meta.lookback_days || 30}d window:{' '}
            <strong>{filterStats.excluded_outside_date_window || 0}</strong> · Undated excluded:{' '}
            <strong>{filterStats.excluded_undated || 0}</strong> · Peer/Industry separated:{' '}
            <strong>{filterStats.peer_or_industry_separated || 0}</strong> · Off-topic excluded:{' '}
            <strong>{filterStats.irrelevant_excluded || 0}</strong> · Retained Company-Specific:{' '}
            <strong>{filterStats.retained_company_specific ?? allCompanyItems.length}</strong>
          </p>
        )}
        <div className="source-diag-grid">
          {sourceDiagnostics.map((d, i) => (
            <div key={i} className={`source-diag-pill ${d.status === 'success_with_results' ? 'ok' : d.status === 'failed' ? 'warning' : ''}`}>
              <strong>{d.source}</strong>
              <span>
                Status: {d.status?.replace(/_/g, ' ')} · Raw retrieved: {d.raw_retrieved_count ?? d.count ?? 0} · Retained:{' '}
                {d.retained_count ?? 0}
              </span>
              <small className="muted-caption">{d.message}</small>
            </div>
          ))}
        </div>
        {meta.retrieved_at && (
          <p className="muted-caption" style={{ marginTop: 10, display: 'flex', alignItems: 'center', gap: 6 }}>
            <Clock size={12} /> Retrieval timestamp: {new Date(meta.retrieved_at).toLocaleString()} · Report generated:{' '}
            {meta.generated_at ? new Date(meta.generated_at).toLocaleString() : 'Latest'}
          </p>
        )}
        {report?.disclaimer && (
          <div className="ta-disclaimer-box" style={{ marginTop: 12 }}>
            <ShieldAlert size={16} />
            <span>{report.disclaimer}</span>
          </div>
        )}
      </section>
    </div>
  );
}
