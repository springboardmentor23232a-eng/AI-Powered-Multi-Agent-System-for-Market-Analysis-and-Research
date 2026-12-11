import React, { useState, useMemo } from 'react';
import createPlotlyComponent from 'react-plotly.js/factory';
import Plotly from 'plotly.js-dist-min';
import {
  BarChart3,
  TrendingUp,
  ShieldCheck,
  AlertTriangle,
  CheckCircle2,
  Scale,
  DollarSign,
  Percent,
  Layers,
  Users,
  Database,
  Clock,
  FileText,
} from 'lucide-react';

const Plot = createPlotlyComponent(Plotly);

const FundamentalAnalysisView = ({ report, isDark = true, formatLargeNumber }) => {
  const [chartMetric, setChartMetric] = useState('all'); // 'all' | 'revenue' | 'operating' | 'net_income'

  // Deterministic, transparent Fundamental Health Score (0-100) from real-time ratios only
  const healthScore = useMemo(() => {
    if (!report) return { score: 0, maxPossible: 0, pct: 0, label: 'N/A', factors: [] };

    let points = 0;
    let maxPoints = 0;
    const factors = [];

    const pe = report.valuation_ratios?.pe_ratio;
    if (pe != null) {
      maxPoints += 20;
      if (pe > 0 && pe < 25) {
        points += 20;
        factors.push({ name: 'Valuation (P/E)', status: 'Attractive (<25x)', score: 20, max: 20, positive: true });
      } else if (pe >= 25 && pe <= 40) {
        points += 13;
        factors.push({ name: 'Valuation (P/E)', status: 'Fair (25-40x)', score: 13, max: 20, positive: true });
      } else {
        points += 6;
        factors.push({ name: 'Valuation (P/E)', status: 'Premium (>40x)', score: 6, max: 20, positive: false });
      }
    }

    const roe = report.profitability_metrics?.roe;
    if (roe != null) {
      maxPoints += 25;
      if (roe >= 15) {
        points += 25;
        factors.push({ name: 'Capital Efficiency (ROE)', status: 'Strong (>=15%)', score: 25, max: 25, positive: true });
      } else if (roe >= 8) {
        points += 15;
        factors.push({ name: 'Capital Efficiency (ROE)', status: 'Moderate (8-15%)', score: 15, max: 25, positive: true });
      } else {
        points += 5;
        factors.push({ name: 'Capital Efficiency (ROE)', status: 'Weak (<8%)', score: 5, max: 25, positive: false });
      }
    }

    const opm = report.profitability_metrics?.operating_margin;
    if (opm != null) {
      maxPoints += 20;
      if (opm >= 18) {
        points += 20;
        factors.push({ name: 'Operating Margin', status: 'High (>=18%)', score: 20, max: 20, positive: true });
      } else if (opm >= 10) {
        points += 13;
        factors.push({ name: 'Operating Margin', status: 'Healthy (10-18%)', score: 13, max: 20, positive: true });
      } else {
        points += 5;
        factors.push({ name: 'Operating Margin', status: 'Compressed (<10%)', score: 5, max: 20, positive: false });
      }
    }

    const de = report.balance_sheet_stability?.debt_to_equity;
    if (de != null) {
      maxPoints += 20;
      if (de < 50) {
        points += 20;
        factors.push({ name: 'Leverage (Debt/Equity)', status: 'Conservative (<50)', score: 20, max: 20, positive: true });
      } else if (de <= 120) {
        points += 12;
        factors.push({ name: 'Leverage (Debt/Equity)', status: 'Moderate (50-120)', score: 12, max: 20, positive: true });
      } else {
        points += 4;
        factors.push({ name: 'Leverage (Debt/Equity)', status: 'High Debt (>120)', score: 4, max: 20, positive: false });
      }
    }

    const revG = report.growth_performance?.revenue_growth_yoy;
    if (revG != null) {
      maxPoints += 15;
      if (revG >= 10) {
        points += 15;
        factors.push({ name: 'Revenue Growth (YoY)', status: 'Strong (>=10%)', score: 15, max: 15, positive: true });
      } else if (revG > 0) {
        points += 10;
        factors.push({ name: 'Revenue Growth (YoY)', status: 'Positive (0-10%)', score: 10, max: 15, positive: true });
      } else {
        points += 3;
        factors.push({ name: 'Revenue Growth (YoY)', status: 'Contracting (<0%)', score: 3, max: 15, positive: false });
      }
    }

    const pct = maxPoints > 0 ? Math.round((points / maxPoints) * 100) : 0;
    const label =
      maxPoints === 0
        ? 'Insufficient Data'
        : pct >= 75
        ? 'Strong Fundamentals'
        : pct >= 55
        ? 'Balanced / Stable'
        : 'Caution Advised';

    return { score: points, maxPossible: maxPoints, pct, label, factors };
  }, [report]);

  if (!report) return null;

  const currency = report.currency || 'INR';
  const divisor = currency === 'USD' ? 1e9 : 1e7;
  const unitLabel = currency === 'USD' ? '$B' : '₹ Cr';

  const historical = report.historical_performance || [];
  const dates = historical.map((h) => h.fiscal_date);
  const revenues = historical.map((h) => (h.total_revenue != null ? Number((h.total_revenue / divisor).toFixed(2)) : null));
  const opIncomes = historical.map((h) => (h.operating_income != null ? Number((h.operating_income / divisor).toFixed(2)) : null));
  const netIncomes = historical.map((h) => (h.net_income != null ? Number((h.net_income / divisor).toFixed(2)) : null));

  const gridColor = isDark ? '#1e293b' : '#e2e8f0';
  const textColor = isDark ? '#94a3b8' : '#475569';

  const traces = [];
  if (chartMetric === 'all' || chartMetric === 'revenue') {
    traces.push({ type: 'bar', name: `Revenue (${unitLabel})`, x: dates, y: revenues, marker: { color: '#0ea5e9' } });
  }
  if (chartMetric === 'all' || chartMetric === 'operating') {
    traces.push({ type: 'bar', name: `Operating Income (${unitLabel})`, x: dates, y: opIncomes, marker: { color: '#6366f1' } });
  }
  if (chartMetric === 'all' || chartMetric === 'net_income') {
    traces.push({ type: 'bar', name: `Net Income (${unitLabel})`, x: dates, y: netIncomes, marker: { color: '#10b981' } });
  }

  const marginBars = [
    { label: 'Gross Margin', value: report.profitability_metrics?.gross_margin, benchmark: 30, color: 'bg-sky-500', text: 'text-sky-400', note: 'Core pricing power & direct cost efficiency' },
    { label: 'Operating Margin', value: report.profitability_metrics?.operating_margin, benchmark: 20, color: 'bg-indigo-500', text: 'text-indigo-400', note: 'Operational profitability before interest & tax' },
    { label: 'Net Profit Margin', value: report.profitability_metrics?.profit_margin, benchmark: 15, color: 'bg-emerald-500', text: 'text-emerald-400', note: 'Bottom-line earnings retained per unit of revenue' },
    { label: 'Return on Equity (ROE)', value: report.profitability_metrics?.roe, benchmark: 15, color: 'bg-purple-500', text: 'text-purple-400', note: 'Return generated on shareholders’ equity' },
    { label: 'Return on Assets (ROA)', value: report.profitability_metrics?.roa, benchmark: 10, color: 'bg-amber-500', text: 'text-amber-400', note: 'Efficiency of converting total assets into net profit' },
  ];

  const totalCash = report.balance_sheet_stability?.total_cash || 0;
  const totalDebt = report.balance_sheet_stability?.total_debt || 0;
  const cashDebtSum = totalCash + totalDebt;
  const cashPct = cashDebtSum > 0 ? Math.round((totalCash / cashDebtSum) * 100) : 50;
  const debtPct = cashDebtSum > 0 ? 100 - cashPct : 50;

  const peerNames = [report.ticker, ...(report.peers || []).map((p) => p.ticker)];
  const peerPEs = [report.valuation_ratios?.pe_ratio ?? 0, ...(report.peers || []).map((p) => p.pe_ratio ?? 0)];
  const peerROEs = [report.profitability_metrics?.roe ?? 0, ...(report.peers || []).map((p) => p.roe ?? 0)];

  const peVal = report.valuation_ratios?.pe_ratio;
  const pbVal = report.valuation_ratios?.pb_ratio;
  const deVal = report.balance_sheet_stability?.debt_to_equity;
  const crVal = report.balance_sheet_stability?.current_ratio;
  const ocfVal = report.revenue_and_earnings?.operating_cash_flow;
  const niVal = report.revenue_and_earnings?.net_income;

  return (
    <div className="space-y-6">
      {/* EXECUTIVE SCOREBOARD & VERDICT */}
      <div className={`border rounded-2xl p-6 shadow-sm ${isDark ? 'bg-slate-900 border-slate-800' : 'bg-white border-slate-200'}`}>
        <div className="flex flex-col lg:flex-row gap-6 items-start lg:items-center justify-between">
          <div className="flex items-center space-x-5">
            <div className="relative w-24 h-24 shrink-0 flex items-center justify-center">
              <svg className="w-24 h-24 -rotate-90" viewBox="0 0 100 100">
                <circle cx="50" cy="50" r="42" stroke={isDark ? '#1e293b' : '#e2e8f0'} strokeWidth="10" fill="none" />
                <circle
                  cx="50"
                  cy="50"
                  r="42"
                  stroke={healthScore.pct >= 70 ? '#10b981' : healthScore.pct >= 50 ? '#f59e0b' : '#f43f5e'}
                  strokeWidth="10"
                  fill="none"
                  strokeLinecap="round"
                  strokeDasharray={`${(healthScore.pct / 100) * 264} 264`}
                />
              </svg>
              <div className="absolute text-center">
                <span className={`text-xl font-black font-mono block leading-none ${isDark ? 'text-white' : 'text-slate-900'}`}>
                  {healthScore.pct}%
                </span>
                <span className="text-[9px] font-mono text-slate-400 uppercase">Health</span>
              </div>
            </div>

            <div>
              <div className="flex flex-wrap items-center gap-2 mb-1.5">
                <span className="text-xs font-mono font-bold uppercase tracking-wider text-emerald-500 flex items-center space-x-1">
                  <BarChart3 className="h-4 w-4" />
                  <span>Fundamental Analysis Agent // {report.ticker}</span>
                </span>
                <span className="px-2.5 py-0.5 rounded-full text-[11px] font-mono font-bold bg-emerald-500/15 text-emerald-400 border border-emerald-500/30">
                  {report.verdict}
                </span>
              </div>
              <p className={`text-xs leading-relaxed max-w-2xl ${isDark ? 'text-slate-300' : 'text-slate-600'}`}>
                {report.summary}
              </p>
              <div className="flex flex-wrap items-center gap-3 mt-2.5 text-[10px] font-mono text-slate-400">
                <span className="flex items-center space-x-1 text-emerald-400">
                  <Database className="h-3 w-3" />
                  <span>Source: {report.data_source}</span>
                </span>
                <span>•</span>
                <span className="flex items-center space-x-1">
                  <Clock className="h-3 w-3" />
                  <span>Audited: {new Date(report.timestamp).toLocaleString()}</span>
                </span>
                <span>•</span>
                <span className="text-sky-400">Quality: {report.data_quality}</span>
              </div>
            </div>
          </div>

          {/* Visual Quantitative Score Factors */}
          <div className={`w-full lg:w-96 p-4 rounded-2xl border space-y-2.5 ${
            isDark ? 'bg-slate-950 border-slate-800' : 'bg-slate-50 border-slate-200'
          }`}>
            <div className="flex items-center justify-between border-b border-slate-800/50 pb-2">
              <span className="text-[11px] font-mono font-bold uppercase text-slate-400">Quantitative Score Factors</span>
              <span className="text-xs font-mono font-bold px-2 py-0.5 rounded-md bg-emerald-500/15 text-emerald-400 border border-emerald-500/20">
                {healthScore.score}/{healthScore.maxPossible} • {healthScore.label}
              </span>
            </div>
            <div className="space-y-2.5">
              {healthScore.factors.map((f, idx) => {
                const factorPct = Math.round((f.score / f.max) * 100);
                return (
                  <div key={idx} className="space-y-1">
                    <div className="flex items-center justify-between text-[11px] font-mono">
                      <span className={`font-semibold ${isDark ? 'text-slate-200' : 'text-slate-800'}`}>{f.name}</span>
                      <div className="flex items-center space-x-2">
                        <span className={`text-[10px] px-1.5 py-0.5 rounded ${
                          f.positive ? 'bg-emerald-500/10 text-emerald-400' : 'bg-amber-500/10 text-amber-400'
                        }`}>
                          {f.status}
                        </span>
                        <span className="font-bold text-slate-400">{f.score}/{f.max}</span>
                      </div>
                    </div>
                    <div className={`w-full h-1.5 rounded-full overflow-hidden ${isDark ? 'bg-slate-800' : 'bg-slate-200'}`}>
                      <div
                        className={`h-full rounded-full transition-all duration-500 ${
                          f.positive ? 'bg-gradient-to-r from-sky-500 to-emerald-500' : 'bg-amber-500'
                        }`}
                        style={{ width: `${factorPct}%` }}
                      />
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        </div>
      </div>

      {/* TASK 1 & 2: REVENUE, EARNINGS & VALUATION RATIOS */}
      <div className={`border rounded-2xl p-5 shadow-sm space-y-4 ${isDark ? 'bg-slate-900 border-slate-800' : 'bg-white border-slate-200'}`}>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-xs font-mono font-bold uppercase tracking-wider flex items-center space-x-2">
            <Scale className="h-4 w-4 text-sky-400" />
            <span>Revenue, Earnings &amp; Financial Valuation Ratios</span>
          </h3>
          <span className="text-[11px] font-mono text-slate-400">Real-Time Exchange &amp; Filing Ratios</span>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-6 gap-3">
          {[
            { label: 'TOTAL REVENUE', val: formatLargeNumber(report.revenue_and_earnings?.total_revenue, currency), sub: `YoY: ${report.growth_performance?.revenue_growth_yoy ?? 'N/A'}%`, icon: DollarSign, color: 'text-sky-400' },
            { label: 'NET INCOME', val: formatLargeNumber(report.revenue_and_earnings?.net_income, currency), sub: `YoY: ${report.growth_performance?.earnings_growth_yoy ?? 'N/A'}%`, icon: TrendingUp, color: 'text-emerald-400' },
            { label: 'TRAILING P/E', val: peVal ? `${peVal}x` : 'N/A', sub: `Fwd P/E: ${report.valuation_ratios?.forward_pe ?? 'N/A'}x`, icon: Scale, color: 'text-indigo-400' },
            { label: 'PRICE / BOOK', val: pbVal ? `${pbVal}x` : 'N/A', sub: `EV/EBITDA: ${report.valuation_ratios?.ev_to_ebitda ?? 'N/A'}x`, icon: Layers, color: 'text-purple-400' },
            { label: 'FREE CASH FLOW', val: formatLargeNumber(report.revenue_and_earnings?.free_cash_flow, currency), sub: `EBITDA: ${formatLargeNumber(report.revenue_and_earnings?.ebitda, currency)}`, icon: DollarSign, color: 'text-cyan-400' },
            { label: 'MARKET CAP', val: formatLargeNumber(report.valuation_ratios?.market_cap, currency), sub: `EPS: ${report.valuation_ratios?.trailing_eps ?? 'N/A'}`, icon: DollarSign, color: 'text-amber-400' },
          ].map((kpi, i) => {
            const Icon = kpi.icon;
            return (
              <div key={i} className={`border rounded-xl p-3.5 ${isDark ? 'bg-slate-950 border-slate-800' : 'bg-slate-50 border-slate-200'}`}>
                <div className="flex items-center justify-between mb-1">
                  <span className="text-[10px] font-mono uppercase text-slate-400">{kpi.label}</span>
                  <Icon className={`h-3.5 w-3.5 ${kpi.color}`} />
                </div>
                <div className={`text-base font-black font-mono truncate ${isDark ? 'text-white' : 'text-slate-900'}`}>{kpi.val}</div>
                <div className="text-[10px] font-mono text-slate-400 mt-0.5 truncate">{kpi.sub}</div>
              </div>
            );
          })}
        </div>

        {/* Plain-English Valuation & Cash Quality Explanation */}
        <div className={`p-3.5 rounded-xl border text-xs leading-relaxed flex items-start space-x-2.5 ${
          isDark ? 'bg-slate-950/70 border-slate-800 text-slate-300' : 'bg-slate-50 border-slate-200 text-slate-600'
        }`}>
          <FileText className="h-4 w-4 text-sky-400 shrink-0 mt-0.5" />
          <div>
            <strong>Analytical Takeaway:</strong>{' '}
            {peVal != null
              ? `${report.company_name} trades at ${peVal}x Trailing P/E and ${pbVal ?? 'N/A'}x P/B.`
              : `Trailing P/E is N/A (negative/unreported trailing EPS).`}{' '}
            {ocfVal != null && niVal != null && niVal > 0
              ? `Operating Cash Flow (${formatLargeNumber(ocfVal, currency)}) converts Net Income (${formatLargeNumber(niVal, currency)}) at a ${(ocfVal / niVal).toFixed(2)}x cash conversion ratio.`
              : ''}
          </div>
        </div>
      </div>

      {/* TASK 3 & 4: PROFITABILITY ANALYSIS & DEBT/STABILITY */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Task 3: Profitability Bars */}
        <div className={`border rounded-2xl p-5 shadow-sm space-y-4 ${isDark ? 'bg-slate-900 border-slate-800' : 'bg-white border-slate-200'}`}>
          <div className="flex items-center justify-between">
            <h3 className="text-xs font-mono font-bold uppercase tracking-wider flex items-center space-x-2">
              <Percent className="h-4 w-4 text-emerald-500" />
              <span>Profitability &amp; Margin Analysis</span>
            </h3>
            <span className="text-[10px] font-mono text-slate-400">vs Industry Targets</span>
          </div>
          <div className="space-y-3.5">
            {marginBars.map((m, idx) => {
              const valNum = m.value != null ? Math.max(0, Math.min(100, m.value)) : 0;
              const widthPct = m.value != null ? Math.min(100, Math.max(4, (valNum / 50) * 100)) : 0;
              return (
                <div key={idx} className="space-y-1">
                  <div className="flex justify-between text-xs font-mono">
                    <span className="font-semibold">{m.label}</span>
                    <div className="flex items-center space-x-2">
                      <span className="text-[10px] text-slate-500">Target &ge;{m.benchmark}%</span>
                      <span className={`font-bold ${m.text}`}>{m.value != null ? `${m.value}%` : 'N/A'}</span>
                    </div>
                  </div>
                  <div className={`w-full h-2.5 rounded-full overflow-hidden ${isDark ? 'bg-slate-800' : 'bg-slate-200'}`}>
                    <div className={`h-full rounded-full transition-all duration-500 ${m.color}`} style={{ width: `${widthPct}%` }} />
                  </div>
                  <p className="text-[10px] text-slate-400">{m.note}</p>
                </div>
              );
            })}
          </div>
        </div>

        {/* Task 4: Debt & Financial Stability */}
        <div className={`border rounded-2xl p-5 shadow-sm flex flex-col justify-between space-y-4 ${isDark ? 'bg-slate-900 border-slate-800' : 'bg-white border-slate-200'}`}>
          <div>
            <div className="flex items-center justify-between mb-4">
              <h3 className="text-xs font-mono font-bold uppercase tracking-wider flex items-center space-x-2">
                <ShieldCheck className="h-4 w-4 text-sky-500" />
                <span>Debt &amp; Financial Stability</span>
              </h3>
              <span className="px-2.5 py-0.5 rounded-md text-[11px] font-mono font-bold bg-sky-500/10 text-sky-400 border border-sky-500/20">
                Leverage: {report.balance_sheet_stability?.leverage_category}
              </span>
            </div>

            <div className="space-y-2 mb-5">
              <div className="flex justify-between text-xs font-mono">
                <span className="text-emerald-500 font-bold">Total Cash: {formatLargeNumber(totalCash, currency)}</span>
                <span className="text-rose-400 font-bold">Total Debt: {formatLargeNumber(totalDebt, currency)}</span>
              </div>
              <div className="w-full h-3.5 rounded-full overflow-hidden flex bg-slate-800">
                <div className="bg-emerald-500 h-full transition-all" style={{ width: `${cashPct}%` }} title={`Cash: ${cashPct}%`} />
                <div className="bg-rose-500 h-full transition-all" style={{ width: `${debtPct}%` }} title={`Debt: ${debtPct}%`} />
              </div>
              <p className="text-[10px] font-mono text-slate-400">
                {totalCash >= totalDebt
                  ? 'Net Cash Positive: Cash reserves exceed total debt obligations.'
                  : 'Net Debt Position: Total debt exceeds liquid cash reserves.'}
              </p>
            </div>
          </div>

          <div className="grid grid-cols-3 gap-3 text-xs font-mono">
            <div className={`p-3 rounded-xl border ${isDark ? 'bg-slate-950 border-slate-800' : 'bg-slate-50 border-slate-200'}`}>
              <span className="text-[10px] text-slate-400 block">DEBT / EQUITY</span>
              <span className="text-base font-bold">{deVal ?? 'N/A'}</span>
              <span className="text-[10px] text-slate-400 block mt-0.5">{deVal != null && deVal < 50 ? 'Low risk' : deVal != null && deVal > 120 ? 'High debt' : 'Balanced'}</span>
            </div>
            <div className={`p-3 rounded-xl border ${isDark ? 'bg-slate-950 border-slate-800' : 'bg-slate-50 border-slate-200'}`}>
              <span className="text-[10px] text-slate-400 block">CURRENT RATIO</span>
              <span className="text-base font-bold">{crVal ?? 'N/A'}</span>
              <span className="text-[10px] text-slate-400 block mt-0.5">{crVal != null && crVal >= 1.5 ? 'Strong liquidity' : crVal != null && crVal >= 1 ? 'Adequate' : 'Monitor'}</span>
            </div>
            <div className={`p-3 rounded-xl border ${isDark ? 'bg-slate-950 border-slate-800' : 'bg-slate-50 border-slate-200'}`}>
              <span className="text-[10px] text-slate-400 block">QUICK RATIO</span>
              <span className="text-base font-bold">{report.balance_sheet_stability?.quick_ratio ?? 'N/A'}</span>
              <span className="text-[10px] text-slate-400 block mt-0.5">Acid-test ratio</span>
            </div>
          </div>
        </div>
      </div>

      {/* TASK 5: HISTORICAL FINANCIAL PERFORMANCE COMPARISON */}
      {historical.length > 0 && (
        <div className={`border rounded-2xl p-5 shadow-sm space-y-5 ${isDark ? 'bg-slate-900 border-slate-800' : 'bg-white border-slate-200'}`}>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h3 className="text-xs font-mono font-bold uppercase tracking-wider flex items-center space-x-2">
                <BarChart3 className="h-4 w-4 text-sky-500" />
                <span>Historical Financial Performance Comparison ({unitLabel})</span>
              </h3>
              <p className="text-[11px] font-mono text-slate-400 mt-0.5">Interactive multi-year Revenue, Operating Income &amp; Net Income comparison</p>
            </div>
            <div className={`inline-flex rounded-xl p-1 border ${isDark ? 'bg-slate-950 border-slate-800' : 'bg-slate-100 border-slate-200'}`}>
              {[
                { key: 'all', label: 'All Metrics' },
                { key: 'revenue', label: 'Revenue' },
                { key: 'operating', label: 'Operating Inc' },
                { key: 'net_income', label: 'Net Income' },
              ].map((t) => (
                <button
                  key={t.key}
                  type="button"
                  onClick={() => setChartMetric(t.key)}
                  className={`px-2.5 py-1 rounded-lg text-[11px] font-mono font-bold cursor-pointer transition ${
                    chartMetric === t.key ? 'bg-sky-600 text-white' : isDark ? 'text-slate-400 hover:text-white' : 'text-slate-600'
                  }`}
                >
                  {t.label}
                </button>
              ))}
            </div>
          </div>

          <Plot
            data={traces}
            layout={{
              barmode: 'group',
              autosize: true,
              height: 300,
              margin: { l: 55, r: 20, t: 10, b: 35 },
              paper_bgcolor: 'rgba(0,0,0,0)',
              plot_bgcolor: 'rgba(0,0,0,0)',
              font: { color: textColor, family: 'monospace', size: 11 },
              legend: { orientation: 'h', y: 1.12, x: 0 },
              xaxis: { gridcolor: gridColor, type: 'category' },
              yaxis: { gridcolor: gridColor, title: { text: unitLabel, font: { size: 10 } } },
            }}
            config={{ responsive: true, displaylogo: false }}
            style={{ width: '100%', height: '300px' }}
            useResizeHandler={true}
          />

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs font-mono">
              <thead>
                <tr className={`border-b uppercase ${isDark ? 'border-slate-800 text-slate-400' : 'border-slate-200 text-slate-500'}`}>
                  <th className="py-2 px-3">Fiscal Date</th>
                  <th className="py-2 px-3 text-right">Total Revenue</th>
                  <th className="py-2 px-3 text-right">Rev YoY %</th>
                  <th className="py-2 px-3 text-right">Net Income</th>
                  <th className="py-2 px-3 text-right">NI YoY %</th>
                  <th className="py-2 px-3 text-right">Op Margin %</th>
                </tr>
              </thead>
              <tbody className={`divide-y ${isDark ? 'divide-slate-800/60' : 'divide-slate-100'}`}>
                {historical.map((yr, idx) => (
                  <tr key={idx}>
                    <td className="py-2 px-3 font-bold">{yr.fiscal_date}</td>
                    <td className="py-2 px-3 text-right">{formatLargeNumber(yr.total_revenue, currency)}</td>
                    <td className={`py-2 px-3 text-right font-bold ${yr.revenue_yoy_percent >= 0 ? 'text-emerald-500' : 'text-rose-500'}`}>
                      {yr.revenue_yoy_percent != null ? `${yr.revenue_yoy_percent > 0 ? '+' : ''}${yr.revenue_yoy_percent}%` : '—'}
                    </td>
                    <td className="py-2 px-3 text-right">{formatLargeNumber(yr.net_income, currency)}</td>
                    <td className={`py-2 px-3 text-right font-bold ${yr.net_income_yoy_percent >= 0 ? 'text-emerald-500' : 'text-rose-500'}`}>
                      {yr.net_income_yoy_percent != null ? `${yr.net_income_yoy_percent > 0 ? '+' : ''}${yr.net_income_yoy_percent}%` : '—'}
                    </td>
                    <td className="py-2 px-3 text-right">{yr.operating_margin_percent != null ? `${yr.operating_margin_percent}%` : 'N/A'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* TASK 6: DYNAMIC PEER COMPARISON */}
      <div className={`border rounded-2xl p-5 shadow-sm space-y-5 ${isDark ? 'bg-slate-900 border-slate-800' : 'bg-white border-slate-200'}`}>
        <div className="flex items-center justify-between">
          <h3 className="text-xs font-mono font-bold uppercase tracking-wider flex items-center space-x-2">
            <Users className="h-4 w-4 text-indigo-400" />
            <span>Dynamic Peer Comparison ({report.industry})</span>
          </h3>
          <span className="text-[11px] font-mono text-slate-400">{(report.peers || []).length} Live Peers Discovered</span>
        </div>

        {(report.peers || []).length > 0 && (
          <Plot
            data={[
              { type: 'bar', name: 'Trailing P/E (x)', x: peerNames, y: peerPEs, marker: { color: '#38bdf8' } },
              { type: 'bar', name: 'ROE (%)', x: peerNames, y: peerROEs, marker: { color: '#10b981' } },
            ]}
            layout={{
              barmode: 'group',
              autosize: true,
              height: 250,
              margin: { l: 45, r: 20, t: 10, b: 35 },
              paper_bgcolor: 'rgba(0,0,0,0)',
              plot_bgcolor: 'rgba(0,0,0,0)',
              font: { color: textColor, family: 'monospace', size: 11 },
              legend: { orientation: 'h', y: 1.15, x: 0 },
              xaxis: { gridcolor: gridColor },
              yaxis: { gridcolor: gridColor },
            }}
            config={{ responsive: true, displaylogo: false }}
            style={{ width: '100%', height: '250px' }}
            useResizeHandler={true}
          />
        )}

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs font-mono">
            <thead>
              <tr className={`border-b uppercase ${isDark ? 'border-slate-800 text-slate-400' : 'border-slate-200 text-slate-500'}`}>
                <th className="py-2 px-3">Ticker</th>
                <th className="py-2 px-3">Company Name</th>
                <th className="py-2 px-3 text-right">P/E</th>
                <th className="py-2 px-3 text-right">P/B</th>
                <th className="py-2 px-3 text-right">ROE %</th>
                <th className="py-2 px-3 text-right">Market Cap</th>
              </tr>
            </thead>
            <tbody className={`divide-y ${isDark ? 'divide-slate-800/60' : 'divide-slate-100'}`}>
              <tr className={isDark ? 'bg-emerald-500/10 text-emerald-300 font-bold' : 'bg-emerald-50 text-emerald-800 font-bold'}>
                <td className="py-2 px-3">{report.ticker} (Active)</td>
                <td className="py-2 px-3">{report.company_name}</td>
                <td className="py-2 px-3 text-right">{peVal ? `${peVal}x` : 'N/A'}</td>
                <td className="py-2 px-3 text-right">{pbVal ? `${pbVal}x` : 'N/A'}</td>
                <td className="py-2 px-3 text-right">{report.profitability_metrics?.roe != null ? `${report.profitability_metrics.roe}%` : 'N/A'}</td>
                <td className="py-2 px-3 text-right">{report.valuation_ratios?.market_cap ? formatLargeNumber(report.valuation_ratios.market_cap, currency) : 'N/A'}</td>
              </tr>
              {(report.peers || []).map((p, idx) => (
                <tr key={idx}>
                  <td className="py-2 px-3 font-bold text-sky-400">{p.ticker}</td>
                  <td className="py-2 px-3">{p.company_name}</td>
                  <td className="py-2 px-3 text-right">{p.pe_ratio ? `${p.pe_ratio}x` : 'N/A'}</td>
                  <td className="py-2 px-3 text-right">{p.pb_ratio ? `${p.pb_ratio}x` : 'N/A'}</td>
                  <td className="py-2 px-3 text-right">{p.roe != null ? `${p.roe}%` : 'N/A'}</td>
                  <td className="py-2 px-3 text-right">{p.market_cap ? formatLargeNumber(p.market_cap, currency) : 'N/A'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* TASK 7: MISSING OR INCONSISTENT FINANCIAL INFORMATION AUDIT */}
      {report.data_quality_issues && report.data_quality_issues.length > 0 ? (
        <div className="border border-amber-500/30 bg-amber-500/10 rounded-2xl p-5 space-y-2">
          <div className="flex items-center space-x-2 text-amber-400 text-xs font-mono font-bold uppercase">
            <AlertTriangle className="h-4 w-4" />
            <span>Missing / Inconsistent Financial Information Audit</span>
          </div>
          <ul className="text-xs font-mono text-amber-200/90 list-disc pl-5 space-y-1">
            {report.data_quality_issues.map((issue, idx) => (
              <li key={idx}>{issue}</li>
            ))}
          </ul>
        </div>
      ) : (
        <div className="border border-emerald-500/30 bg-emerald-500/10 rounded-2xl p-5 flex items-center space-x-3 text-emerald-400 text-xs font-mono">
          <CheckCircle2 className="h-5 w-5 shrink-0" />
          <div>
            <div className="font-bold uppercase">Data Quality Audit — Complete &amp; Verified</div>
            <div className="text-[11px] opacity-90 mt-0.5">All core valuation ratios, profitability margins, balance sheet items, and multi-year statements are consistent and verified.</div>
          </div>
        </div>
      )}
    </div>
  );
};

export default FundamentalAnalysisView;
