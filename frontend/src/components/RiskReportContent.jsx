import {
  Activity,
  AlertCircle,
  AlertTriangle,
  ArrowDownRight,
  Building2,
  Calendar,
  CheckCircle2,
  Clock3,
  ExternalLink,
  FileWarning,
  GitCompare,
  Info,
  Scale,
  ShieldAlert,
  TrendingDown,
  TrendingUp,
} from 'lucide-react';
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';

const formatCurrency = (val, currency = '') => {
  if (val == null || Number.isNaN(Number(val))) return 'N/A';
  const prefix = currency ? `${currency} ` : '';
  return `${prefix}${Number(val).toLocaleString(undefined, {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
};

const riskBadgeClass = (category) => {
  const low = String(category || '').toLowerCase();
  if (low.includes('low')) return 'low';
  if (low.includes('high')) return 'high';
  if (low.includes('moderate')) return 'moderate';
  return 'insufficient';
};

const severityClass = (sev) => {
  const s = String(sev || '').toLowerCase();
  if (s === 'high') return 'neg';
  if (s === 'moderate') return 'mix';
  return 'neu';
};

function DrawdownTooltip({ active, payload, currency }) {
  if (!active || !payload || !payload.length) return null;
  const pt = payload[0].payload;
  return (
    <div className="chart-ohlcv-tooltip">
      <div className="tooltip-date-row">
        <span>Date:</span>
        <strong>{pt.formatted_date || pt.date}</strong>
      </div>
      <div className="tooltip-metrics-grid">
        <div className="tooltip-cell">
          <span className="t-label">Price:</span>
          <span className="t-val">{formatCurrency(pt.price, currency)}</span>
        </div>
        <div className="tooltip-cell">
          <span className="t-label">Running Peak:</span>
          <span className="t-val">{formatCurrency(pt.running_peak, currency)}</span>
        </div>
        <div className="tooltip-cell primary-cell">
          <span className="t-label">Drawdown:</span>
          <strong className="t-val text-red">{Number(pt.drawdown_percent).toFixed(2)}%</strong>
        </div>
      </div>
    </div>
  );
}

function VolatilityTooltip({ active, payload }) {
  if (!active || !payload || !payload.length) return null;
  const pt = payload[0].payload;
  return (
    <div className="chart-ohlcv-tooltip">
      <div className="tooltip-date-row">
        <span>Date:</span>
        <strong>{pt.formatted_date || pt.date}</strong>
      </div>
      <div className="tooltip-metrics-grid">
        <div className="tooltip-cell primary-cell">
          <span className="t-label">20D Ann. Volatility:</span>
          <strong className="t-val">{Number(pt.rolling_20d_volatility).toFixed(2)}%</strong>
        </div>
      </div>
    </div>
  );
}

export function RiskReportContent({ report, compact = false }) {
  if (!report) return null;

  const meta = report.meta || {};
  const overall = report.overall_risk_assessment || {};
  const vol = report.historical_volatility || {};
  const mdd = report.maximum_drawdown || {};
  const finRisks = report.financial_risks || {};
  const secRisks = report.sector_and_business_risks || {};
  const conflicts = report.conflicting_findings || {};
  const completeness = report.missing_or_outdated_info || {};
  const scenarios = report.alternative_scenarios || {};
  const limitations = report.uncertainty_and_limitations || [];

  const currency = meta.currency || vol.currency || mdd.currency || '';
  const overallCat = overall.category || 'Insufficient Data';
  const badgeSlug = riskBadgeClass(overallCat);
  const ddSeries = mdd.series || [];
  const volSeries = vol.series || [];

  return (
    <div className={`risk-report-body ${compact ? 'compact-risk-embed' : ''}`}>
      {/* 1. OVERALL RISK ASSESSMENT BANNER */}
      <section className="report-section-block tight-section">
        <div className="risk-overview-top">
          <div>
            <div className="eyebrow">OVERALL RISK ASSESSMENT</div>
            <h3>
              {meta.company_name || meta.ticker} ({meta.ticker}) — Multi-Agent Risk Evaluation
            </h3>
            <p className="muted-caption" style={{ marginTop: 4 }}>
              Window: <strong>{meta.analysis_period || '1 Year'}</strong> ·{' '}
              Trading Days: <strong>{vol.trading_days_analyzed ?? 0}</strong> ·{' '}
              Data Completeness: <strong>{completeness.completeness_score_percent ?? 0}%</strong>
              {meta.latest_trading_date && ` · Latest Price Date: ${meta.latest_trading_date}`}
            </p>
          </div>

          <div className={`risk-overall-badge ${badgeSlug}`}>
            <span className="eyebrow" style={{ marginBottom: 2 }}>RISK CATEGORY</span>
            <strong>{overallCat}</strong>
            <small>
              {overall.normalized_risk_score != null
                ? `Composite Score: ${Number(overall.normalized_risk_score).toFixed(1)} / 100`
                : 'Essential data incomplete'}
            </small>
          </div>
        </div>

        {/* Scoring Pillar Breakdown */}
        <div className="risk-pillar-grid">
          {(overall.components || []).map((c, idx) => (
            <div key={idx} className={`risk-pillar-card ${c.status === 'unavailable' ? 'unavail' : ''}`}>
              <div className="rpc-head">
                <span>{c.pillar}</span>
                <strong>
                  {c.status === 'evaluated'
                    ? `${c.earned_points}/${c.max_points} pts`
                    : 'Unavailable'}
                </strong>
              </div>
              <small className={`rpc-rating ${String(c.rating || '').toLowerCase()}`}>
                {c.rating}
              </small>
              <p className="rpc-detail">{c.detail}</p>
            </div>
          ))}
        </div>

        {overall.reasons?.length > 0 && (
          <div className="risk-reasons-box">
            <strong>Assessment Basis:</strong>
            <ul>
              {overall.reasons.map((r, idx) => (
                <li key={idx}>{r}</li>
              ))}
            </ul>
          </div>
        )}
      </section>

      {/* 2 & 3. HISTORICAL VOLATILITY & MAXIMUM DRAWDOWN */}
      <section className="report-section-block tight-section">
        <div className="eyebrow">QUANTITATIVE MARKET RISK (252-DAY ANNUALIZATION)</div>
        <h4>Historical Volatility &amp; Maximum Drawdown</h4>

        <div className="risk-quant-grid">
          {/* Historical Volatility Card */}
          <div className="risk-quant-card">
            <div className="rqc-top">
              <div className="rqc-title">
                <Activity size={17} />
                <span>Historical Volatility</span>
              </div>
              <span className={`risk-mini-pill ${riskBadgeClass(vol.risk_level)}`}>
                {vol.classification || 'Insufficient Data'}
              </span>
            </div>

            <div className="rqc-metrics-row">
              <div>
                <small>Annualized (252d)</small>
                <strong>
                  {vol.annualized_volatility_percent != null
                    ? `${Number(vol.annualized_volatility_percent).toFixed(2)}%`
                    : 'N/A'}
                </strong>
              </div>
              <div>
                <small>Daily Return Std Dev</small>
                <strong>
                  {vol.daily_volatility_percent != null
                    ? `${Number(vol.daily_volatility_percent).toFixed(3)}%`
                    : 'N/A'}
                </strong>
              </div>
              <div>
                <small>Return Samples</small>
                <strong>{vol.return_observations ?? 0}</strong>
              </div>
            </div>

            <p className="risk-expl-copy">{vol.explanation}</p>

            {volSeries.length >= 2 && (
              <div className="risk-mini-chart">
                <div className="rmc-label">Rolling 20-Day Annualized Volatility (%)</div>
                <div style={{ width: '100%', height: 170 }}>
                  <ResponsiveContainer width="100%" height="100%">
                    <AreaChart data={volSeries} margin={{ top: 6, right: 8, left: -12, bottom: 0 }}>
                      <defs>
                        <linearGradient id="riskVolGrad" x1="0" y1="0" x2="0" y2="1">
                          <stop offset="5%" stopColor="#8c78ff" stopOpacity={0.35} />
                          <stop offset="95%" stopColor="#8c78ff" stopOpacity={0.02} />
                        </linearGradient>
                      </defs>
                      <CartesianGrid strokeDasharray="3 3" stroke="#1e2d45" />
                      <XAxis dataKey="formatted_date" stroke="#6b7c96" fontSize={10} minTickGap={35} />
                      <YAxis stroke="#6b7c96" fontSize={10} tickFormatter={(v) => `${v}%`} />
                      <Tooltip content={<VolatilityTooltip />} />
                      <Area
                        type="monotone"
                        dataKey="rolling_20d_volatility"
                        stroke="#a99cff"
                        strokeWidth={2}
                        fill="url(#riskVolGrad)"
                      />
                    </AreaChart>
                  </ResponsiveContainer>
                </div>
              </div>
            )}
          </div>

          {/* Maximum Drawdown Card */}
          <div className="risk-quant-card">
            <div className="rqc-top">
              <div className="rqc-title">
                <TrendingDown size={17} />
                <span>Maximum Drawdown</span>
              </div>
              <span className={`risk-mini-pill ${riskBadgeClass(mdd.risk_level)}`}>
                {mdd.risk_level || 'Insufficient Data'} Downside
              </span>
            </div>

            <div className="rqc-metrics-row">
              <div>
                <small>Max Drawdown</small>
                <strong className="text-red">
                  {mdd.maximum_drawdown_percent != null
                    ? `${Number(mdd.maximum_drawdown_percent).toFixed(2)}%`
                    : 'N/A'}
                </strong>
              </div>
              <div>
                <small>Peak ({mdd.peak_date_formatted || mdd.peak_date || '—'})</small>
                <strong>{formatCurrency(mdd.peak_price, currency)}</strong>
              </div>
              <div>
                <small>Trough ({mdd.trough_date_formatted || mdd.trough_date || '—'})</small>
                <strong>{formatCurrency(mdd.trough_price, currency)}</strong>
              </div>
            </div>

            <p className="risk-expl-copy">{mdd.explanation}</p>

            {ddSeries.length >= 2 && (
              <div className="risk-mini-chart">
                <div className="rmc-label">Historical Drawdown Curve from Running Peak (%)</div>
                <div style={{ width: '100%', height: 170 }}>
                  <ResponsiveContainer width="100%" height="100%">
                    <AreaChart data={ddSeries} margin={{ top: 6, right: 8, left: -12, bottom: 0 }}>
                      <defs>
                        <linearGradient id="riskDdGrad" x1="0" y1="0" x2="0" y2="1">
                          <stop offset="5%" stopColor="#ef4444" stopOpacity={0.05} />
                          <stop offset="95%" stopColor="#ef4444" stopOpacity={0.38} />
                        </linearGradient>
                      </defs>
                      <CartesianGrid strokeDasharray="3 3" stroke="#1e2d45" />
                      <XAxis dataKey="formatted_date" stroke="#6b7c96" fontSize={10} minTickGap={35} />
                      <YAxis stroke="#6b7c96" fontSize={10} tickFormatter={(v) => `${v}%`} />
                      <Tooltip content={<DrawdownTooltip currency={currency} />} />
                      <Area
                        type="monotone"
                        dataKey="drawdown_percent"
                        stroke="#f87171"
                        strokeWidth={2}
                        fill="url(#riskDdGrad)"
                      />
                    </AreaChart>
                  </ResponsiveContainer>
                </div>
              </div>
            )}
          </div>
        </div>
      </section>

      {/* 4 & 5. FINANCIAL RISKS + SECTOR & BUSINESS RISKS */}
      <section className="report-section-block tight-section">
        <div className="risk-two-col">
          {/* 4. Financial Risks */}
          <div className="risk-panel">
            <div className="rqc-top">
              <div className="rqc-title">
                <Scale size={17} />
                <span>Financial Risks (Fundamental Agent)</span>
              </div>
              <span className={`risk-mini-pill ${riskBadgeClass(finRisks.risk_level)}`}>
                {finRisks.risk_level || 'Unavailable'}
              </span>
            </div>
            <p className="muted-caption" style={{ marginBottom: 10 }}>{finRisks.summary}</p>

            {finRisks.status !== 'ready' ? (
              <div className="risk-unavail-note">
                <Info size={15} />
                <span>Fundamental financial metrics could not be evaluated until Fundamental Analysis completes.</span>
              </div>
            ) : (finRisks.risks || []).length === 0 ? (
              <div className="risk-ok-note">
                <CheckCircle2 size={15} />
                <span>No material profitability, leverage, liquidity, or cash-flow weaknesses triggered.</span>
              </div>
            ) : (
              <div className="risk-items-list">
                {finRisks.risks.map((fr, idx) => (
                  <div key={idx} className="risk-item-row">
                    <div className="rir-head">
                      <strong>{fr.title}</strong>
                      <span className={`news-sent-pill ${severityClass(fr.severity)}`}>{fr.severity}</span>
                    </div>
                    <div className="rir-meta">
                      <span>{fr.metric_name}: <strong>{fr.observed_value}</strong></span>
                    </div>
                    <p>{fr.explanation}</p>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* 5. Sector & Business Risks */}
          <div className="risk-panel">
            <div className="rqc-top">
              <div className="rqc-title">
                <Building2 size={17} />
                <span>Sector &amp; Business Risks (News Agent)</span>
              </div>
              <span className={`risk-mini-pill ${riskBadgeClass(secRisks.risk_level)}`}>
                {secRisks.risk_level || 'Unavailable'}
              </span>
            </div>
            <p className="muted-caption" style={{ marginBottom: 10 }}>
              {secRisks.sector && <>Sector: <strong>{secRisks.sector}</strong> · </>}
              {secRisks.summary}
            </p>

            {secRisks.status !== 'ready' ? (
              <div className="risk-unavail-note">
                <Info size={15} />
                <span>Sector, regulatory, and corporate headline risks could not be evaluated until News &amp; Sentiment Analysis completes.</span>
              </div>
            ) : (secRisks.risks || []).length === 0 ? (
              <div className="risk-ok-note">
                <CheckCircle2 size={15} />
                <span>No adverse regulatory, legal, operational, or corporate risk headlines detected in the window.</span>
              </div>
            ) : (
              <div className="risk-items-list">
                {secRisks.risks.map((sr, idx) => (
                  <div key={idx} className="risk-item-row">
                    <div className="rir-head">
                      <span className="event-type-tag">{sr.category}</span>
                      <span className={`news-sent-pill ${severityClass(sr.severity)}`}>{sr.severity}</span>
                    </div>
                    <strong className="rir-title">{sr.title}</strong>
                    <p>{sr.detail}</p>
                    <div className="rir-foot">
                      <span>{sr.source_name}</span>
                      <span><Calendar size={11} /> {sr.published_at}</span>
                      {sr.source_url && (
                        <a href={sr.source_url} target="_blank" rel="noopener noreferrer" className="news-source-link">
                          Source <ExternalLink size={11} />
                        </a>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </section>

      {/* 6. CONFLICTING FINDINGS ACROSS AGENTS */}
      <section className="report-section-block tight-section">
        <div className="eyebrow">CROSS-AGENT VERIFICATION</div>
        <h4>Conflicting Findings Across Agents</h4>
        <p className="muted-caption" style={{ marginBottom: 12 }}>{conflicts.summary}</p>

        {Object.keys(conflicts.agent_stances || {}).length > 0 && (
          <div className="risk-stance-strip">
            {Object.values(conflicts.agent_stances).map((st, idx) => (
              <div key={idx} className="risk-stance-chip">
                <small>{st.agent}</small>
                <strong>{st.label}</strong>
              </div>
            ))}
          </div>
        )}

        {(conflicts.conflicts || []).length > 0 ? (
          <div className="conflict-list" style={{ marginTop: 12 }}>
            {conflicts.conflicts.map((cf, idx) => (
              <div key={idx} className="conflict-card">
                <div className="conflict-head">
                  <GitCompare size={15} />
                  <strong>{(cf.agents_involved || []).join(' vs ')}</strong>
                  <span className="conflict-resolution-pill">{cf.severity} Tension</span>
                </div>
                <div className="conflict-pair">
                  <div className="cp-side">
                    <small>{cf.agents_involved?.[0] || 'Agent A'}</small>
                    <p>{cf.agent_a_finding}</p>
                  </div>
                  <div className="cp-side">
                    <small>{cf.agents_involved?.[1] || 'Agent B'}</small>
                    <p>{cf.agent_b_finding}</p>
                  </div>
                </div>
                <p className="conflict-subject"><strong>Why findings differ:</strong> {cf.why_they_differ}</p>
                <p className="conflict-diff"><strong>Risk / uncertainty implication:</strong> {cf.risk_and_uncertainty}</p>
              </div>
            ))}
          </div>
        ) : (
          <div className="risk-ok-note" style={{ marginTop: 10 }}>
            <CheckCircle2 size={15} />
            <span>No direct contradictions across the completed agents.</span>
          </div>
        )}

        {(conflicts.perspective_notes || []).length > 0 && (
          <div className="uncertainty-list" style={{ marginTop: 10 }}>
            {conflicts.perspective_notes.map((pn, idx) => (
              <div key={idx} className="uncertainty-row">
                <Info size={14} />
                <span>{pn}</span>
              </div>
            ))}
          </div>
        )}
      </section>

      {/* 7. MISSING OR OUTDATED INFORMATION DETECTION */}
      <section className="report-section-block tight-section">
        <div className="eyebrow">DATA COMPLETENESS &amp; FRESHNESS AUDIT</div>
        <h4>Missing, Incomplete, or Outdated Information</h4>
        <p className="muted-caption" style={{ marginBottom: 12 }}>{completeness.summary_note}</p>

        <div className="risk-completeness-grid">
          <div className="rcg-box">
            <strong>Unavailable / Missing Sources ({(completeness.missing_agents || []).length})</strong>
            {(completeness.missing_agents || []).length === 0 ? (
              <p className="muted-caption">All core market and agent sources are present.</p>
            ) : (
              <ul>
                {completeness.missing_agents.map((m, i) => (
                  <li key={i}><strong>{m.source}:</strong> {m.reason}</li>
                ))}
              </ul>
            )}
          </div>

          <div className="rcg-box">
            <strong>Outdated Information ({(completeness.outdated_items || []).length})</strong>
            {(completeness.outdated_items || []).length === 0 ? (
              <p className="muted-caption">All available reports satisfy freshness limits.</p>
            ) : (
              <ul>
                {completeness.outdated_items.map((o, i) => (
                  <li key={i}><strong>{o.source}</strong> ({o.timestamp}): {o.reason}</li>
                ))}
              </ul>
            )}
          </div>

          <div className="rcg-box">
            <strong>Incomplete Coverage &amp; Unevaluated Scope</strong>
            {(completeness.incomplete_items || []).length === 0 && (completeness.unevaluated_areas || []).length === 0 ? (
              <p className="muted-caption">No incomplete data or unevaluated dimensions flagged.</p>
            ) : (
              <ul>
                {(completeness.incomplete_items || []).map((inc, i) => (
                  <li key={`inc-${i}`}><strong>{inc.source}:</strong> {inc.reason}</li>
                ))}
                {(completeness.unevaluated_areas || []).map((ua, i) => (
                  <li key={`ua-${i}`}><strong>Not evaluated:</strong> {ua}</li>
                ))}
              </ul>
            )}
          </div>
        </div>
      </section>

      {/* 8, 9, 10. ALTERNATIVE SCENARIO ANALYSIS */}
      <section className="report-section-block tight-section">
        <div className="eyebrow">EVIDENCE-BASED SCENARIOS (NON-PREDICTIVE)</div>
        <h4>Alternative Scenario Analysis</h4>
        <p className="muted-caption" style={{ marginBottom: 12 }}>{scenarios.note}</p>

        <div className="risk-scenarios-grid">
          <article className="risk-scenario-card pos">
            <div className="rsc-head">
              <TrendingUp size={16} />
              <strong>{scenarios.positive_scenario?.title || 'Positive Scenario'}</strong>
            </div>
            <p className="muted-caption">{scenarios.positive_scenario?.summary}</p>
            <ul>
              {(scenarios.positive_scenario?.conditions || []).map((c, idx) => (
                <li key={idx}>{c}</li>
              ))}
            </ul>
          </article>

          <article className="risk-scenario-card neg">
            <div className="rsc-head">
              <ArrowDownRight size={16} />
              <strong>{scenarios.negative_scenario?.title || 'Negative Scenario'}</strong>
            </div>
            <p className="muted-caption">{scenarios.negative_scenario?.summary}</p>
            <ul>
              {(scenarios.negative_scenario?.conditions || []).map((c, idx) => (
                <li key={idx}>{c}</li>
              ))}
            </ul>
          </article>

          <article className="risk-scenario-card neu">
            <div className="rsc-head">
              <Clock3 size={16} />
              <strong>{scenarios.neutral_scenario?.title || 'Neutral Scenario'}</strong>
            </div>
            <p className="muted-caption">{scenarios.neutral_scenario?.summary}</p>
            <ul>
              {(scenarios.neutral_scenario?.conditions || []).map((c, idx) => (
                <li key={idx}>{c}</li>
              ))}
            </ul>
          </article>
        </div>
      </section>

      {/* 11. UNCERTAINTY AND LIMITATIONS */}
      <section className="report-section-block tight-section">
        <div className="eyebrow">METHODOLOGICAL BOUNDARIES &amp; HISTORICAL VS FUTURE DISTINCTION</div>
        <h4>Uncertainty and Limitations</h4>
        <div className="uncertainty-list" style={{ marginTop: 10 }}>
          {limitations.map((lim, idx) => (
            <div key={idx} className="uncertainty-row">
              <FileWarning size={15} />
              <div>
                <strong>{lim.area}:</strong> {lim.detail}
              </div>
            </div>
          ))}
        </div>

        {report.disclaimer && (
          <div className="ta-disclaimer-box" style={{ marginTop: 14 }}>
            <ShieldAlert size={16} />
            <span>{report.disclaimer}</span>
          </div>
        )}
      </section>
    </div>
  );
}
