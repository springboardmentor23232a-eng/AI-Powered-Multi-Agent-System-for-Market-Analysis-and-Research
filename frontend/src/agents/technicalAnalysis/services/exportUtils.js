/**
 * exportUtils.js
 * Export utilities for Technical Analysis Agent (Module 4).
 * Generates structured CSV downloads and formatted printable reports.
 */

/**
 * Exports historical price & calculated indicators telemetry to CSV.
 */
export function exportTechnicalAnalysisCSV({
  ticker,
  period,
  currency,
  historyData,
  smaData,
  emaData,
  rsiData,
  macdData,
  volatilityData,
  conditionsData,
}) {
  const candles = historyData?.candles || [];
  const rows = [];

  // Header 1: Metadata
  rows.push(['# SAI ANALYSIS - Technical Analysis Agent Report']);
  rows.push([`# Ticker: ${ticker}`, `Period: ${period}`, `Currency: ${currency}`, `Export Date: ${new Date().toISOString()}`]);
  rows.push([]);

  // Section 1: Historical Time Series
  rows.push([
    'Date',
    'Open',
    'High',
    'Low',
    'Close',
    'Volume',
    `SMA (${smaData?.window || 20})`,
    `EMA (${emaData?.window || 20})`,
    `RSI (${rsiData?.window || 14})`,
    'MACD Line',
    'MACD Signal',
    'MACD Histogram',
    `Rolling Volatility (${volatilityData?.rolling_window || 20}d)`,
  ]);

  // Build indexed map of indicator series by date
  const smaMap = new Map((smaData?.series || []).map((s) => [s.date, s.sma]));
  const emaMap = new Map((emaData?.series || []).map((s) => [s.date, s.ema]));
  const rsiMap = new Map((rsiData?.series || []).map((s) => [s.date, s.rsi]));
  const macdMap = new Map((macdData?.series || []).map((s) => [s.date, { m: s.macd, sig: s.signal, h: s.histogram }]));
  const volMap = new Map((volatilityData?.series || []).map((s) => [s.date, s.rolling_volatility]));

  candles.forEach((c) => {
    const d = c.date;
    const m = macdMap.get(d) || {};
    rows.push([
      d,
      c.open !== null && c.open !== undefined ? c.open : '',
      c.high !== null && c.high !== undefined ? c.high : '',
      c.low !== null && c.low !== undefined ? c.low : '',
      c.close !== null && c.close !== undefined ? c.close : '',
      c.volume !== null && c.volume !== undefined ? c.volume : '',
      smaMap.get(d) ?? '',
      emaMap.get(d) ?? '',
      rsiMap.get(d) ?? '',
      m.m ?? '',
      m.sig ?? '',
      m.h ?? '',
      volMap.get(d) ?? '',
    ]);
  });

  // Section 2: Technical Conditions
  rows.push([]);
  rows.push(['# PREDEFINED TECHNICAL CONDITIONS EVALUATION']);
  rows.push(['Condition ID', 'Category', 'Name', 'Status', 'Observed Value', 'Reference Threshold', 'Observation Date', 'Explanation']);

  const conditions = conditionsData?.conditions || [];
  conditions.forEach((cond) => {
    rows.push([
      cond.condition_id,
      cond.category,
      `"${cond.name}"`,
      cond.status.toUpperCase(),
      `"${cond.observed_value ?? 'N/A'}"`,
      `"${cond.reference_threshold ?? 'N/A'}"`,
      cond.observation_date ?? '',
      `"${(cond.explanation || '').replace(/"/g, '""')}"`,
    ]);
  });

  // Section 3: Disclaimer
  rows.push([]);
  rows.push(['# NON-PREDICTIVE GOVERNANCE DISCLAIMER']);
  rows.push([`"${conditionsData?.disclaimer || 'Technical conditions describe historical mathematical characteristics of price, momentum, and volatility. They do not predict future returns or constitute investment advice.'}"`]);

  // Convert array of rows into CSV string
  const csvContent = rows.map((r) => r.join(',')).join('\n');
  const blob = new Blob([csvContent], { type: 'text/csv;charset=utf-8;' });
  const url = URL.createObjectURL(blob);

  const link = document.createElement('a');
  link.setAttribute('href', url);
  link.setAttribute('download', `${ticker}_technical_analysis_${period}_${new Date().toISOString().slice(0, 10)}.csv`);
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  URL.revokeObjectURL(url);
}

/**
 * Triggers standard browser print dialog styled for research report presentation.
 */
export function printTechnicalAnalysisReport() {
  window.print();
}
