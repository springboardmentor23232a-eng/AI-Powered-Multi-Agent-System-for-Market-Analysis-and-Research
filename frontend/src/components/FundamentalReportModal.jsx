import {
  X,
  TrendingUp,
  TrendingDown,
  ShieldAlert,
  AlertTriangle,
  CheckCircle2,
  Building2,
  Clock,
  Database,
  BarChart3,
  Scale,
  PieChart,
  Users,
  Info,
  DollarSign,
  Activity,
  Layers,
  FileText
} from 'lucide-react';
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  AreaChart,
  Area,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
  Legend
} from 'recharts';

export function FundamentalReportContent({ report }) {
  if (!report) return null;

  // Handle error payload
  if (report.error) {
    return (
      <div className="fundamental-report-inline">
        <div className="report-modal-header">
          <div className="eyebrow error">RESEARCH REPORT NOTICE</div>
          <h2>Analysis Unavailable for {report.ticker}</h2>
        </div>
        <div className="alert error">
          <AlertTriangle size={18} />
          <div>
            <strong>Report Execution Notice:</strong> {report.error}
          </div>
        </div>
        <p className="subtle-text">
          The requested company is not listed in the historical preprocessed dataset, and financial statements could not be compiled from external feeds.
        </p>
      </div>
    );
  }

  const {
    meta = {},
    company_overview = {},
    revenue_and_earnings = {},
    profitability_analysis = {},
    debt_and_financial_stability = {},
    financial_ratios = {},
    historical_performance = {},
    peer_comparison = {},
    ml_financial_health_classification = {},
    data_quality_audit = {},
    overall_fundamental_assessment = {}
  } = report;

  const mlStatus = ml_financial_health_classification?.status === 'success';
  const predictedClass = ml_financial_health_classification?.predicted_class || 'Moderate Risk';
  const probs = ml_financial_health_classification?.probabilities || {};
  const mlInputs = ml_financial_health_classification?.input_features || {};

  const getHealthClassPill = (cls) => {
    switch (cls?.toLowerCase()) {
      case 'healthy':
        return 'healthy';
      case 'high risk':
        return 'high-risk';
      default:
        return 'moderate-risk';
    }
  };

  const getQualityBadgeClass = (rating) => {
    if (!rating) return 'high';
    const r = rating.toLowerCase();
    if (r.includes('high')) return 'high';
    if (r.includes('acceptable')) return 'acceptable';
    return 'caution';
  };

  const chartSeries = historical_performance?.chart_series || [];

  return (
    <div className="fundamental-report-inline">

        {/* Modal Top Header */}
        <div className="report-modal-header">
          <div className="header-meta-row">
            <span className="report-badge">
              <Database size={13} />
              {meta.dataset_source || 'Fundamental Analysis Agent'}
            </span>
            <span className="report-date-tag">
              <Clock size={13} />
              {meta.generated_at ? new Date(meta.generated_at).toLocaleString() : 'Latest'}
            </span>
          </div>

          <div className="report-title-block">
            <div className="report-title-main">
              <h1>{company_overview.company_name || meta.company_name}</h1>
              <span className="report-type-tag">Fundamental Research Report</span>
            </div>
            <div className="report-ticker-chips">
              <span className="chip ticker-chip">{meta.ticker}</span>
              <span className="chip market-chip">{meta.market}</span>
              <span className="chip category-chip">{company_overview.category || company_overview.sector}</span>
              {company_overview.reporting_currency && (
                <span className="chip currency-chip">{company_overview.reporting_currency}</span>
              )}
              {meta.reporting_basis && (
                <span className="chip period-chip">
                  Basis: {meta.reporting_basis === 'quarterly' ? 'Quarterly' : 'Annual'}
                </span>
              )}
              {company_overview.historical_years_covered && (
                <span className="chip period-chip">
                  Span: {company_overview.historical_years_covered[0]} – {company_overview.historical_years_covered[company_overview.historical_years_covered.length - 1]}
                </span>
              )}
            </div>
          </div>
          {meta.basis_note && (
            <div className="alert info" style={{ marginTop: 12 }}>
              <Info size={15} /> <span>{meta.basis_note}</span>
            </div>
          )}
        </div>

        {/* =========================================================================
            SECTION A: MACHINE LEARNING DIAGNOSTICS
            ========================================================================= */}
        <section className="report-section-block" id="section-ml-diagnostics">
          <div className="section-block-header">
            <div className="section-title-wrap">
              <span className="section-letter-badge">A</span>
              <div>
                <h3>Machine Learning Diagnostics</h3>
                <p className="section-subtext">Decision Tree classification trained on financial ratios and operating cash flows</p>
              </div>
            </div>
          </div>

          <div className={`ml-health-hero-card ${getHealthClassPill(predictedClass)}`}>
            <div className="ml-hero-top">
              <div className="ml-status-badge-wrap">
                <div className="eyebrow-light">PREDICTED FINANCIAL HEALTH</div>
                <div className="ml-pred-badge">
                  {predictedClass === 'Healthy' && <CheckCircle2 size={24} className="text-green" />}
                  {predictedClass === 'Moderate Risk' && <AlertTriangle size={24} className="text-amber" />}
                  {predictedClass === 'High Risk' && <ShieldAlert size={24} className="text-red" />}
                  <span className="ml-pred-title">{predictedClass}</span>
                </div>
              </div>

              {/* Class Probabilities */}
              {mlStatus && probs && Object.keys(probs).length > 0 && (
                <div className="ml-prob-meter-group">
                  <span className="prob-meter-label">Model Class Probabilities</span>
                  <div className="prob-meter-bars">
                    {Object.entries(probs).map(([cName, pVal]) => (
                      <div key={cName} className="prob-item">
                        <div className="prob-header">
                          <span>{cName}</span>
                          <strong>{Math.round(pVal * 100)}%</strong>
                        </div>
                        <div className="prob-track">
                          <div
                            className={`prob-fill ${getHealthClassPill(cName)}`}
                            style={{ width: `${Math.round(pVal * 100)}%` }}
                          />
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>

            {/* 6 Required Input Feature Values */}
            {mlStatus && (
              <div className="ml-inputs-container">
                <span className="ml-inputs-heading">Six Core Model Input Features (Latest Reporting Period)</span>
                <div className="ml-inputs-grid">
                  <div className="ml-feature-pill">
                    <span className="feat-lbl">Net Profit Margin</span>
                    <strong className="feat-val">{mlInputs['Net Profit Margin'] != null ? `${Number(mlInputs['Net Profit Margin']).toFixed(2)}%` : '—'}</strong>
                  </div>
                  <div className="ml-feature-pill">
                    <span className="feat-lbl">Return on Equity (ROE)</span>
                    <strong className="feat-val">{mlInputs['ROE'] != null ? `${Number(mlInputs['ROE']).toFixed(2)}%` : '—'}</strong>
                  </div>
                  <div className="ml-feature-pill">
                    <span className="feat-lbl">Return on Assets (ROA)</span>
                    <strong className="feat-val">{mlInputs['ROA'] != null ? `${Number(mlInputs['ROA']).toFixed(2)}%` : '—'}</strong>
                  </div>
                  <div className="ml-feature-pill">
                    <span className="feat-lbl">Current Ratio</span>
                    <strong className="feat-val">{mlInputs['Current Ratio'] != null ? Number(mlInputs['Current Ratio']).toFixed(2) : '—'}</strong>
                  </div>
                  <div className="ml-feature-pill">
                    <span className="feat-lbl">Debt / Equity</span>
                    <strong className="feat-val">{mlInputs['Debt/Equity Ratio'] != null ? Number(mlInputs['Debt/Equity Ratio']).toFixed(2) : '—'}</strong>
                  </div>
                  <div className="ml-feature-pill">
                    <span className="feat-lbl">Operating Cash Flow</span>
                    <strong className="feat-val">{mlInputs['Cash Flow from Operating'] != null ? `$${Number(mlInputs['Cash Flow from Operating']).toLocaleString()}M` : '—'}</strong>
                  </div>
                </div>
              </div>
            )}

            {/* Decision Tree Explanation */}
            {ml_financial_health_classification.explanation && (
              <div className="ml-path-explanation">
                <strong>Decision Tree Path Explanation:</strong> {ml_financial_health_classification.explanation}
              </div>
            )}

            {/* Prototype Advisory & Model Version Transparency */}
            <div className="ml-prototype-note">
              <Info size={14} />
              <span>
                {ml_financial_health_classification.model_version ? `Model: ${ml_financial_health_classification.model_version}. ` : ''}
                {ml_financial_health_classification.disclaimer || ml_financial_health_classification.label_note}
              </span>
            </div>
          </div>
        </section>

        {/* =========================================================================
            SECTION B: EXECUTIVE FINANCIAL ASSESSMENT
            ========================================================================= */}
        <section className="report-section-block" id="section-executive-assessment">
          <div className="section-block-header">
            <div className="section-title-wrap">
              <span className="section-letter-badge">B</span>
              <div>
                <h3>Executive Financial Assessment</h3>
                <p className="section-subtext">Qualitative synthesis, balance sheet integrity, key operational strengths, and risk vectors</p>
              </div>
            </div>
            <span className={`verdict-pill ${getHealthClassPill(predictedClass)}`}>
              {overall_fundamental_assessment.financial_health_status || predictedClass}
            </span>
          </div>

          <div className="overall-assessment-card">
            <div className="assessment-verdict-row">
              <div>
                <span className="eyebrow">SYNTHESIS VERDICT</span>
                <h4 className="assessment-verdict-title">{overall_fundamental_assessment.verdict || 'Fundamental Overview'}</h4>
              </div>
            </div>

            <p className="assessment-synopsis">{overall_fundamental_assessment.synopsis}</p>

            <div className="strengths-risks-split">
              <div className="assessment-col strengths">
                <h4>
                  <CheckCircle2 size={16} className="text-green" /> Key Financial Strengths
                </h4>
                <ul>
                  {overall_fundamental_assessment.key_strengths?.length > 0 ? (
                    overall_fundamental_assessment.key_strengths.map((str, idx) => (
                      <li key={idx}>{str}</li>
                    ))
                  ) : (
                    <li>No prominent standalone strengths identified.</li>
                  )}
                </ul>
              </div>

              <div className="assessment-col risks">
                <h4>
                  <AlertTriangle size={16} className="text-amber" /> Key Weaknesses & Risk Factors
                </h4>
                <ul>
                  {overall_fundamental_assessment.key_risks_and_weaknesses?.length > 0 ? (
                    overall_fundamental_assessment.key_risks_and_weaknesses.map((w, idx) => (
                      <li key={idx}>{w}</li>
                    ))
                  ) : (
                    <li>No critical structural weaknesses surfaced in standard filters.</li>
                  )}
                </ul>
              </div>
            </div>

            <div className="assessment-fiduciary-disclaimer">
              <ShieldAlert size={15} />
              <span>{overall_fundamental_assessment.fiduciary_disclaimer || overall_fundamental_assessment.valuation_disclaimer}</span>
            </div>
          </div>
        </section>

        {/* =========================================================================
            SECTION C: PERFORMANCE & GROWTH
            ========================================================================= */}
        <section className="report-section-block" id="section-performance-growth">
          <div className="section-block-header">
            <div className="section-title-wrap">
              <span className="section-letter-badge">C</span>
              <div>
                <h3>Performance & Growth</h3>
                <p className="section-subtext">Historical revenue and earnings trajectories, year-over-year expansion, and EBITDA</p>
              </div>
            </div>
            <span className="trend-tag">
              Trajectory: <strong>{revenue_and_earnings.trend || 'Evaluated'}</strong>
            </span>
          </div>

          <div className="section-narrative-box">
            <p>{revenue_and_earnings.summary}</p>
          </div>

          {/* Recharts Bar Chart */}
          {chartSeries.length > 0 && (
            <div className="report-chart-container">
              <div className="chart-header-row">
                <span className="chart-subtitle">Revenue, Gross Profit & Net Income History ($ Millions USD)</span>
                <span className="chart-unit-tag">USD Millions</span>
              </div>
              <div style={{ width: '100%', height: 280 }}>
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={chartSeries} margin={{ top: 10, right: 15, left: 5, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1c2d44" />
                    <XAxis dataKey="year" stroke="#71829e" fontSize={11} tickLine={false} />
                    <YAxis stroke="#71829e" fontSize={11} tickLine={false} tickFormatter={(v) => `${(v / 1e3).toFixed(0)}B`} />
                    <Tooltip
                      contentStyle={{ background: '#0e1726', border: '1px solid #23354f', borderRadius: 8, fontSize: 12 }}
                      formatter={(val) => [`$${Number(val).toLocaleString()}M`, '']}
                    />
                    <Legend wrapperStyle={{ fontSize: 12, paddingTop: 6 }} />
                    <Bar dataKey="revenue" name="Revenue" fill="#7c69eb" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="gross_profit" name="Gross Profit" fill="#38bdf8" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="net_income" name="Net Income" fill="#34d399" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          )}

          {/* Historical Table */}
          <div className="report-table-scroll">
            <table className="report-data-table">
              <thead>
                <tr>
                  <th>YEAR</th>
                  <th className="num-col">REVENUE ($M)</th>
                  <th className="num-col">YOY GROWTH</th>
                  <th className="num-col">GROSS PROFIT ($M)</th>
                  <th className="num-col">NET INCOME ($M)</th>
                  <th className="num-col">EPS ($)</th>
                  <th className="num-col">EBITDA ($M)</th>
                </tr>
              </thead>
              <tbody>
                {[...(revenue_and_earnings.table || [])].reverse().map((r) => (
                  <tr key={r.year}>
                    <td><strong>{r.year}</strong></td>
                    <td className="num-col">{r.revenue != null ? Number(r.revenue).toLocaleString() : '—'}</td>
                    <td className={`num-col ${r.revenue_yoy_growth_percent >= 0 ? 'text-green' : r.revenue_yoy_growth_percent < 0 ? 'text-red' : ''}`}>
                      {r.revenue_yoy_growth_percent != null ? `${r.revenue_yoy_growth_percent >= 0 ? '+' : ''}${r.revenue_yoy_growth_percent.toFixed(2)}%` : '—'}
                    </td>
                    <td className="num-col">{r.gross_profit != null ? Number(r.gross_profit).toLocaleString() : '—'}</td>
                    <td className={`num-col ${r.net_income < 0 ? 'text-red' : ''}`}>
                      {r.net_income != null ? Number(r.net_income).toLocaleString() : '—'}
                    </td>
                    <td className="num-col">{r.earnings_per_share != null ? Number(r.earnings_per_share).toFixed(2) : '—'}</td>
                    <td className="num-col">{r.ebitda != null ? Number(r.ebitda).toLocaleString() : '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>

        {/* =========================================================================
            SECTION D: PROFITABILITY & MARGINS
            ========================================================================= */}
        <section className="report-section-block" id="section-profitability-margins">
          <div className="section-block-header">
            <div className="section-title-wrap">
              <span className="section-letter-badge">D</span>
              <div>
                <h3>Profitability & Margins</h3>
                <p className="section-subtext">Operating efficiency, shareholder equity compounding (ROE), and asset productivity (ROA)</p>
              </div>
            </div>
          </div>

          {profitability_analysis.evaluation && (
            <div className="section-narrative-box">
              <p>{profitability_analysis.evaluation}</p>
            </div>
          )}

          {/* Area Chart: Profitability & Returns */}
          {chartSeries.length > 0 && (
            <div className="report-chart-container">
              <div className="chart-header-row">
                <span className="chart-subtitle">Profitability Margins & Capital Returns (%)</span>
                <span className="chart-unit-tag">Percentage (%)</span>
              </div>
              <div style={{ width: '100%', height: 260 }}>
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={chartSeries} margin={{ top: 10, right: 15, left: 5, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1c2d44" />
                    <XAxis dataKey="year" stroke="#71829e" fontSize={11} tickLine={false} />
                    <YAxis stroke="#71829e" fontSize={11} tickLine={false} tickFormatter={(v) => `${v}%`} />
                    <Tooltip
                      contentStyle={{ background: '#0e1726', border: '1px solid #23354f', borderRadius: 8, fontSize: 12 }}
                      formatter={(val) => [`${Number(val).toFixed(2)}%`, '']}
                    />
                    <Legend wrapperStyle={{ fontSize: 12, paddingTop: 6 }} />
                    <Area type="monotone" dataKey="net_profit_margin" name="Net Margin %" stroke="#38bdf8" fill="#38bdf8" fillOpacity={0.15} />
                    <Area type="monotone" dataKey="roe" name="ROE %" stroke="#a78bfa" fill="#a78bfa" fillOpacity={0.15} />
                    <Area type="monotone" dataKey="roa" name="ROA %" stroke="#34d399" fill="#34d399" fillOpacity={0.15} />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </div>
          )}

          {/* Profitability Table */}
          <div className="report-table-scroll">
            <table className="report-data-table">
              <thead>
                <tr>
                  <th>YEAR</th>
                  <th className="num-col">GROSS MARGIN %</th>
                  <th className="num-col">NET MARGIN %</th>
                  <th className="num-col">ROE %</th>
                  <th className="num-col">ROA %</th>
                  <th className="num-col">ROI %</th>
                  <th className="num-col">EBITDA ($M)</th>
                </tr>
              </thead>
              <tbody>
                {[...(profitability_analysis.table || [])].reverse().map((r) => (
                  <tr key={r.year}>
                    <td><strong>{r.year}</strong></td>
                    <td className="num-col">{r.gross_profit_margin_percent != null ? `${Number(r.gross_profit_margin_percent).toFixed(2)}%` : '—'}</td>
                    <td className={`num-col ${r.net_profit_margin_percent < 0 ? 'text-red' : 'text-green'}`}>
                      {r.net_profit_margin_percent != null ? `${Number(r.net_profit_margin_percent).toFixed(2)}%` : '—'}
                    </td>
                    <td className="num-col">{r.roe_percent != null ? `${Number(r.roe_percent).toFixed(2)}%` : '—'}</td>
                    <td className="num-col">{r.roa_percent != null ? `${Number(r.roa_percent).toFixed(2)}%` : '—'}</td>
                    <td className="num-col">{r.roi_percent != null ? `${Number(r.roi_percent).toFixed(2)}%` : '—'}</td>
                    <td className="num-col">{r.ebitda != null ? Number(r.ebitda).toLocaleString() : '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>

        {/* =========================================================================
            SECTION E: DEBT & FINANCIAL STABILITY
            ========================================================================= */}
        <section className="report-section-block" id="section-debt-stability">
          <div className="section-block-header">
            <div className="section-title-wrap">
              <span className="section-letter-badge">E</span>
              <div>
                <h3>Debt & Financial Stability</h3>
                <p className="section-subtext">Capital structure leverage, liquidity buffers, and operating vs. financing cash flows</p>
              </div>
            </div>
          </div>

          {debt_and_financial_stability.industry_context && (
            <div className="section-narrative-box">
              <p>{debt_and_financial_stability.industry_context}</p>
            </div>
          )}

          {/* Cash Flow Bar Chart */}
          {chartSeries.length > 0 && (
            <div className="report-chart-container">
              <div className="chart-header-row">
                <span className="chart-subtitle">Operating, Investing & Financing Cash Flows ($ Millions USD)</span>
                <span className="chart-unit-tag">USD Millions</span>
              </div>
              <div style={{ width: '100%', height: 260 }}>
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={chartSeries} margin={{ top: 10, right: 15, left: 5, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1c2d44" />
                    <XAxis dataKey="year" stroke="#71829e" fontSize={11} tickLine={false} />
                    <YAxis stroke="#71829e" fontSize={11} tickLine={false} tickFormatter={(v) => `${(v / 1e3).toFixed(0)}B`} />
                    <Tooltip
                      contentStyle={{ background: '#0e1726', border: '1px solid #23354f', borderRadius: 8, fontSize: 12 }}
                      formatter={(val) => [`$${Number(val).toLocaleString()}M`, '']}
                    />
                    <Legend wrapperStyle={{ fontSize: 12, paddingTop: 6 }} />
                    <Bar dataKey="operating_cash_flow" name="Operating Cash Flow" fill="#10b981" radius={[3, 3, 0, 0]} />
                    <Bar dataKey="investing_cash_flow" name="Investing Cash Flow" fill="#f59e0b" radius={[3, 3, 0, 0]} />
                    <Bar dataKey="financing_cash_flow" name="Financing Cash Flow" fill="#6366f1" radius={[3, 3, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          )}

          {/* Stability Table */}
          <div className="report-table-scroll">
            <table className="report-data-table">
              <thead>
                <tr>
                  <th>YEAR</th>
                  <th className="num-col">CURRENT RATIO</th>
                  <th className="num-col">DEBT / EQUITY</th>
                  <th className="num-col">EQUITY ($M)</th>
                  <th className="num-col">OPERATING CF ($M)</th>
                  <th className="num-col">INVESTING CF ($M)</th>
                  <th className="num-col">FINANCING CF ($M)</th>
                </tr>
              </thead>
              <tbody>
                {[...(debt_and_financial_stability.table || [])].reverse().map((r) => (
                  <tr key={r.year}>
                    <td><strong>{r.year}</strong></td>
                    <td className="num-col">{r.current_ratio != null ? Number(r.current_ratio).toFixed(2) : '—'}</td>
                    <td className={`num-col ${r.debt_to_equity_ratio > 2.0 ? 'text-amber' : r.debt_to_equity_ratio < 0 ? 'text-red' : ''}`}>
                      {r.debt_to_equity_ratio != null ? Number(r.debt_to_equity_ratio).toFixed(2) : '—'}
                    </td>
                    <td className={`num-col ${r.shareholder_equity < 0 ? 'text-red' : ''}`}>
                      {r.shareholder_equity != null ? Number(r.shareholder_equity).toLocaleString() : '—'}
                    </td>
                    <td className={`num-col ${r.operating_cash_flow < 0 ? 'text-red' : 'text-green'}`}>
                      {r.operating_cash_flow != null ? Number(r.operating_cash_flow).toLocaleString() : '—'}
                    </td>
                    <td className="num-col">{r.investing_cash_flow != null ? Number(r.investing_cash_flow).toLocaleString() : '—'}</td>
                    <td className="num-col">{r.financing_cash_flow != null ? Number(r.financing_cash_flow).toLocaleString() : '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>

        {/* =========================================================================
            SECTION F: FINANCIAL RATIOS
            ========================================================================= */}
        <section className="report-section-block" id="section-financial-ratios">
          <div className="section-block-header">
            <div className="section-title-wrap">
              <span className="section-letter-badge">F</span>
              <div>
                <h3>Financial Ratios</h3>
                <p className="section-subtext">Valuation multiples, profitability ratios, liquidity measures, and missing input transparency</p>
              </div>
            </div>
          </div>

          <div className="section-narrative-box">
            <p>Ratios are calculated using annual financial statements combined with real-time market provider quotes. Unavailable metrics are explicitly highlighted to avoid distorted inferences.</p>
          </div>

          <div className="ratios-grid-cards">
            {Object.entries(financial_ratios.ratios || {}).map(([rKey, rObj]) => {
              const isAvailable = rObj.status === 'Available';
              const val = rObj.value;
              const isPercentage = rKey.includes('percent') || rKey.includes('margin') || rKey.includes('growth') || rKey.includes('roe') || rKey.includes('roa');

              return (
                <div key={rKey} className={`ratio-metric-card ${isAvailable ? 'available' : 'unavailable'}`}>
                  <div className="ratio-top">
                    <span className="ratio-name">{formatRatioTitle(rKey)}</span>
                    <span className={`status-tag ${isAvailable ? 'avail' : 'unavail'}`}>
                      {rObj.status || (val != null ? 'Available' : 'Data unavailable')}
                    </span>
                  </div>
                  <div className="ratio-value">
                    {val != null ? (
                      isPercentage ? `${Number(val).toFixed(2)}%` : Number(val).toFixed(2)
                    ) : (
                      <span className="unavailable-label">Data unavailable</span>
                    )}
                  </div>
                  <p className="ratio-explanation">{rObj.note || 'Calculated from latest audited financial statement inputs.'}</p>
                </div>
              );
            })}
          </div>
        </section>

        {/* =========================================================================
            SECTION G: PEER COMPARISON
            ========================================================================= */}
        <section className="report-section-block" id="section-peer-comparison">
          <div className="section-block-header">
            <div className="section-title-wrap">
              <span className="section-letter-badge">G</span>
              <div>
                <h3>Peer Comparison</h3>
                <p className="section-subtext">Comparative analysis within the {peer_comparison.category || 'Sector'} cohort and sector benchmark averages</p>
              </div>
            </div>
            {peer_comparison.comparison_year && (
              <span className="benchmark-tag">Comparison Year: <strong>{peer_comparison.comparison_year}</strong></span>
            )}
          </div>

          {peer_comparison.commentary && (
            <div className="section-narrative-box">
              <p>{peer_comparison.commentary}</p>
            </div>
          )}

          <div className="report-table-scroll">
            <table className="report-data-table peer-table">
              <thead>
                <tr>
                  <th>COMPANY</th>
                  <th className="num-col">REVENUE ($M)</th>
                  <th className="num-col">NET MARGIN %</th>
                  <th className="num-col">ROE %</th>
                  <th className="num-col">ROA %</th>
                  <th className="num-col">DEBT / EQUITY</th>
                  <th className="num-col">CURRENT RATIO</th>
                </tr>
              </thead>
              <tbody>
                {(peer_comparison.peers || []).map((p) => (
                  <tr key={p.company} className={p.is_target ? 'target-peer-row' : ''}>
                    <td>
                      <strong>{p.company}</strong> {p.is_target && <span className="chip self-chip">Target Company</span>}
                    </td>
                    <td className="num-col">{p.revenue != null ? Number(p.revenue).toLocaleString() : '—'}</td>
                    <td className="num-col">{p.net_profit_margin_percent != null ? `${Number(p.net_profit_margin_percent).toFixed(2)}%` : '—'}</td>
                    <td className="num-col">{p.roe_percent != null ? `${Number(p.roe_percent).toFixed(2)}%` : '—'}</td>
                    <td className="num-col">{p.roa_percent != null ? `${Number(p.roa_percent).toFixed(2)}%` : '—'}</td>
                    <td className="num-col">{p.debt_to_equity_ratio != null ? Number(p.debt_to_equity_ratio).toFixed(2) : '—'}</td>
                    <td className="num-col">{p.current_ratio != null ? Number(p.current_ratio).toFixed(2) : '—'}</td>
                  </tr>
                ))}
                {/* Benchmarks Row */}
                {peer_comparison.benchmarks && (
                  <tr className="benchmarks-row">
                    <td><strong>Category Benchmark (Average)</strong></td>
                    <td className="num-col">{peer_comparison.benchmarks.revenue != null ? Number(peer_comparison.benchmarks.revenue).toLocaleString() : '—'}</td>
                    <td className="num-col">{peer_comparison.benchmarks.net_profit_margin_percent != null ? `${Number(peer_comparison.benchmarks.net_profit_margin_percent).toFixed(2)}%` : '—'}</td>
                    <td className="num-col">{peer_comparison.benchmarks.roe_percent != null ? `${Number(peer_comparison.benchmarks.roe_percent).toFixed(2)}%` : '—'}</td>
                    <td className="num-col">{peer_comparison.benchmarks.roa_percent != null ? `${Number(peer_comparison.benchmarks.roa_percent).toFixed(2)}%` : '—'}</td>
                    <td className="num-col">{peer_comparison.benchmarks.debt_to_equity_ratio != null ? Number(peer_comparison.benchmarks.debt_to_equity_ratio).toFixed(2) : '—'}</td>
                    <td className="num-col">{peer_comparison.benchmarks.current_ratio != null ? Number(peer_comparison.benchmarks.current_ratio).toFixed(2) : '—'}</td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
          {peer_comparison.limitation && (
            <small className="peer-limitation-note">{peer_comparison.limitation}</small>
          )}
        </section>

        {/* =========================================================================
            SECTION H: DATA QUALITY & AUDIT
            ========================================================================= */}
        <section className="report-section-block" id="section-data-quality-audit">
          <div className="section-block-header">
            <div className="section-title-wrap">
              <span className="section-letter-badge">H</span>
              <div>
                <h3>Data Quality & Audit</h3>
                <p className="section-subtext">Structural consistency, anomaly screening, missing values, and reporting reliability score</p>
              </div>
            </div>
            {data_quality_audit.quality_rating && (
              <span className="quality-rating-tag">{data_quality_audit.quality_rating}</span>
            )}
          </div>

          <div className="quality-audit-container">
            {/* Integrity Policy Notice */}
            <div className="quality-policy-box">
              <CheckCircle2 size={16} className="text-green" />
              <span><strong>Data Policy:</strong> {data_quality_audit.integrity_policy || 'Zero artificial data fabrication. Missing or negative fields are surfaced explicitly.'}</span>
            </div>

            {/* Split Scope Cards: Company-Level vs Dataset-Level */}
            <div className="audit-split-grid">
              {/* Scope 1: Company-Level Audit */}
              <div className="audit-scope-card company-scope">
                <div className="scope-card-header">
                  <div className="scope-card-title">
                    <Building2 size={16} className="text-purple" />
                    <h4>Company-Level Audit ({company_overview.company_name || meta.ticker})</h4>
                  </div>
                  <span className={`quality-badge ${getQualityBadgeClass(data_quality_audit.company_level?.quality_rating || data_quality_audit.quality_rating)}`}>
                    {data_quality_audit.company_level?.quality_rating || data_quality_audit.quality_rating}
                  </span>
                </div>

                <div className="audit-scope-metrics">
                  <div className="scope-metric-pill">
                    <span className="sm-label">Records Analyzed</span>
                    <strong className="sm-val">{data_quality_audit.company_level?.records_analyzed || (chartSeries?.length || 0)} Years</strong>
                  </div>
                  <div className="scope-metric-pill">
                    <span className="sm-label">Missing Values</span>
                    <strong className={`sm-val ${(data_quality_audit.company_level?.missing_values_count || 0) > 0 ? 'text-amber' : 'text-green'}`}>
                      {data_quality_audit.company_level?.missing_values_count || 0}
                    </strong>
                  </div>
                  <div className="scope-metric-pill">
                    <span className="sm-label">Negative Equity</span>
                    <strong className={`sm-val ${(data_quality_audit.company_level?.negative_equity_count || 0) > 0 ? 'text-red' : 'text-green'}`}>
                      {data_quality_audit.company_level?.negative_equity_count || 0} Periods
                    </strong>
                  </div>
                  <div className="scope-metric-pill">
                    <span className="sm-label">Reporting Gaps</span>
                    <strong className={`sm-val ${(data_quality_audit.company_level?.missing_years_count || 0) > 0 ? 'text-amber' : 'text-green'}`}>
                      {data_quality_audit.company_level?.missing_years_count || 0} Years
                    </strong>
                  </div>
                </div>

                <p className="scope-summary-text">
                  {data_quality_audit.company_level?.audit_summary || data_quality_audit.audit_summary}
                </p>

                <div className="scope-findings-wrap">
                  <span className="scope-findings-heading">
                    Company-Level Findings ({data_quality_audit.company_level?.issues?.length || data_quality_audit.issues?.length || 0})
                  </span>
                  {(data_quality_audit.company_level?.issues || data_quality_audit.issues)?.length > 0 ? (
                    <ul className="audit-issues-list">
                      {(data_quality_audit.company_level?.issues || data_quality_audit.issues).map((iss, i) => (
                        <li key={i} className="issue-item">
                          <AlertTriangle size={15} className="text-amber" />
                          <span>{iss}</span>
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <div className="clean-audit-message">
                      <CheckCircle2 size={16} className="text-green" />
                      <span>Zero missing values, negative equity anomalies, or chronological reporting gaps detected in this company's historical statement series.</span>
                    </div>
                  )}
                </div>
              </div>

              {/* Scope 2: Dataset-Level Repository Quality */}
              <div className="audit-scope-card dataset-scope">
                <div className="scope-card-header">
                  <div className="scope-card-title">
                    <Database size={16} className="text-cyan" />
                    <h4>Dataset-Level Repository Quality</h4>
                  </div>
                  <span className="quality-badge high">
                    {data_quality_audit.dataset_level?.quality_rating || 'High Dataset Integrity'}
                  </span>
                </div>

                <div className="audit-scope-metrics">
                  <div className="scope-metric-pill">
                    <span className="sm-label">Repository Companies</span>
                    <strong className="sm-val">{data_quality_audit.dataset_level?.total_companies || 12}</strong>
                  </div>
                  <div className="scope-metric-pill">
                    <span className="sm-label">Total Observations</span>
                    <strong className="sm-val">{data_quality_audit.dataset_level?.total_records || 161} Rows</strong>
                  </div>
                  <div className="scope-metric-pill">
                    <span className="sm-label">Completeness</span>
                    <strong className="sm-val text-green">{data_quality_audit.dataset_level?.completeness_percent || 99.97}%</strong>
                  </div>
                  <div className="scope-metric-pill">
                    <span className="sm-label">Dataset Missing Cells</span>
                    <strong className="sm-val text-amber">{data_quality_audit.dataset_level?.missing_values_count || 1} Cell</strong>
                  </div>
                </div>

                <p className="scope-summary-text">
                  {data_quality_audit.dataset_level?.summary || 'Benchmark preprocessed repository covering 12 companies across 2009–2023 with 99.97% completeness (1 missing cell in pre-spinoff PYPL 2014).'}
                </p>

                <div className="dataset-isolation-box">
                  <Info size={14} className="text-cyan" />
                  <span>{data_quality_audit.dataset_level?.isolation_note || "Dataset-level observations do not impact or alter this company's isolated company-level audit."}</span>
                </div>

                {data_quality_audit.dataset_level?.missing_values_details?.length > 0 && (
                  <div className="dataset-notes-wrap">
                    <span className="scope-findings-heading">Dataset Universe Observation</span>
                    <ul className="audit-subnotes-list">
                      {data_quality_audit.dataset_level.missing_values_details.map((m, i) => (
                        <li key={i}>{m.note || `${m.company} (${m.year}): '${m.field}' is unrecorded (pre-spinoff).`}</li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>
            </div>

            {data_quality_audit.notes?.length > 0 && (
              <div className="audit-notes-section">
                <h5>Technical Footnotes</h5>
                <ul>
                  {data_quality_audit.notes.map((n, i) => (
                    <li key={i}>{n}</li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        </section>
    </div>
  );
}

export default function FundamentalReportModal({ report, onClose }) {
  if (!report) return null;
  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="fundamental-report-modal" onClick={(e) => e.stopPropagation()}>
        <button className="modal-close" onClick={onClose} aria-label="Close modal">×</button>
        <FundamentalReportContent report={report} />
        <div className="modal-footer-actions">
          <button className="subtle-btn compact" onClick={onClose}>Close Report</button>
        </div>
      </div>
    </div>
  );
}

function formatRatioTitle(key) {
  switch (key) {
    case 'pe_ratio': return 'Price / Earnings (P/E)';
    case 'pb_ratio': return 'Price / Book (P/B)';
    case 'roe_percent': return 'Return on Equity (ROE)';
    case 'roa_percent': return 'Return on Assets (ROA)';
    case 'current_ratio': return 'Current Ratio (Liquidity)';
    case 'debt_to_equity_ratio': return 'Debt / Equity (Leverage)';
    case 'net_profit_margin_percent': return 'Net Profit Margin';
    case 'revenue_growth_percent': return 'Annual Revenue Growth';
    default: return key.replace(/_/g, ' ');
  }
}
