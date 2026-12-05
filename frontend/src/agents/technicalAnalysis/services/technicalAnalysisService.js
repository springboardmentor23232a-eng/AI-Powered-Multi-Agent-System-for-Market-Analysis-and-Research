/**
 * technicalAnalysisService.js
 * Frontend API client for Module 4: Technical Analysis Agent.
 *
 * Interacts with backend FastAPI endpoints:
 * - GET /api/technical-analysis/{ticker}/trend
 * - GET /api/technical-analysis/{ticker}/sma
 * - GET /api/technical-analysis/{ticker}/ema
 * - GET /api/technical-analysis/{ticker}/rsi
 * - GET /api/technical-analysis/{ticker}/macd
 * - GET /api/technical-analysis/{ticker}/volatility
 */

const API_BASE = '/api/technical-analysis';

/**
 * Normalizes ticker symbol to uppercase without surrounding whitespace.
 */
export const cleanTicker = (ticker) => {
  return (ticker || '').trim().toUpperCase();
};

/**
 * Generic API request handler with error extraction and credentials support.
 */
async function apiGet(endpoint, params = {}) {
  const query = new URLSearchParams();
  Object.entries(params).forEach(([key, val]) => {
    if (val !== undefined && val !== null && val !== '') {
      query.append(key, String(val));
    }
  });

  const queryString = query.toString();
  const url = queryString ? `${endpoint}?${queryString}` : endpoint;

  const res = await fetch(url, {
    method: 'GET',
    headers: {
      'Accept': 'application/json',
    },
    credentials: 'include',
  });

  if (!res.ok) {
    const errorBody = await res.json().catch(() => ({}));
    const message = errorBody.detail || `Request failed with status ${res.status}`;
    const error = new Error(message);
    error.status = res.status;
    error.detail = errorBody.detail;
    throw error;
  }

  return await res.json();
}

/**
 * Task 1: Historical Price Trend Analysis.
 */
export async function fetchPriceTrend(ticker, period = '6mo') {
  const sym = cleanTicker(ticker);
  if (!sym) throw new Error('Stock ticker symbol is required.');
  return await apiGet(`${API_BASE}/${encodeURIComponent(sym)}/trend`, { period });
}

/**
 * Historical OHLCV pricing candles from shared stock service.
 * Used to render the complete historical closing-price series.
 */
export async function fetchStockHistory(ticker, period = '6mo') {
  const sym = cleanTicker(ticker);
  if (!sym) throw new Error('Stock ticker symbol is required.');
  return await apiGet(`/api/stocks/${encodeURIComponent(sym)}/history`, { period });
}

/**
 * Task 2: Simple Moving Average (SMA).
 */
export async function fetchSMA(ticker, period = '6mo', window = 20) {
  const sym = cleanTicker(ticker);
  if (!sym) throw new Error('Stock ticker symbol is required.');
  return await apiGet(`${API_BASE}/${encodeURIComponent(sym)}/sma`, { period, window });
}

/**
 * Task 3: Exponential Moving Average (EMA).
 */
export async function fetchEMA(ticker, period = '6mo', window = 20) {
  const sym = cleanTicker(ticker);
  if (!sym) throw new Error('Stock ticker symbol is required.');
  return await apiGet(`${API_BASE}/${encodeURIComponent(sym)}/ema`, { period, window });
}

/**
 * Task 4: Relative Strength Index (RSI).
 */
export async function fetchRSI(ticker, period = '6mo', window = 14) {
  const sym = cleanTicker(ticker);
  if (!sym) throw new Error('Stock ticker symbol is required.');
  return await apiGet(`${API_BASE}/${encodeURIComponent(sym)}/rsi`, { period, window });
}

/**
 * Task 5: Moving Average Convergence Divergence (MACD).
 */
export async function fetchMACD(ticker, period = '6mo', fast_window = 12, slow_window = 26, signal_window = 9) {
  const sym = cleanTicker(ticker);
  if (!sym) throw new Error('Stock ticker symbol is required.');
  return await apiGet(`${API_BASE}/${encodeURIComponent(sym)}/macd`, {
    period,
    fast_window,
    slow_window,
    signal_window,
  });
}

/**
 * Task 6: Historical Volatility Calculation.
 */
export async function fetchHistoricalVolatility(ticker, period = '6mo', window = 20) {
  const sym = cleanTicker(ticker);
  if (!sym) throw new Error('Stock ticker symbol is required.');
  return await apiGet(`${API_BASE}/${encodeURIComponent(sym)}/volatility`, { period, window });
}

/**
 * Task 8: Identification of Predefined Technical Conditions.
 * Evaluates 25 deterministic, rule-based technical conditions across Tasks 1 through 6.
 */
export async function fetchTechnicalConditions(ticker, period = '6mo', options = {}) {
  const sym = cleanTicker(ticker);
  if (!sym) throw new Error('Stock ticker symbol is required.');
  return await apiGet(`${API_BASE}/${encodeURIComponent(sym)}/conditions`, {
    period,
    ...options,
  });
}

/**
 * Module 4 ML Endpoints (Tasks 1–6, Task 8, and Unified Summary).
 */
export async function fetchMLSummary(ticker, period = '2y') {
  const sym = cleanTicker(ticker);
  if (!sym) throw new Error('Stock ticker symbol is required.');
  return await apiGet(`${API_BASE}/${encodeURIComponent(sym)}/ml/summary`, { period });
}

export async function fetchMLTask(ticker, taskSlug, period = '2y') {
  const sym = cleanTicker(ticker);
  if (!sym) throw new Error('Stock ticker symbol is required.');
  return await apiGet(`${API_BASE}/${encodeURIComponent(sym)}/ml/${encodeURIComponent(taskSlug)}`, { period });
}

export async function fetchMLPriceForecast(ticker, period = '2y') {
  const sym = cleanTicker(ticker);
  if (!sym) throw new Error('Stock ticker symbol is required.');
  return await apiGet(`${API_BASE}/${encodeURIComponent(sym)}/ml/price-forecast`, { period });
}
