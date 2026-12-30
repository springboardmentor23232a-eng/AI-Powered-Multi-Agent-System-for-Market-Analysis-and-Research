export type MarketOption = 'US' | 'NYSE' | 'NASDAQ' | 'NSE' | 'BSE';
export type PeriodOption = '1mo' | '3mo' | '6mo' | '1y' | '2y' | '5y';

export const MARKET_OPTIONS: readonly MarketOption[] = ['US', 'NYSE', 'NASDAQ', 'NSE', 'BSE'];
export const PERIOD_OPTIONS: readonly PeriodOption[] = ['1mo', '3mo', '6mo', '1y', '2y', '5y'];

export function coerceMarket(value: unknown, fallback: MarketOption = 'US'): MarketOption {
  return MARKET_OPTIONS.includes(value as MarketOption) ? (value as MarketOption) : fallback;
}

export function coercePeriod(value: unknown, fallback: PeriodOption = '1y'): PeriodOption {
  return PERIOD_OPTIONS.includes(value as PeriodOption) ? (value as PeriodOption) : fallback;
}

export interface User {
  user_id: string;
  email: string;
  full_name?: string | null;
  created_at: string;
}

export interface UserPreference {
  user_id: string;
  preferred_market: MarketOption;
  preferred_analysis_period: PeriodOption;
  default_ticker?: string | null;
  created_at: string;
  updated_at: string;
}

export interface UserPreferenceUpdatePayload {
  preferred_market: MarketOption;
  preferred_analysis_period: PeriodOption;
  default_ticker?: string | null;
}

export interface AuthTokenResponse {
  access_token: string;
  token_type: string;
  expires_in_minutes: number;
  user: User;
}

export interface StockSearchItem {
  ticker: string;
  name: string;
  exchange?: string | null;
  market: string;
  currency?: string | null;
  sector?: string | null;
  quote_type?: string | null;
}

export interface StockSearchResponse {
  query: string;
  market: string;
  results: StockSearchItem[];
  provider: string;
  retrieved_at: string;
}

export interface StockQuote {
  ticker: string;
  company_name?: string | null;
  exchange?: string | null;
  market: string;
  currency?: string | null;
  sector?: string | null;
  industry?: string | null;
  website?: string | null;
  summary?: string | null;
  current_price?: number | null;
  previous_close?: number | null;
  price_change?: number | null;
  price_change_percent?: number | null;
  day_high?: number | null;
  day_low?: number | null;
  volume?: number | null;
  market_cap?: number | null;
  market_data_timestamp?: string | null;
  is_delayed_or_historical: boolean;
  data_freshness_note: string;
  provider: string;
  retrieved_at: string;
  source_url?: string | null;
  missing_fields: string[];
  validation_notes?: string[];
  staleness?: {
    status: 'current' | 'possibly_delayed' | 'stale' | 'unknown' | string;
    lag_market_days?: number | null;
    market?: string;
    note: string;
  } | null;
}

export interface SessionGapAnalysis {
  missing_weekday_sessions: number | null;
  first_session?: string | null;
  last_session?: string | null;
  note: string;
}

export interface OHLCVPoint {
  date: string;
  open?: number | null;
  high?: number | null;
  low?: number | null;
  close?: number | null;
  volume?: number | null;
}

export interface TechnicalSeriesPoint {
  date: string;
  close?: number | null;
  sma_20?: number | null;
  sma_50?: number | null;
  sma_200?: number | null;
  ema_12?: number | null;
  ema_26?: number | null;
  rsi_14?: number | null;
  macd?: number | null;
  macd_signal?: number | null;
  macd_histogram?: number | null;
  volume?: number | null;
}

export interface StockHistoryResponse {
  ticker: string;
  period: string;
  interval: string;
  currency?: string | null;
  record_count: number;
  ohlcv: OHLCVPoint[];
  indicators: TechnicalSeriesPoint[];
  provider: string;
  retrieved_at: string;
  market_data_timestamp?: string | null;
  source_url?: string | null;
  limitations: string[];
  validation_notes?: string[];
  staleness?: {
    status: 'current' | 'possibly_delayed' | 'stale' | 'unknown' | string;
    lag_market_days?: number | null;
    market?: string;
    note: string;
  } | null;
  session_gap_analysis?: SessionGapAnalysis | null;
}

export interface FinancialPeriodRecord {
  period_end: string;
  revenue?: number | null;
  net_income?: number | null;
  operating_income?: number | null;
  total_assets?: number | null;
  total_debt?: number | null;
  total_equity?: number | null;
}

export interface StockFinancialsResponse {
  ticker: string;
  company_name?: string | null;
  currency?: string | null;
  market_cap?: number | null;
  pe_ratio?: number | null;
  pb_ratio?: number | null;
  roe?: number | null;
  profit_margin?: number | null;
  debt_to_equity?: number | null;
  revenue?: number | null;
  net_income?: number | null;
  total_debt?: number | null;
  total_assets?: number | null;
  total_equity?: number | null;
  revenue_growth_yoy?: number | null;
  net_income_growth_yoy?: number | null;
  earnings_per_share?: number | null;
  historical_periods: FinancialPeriodRecord[];
  peer_comparison: Record<string, unknown>[];
  missing_data: string[];
  provider: string;
  retrieved_at: string;
  source_url?: string | null;
}

export interface AgentModeMetadata {
  agent_name: string;
  status: string;
  execution_mode: 'REAL_LLM' | 'DETERMINISTIC_FALLBACK' | 'FAILED' | string;
  llm_model?: string | null;
  duration_ms?: number;
  retry_count?: number;
  schema_validation_status?: 'VALIDATED' | 'VALIDATION_FAILED' | 'NOT_RUN' | string;
  fallback_reason?: string | null;
}

export interface AgentExecutionSummary {
  agent_name: string;
  status: 'pending' | 'running' | 'completed' | 'unavailable' | 'failed' | 'skipped' | string;
  output_json: Record<string, unknown>;
  error_message?: string | null;
  created_at?: string | null;
}

export interface SourceReference {
  source_type: string;
  title: string;
  source_url?: string | null;
  published_at?: string | null;
  retrieved_at: string;
  content_hash: string;
}

export interface ConsolidatedReportContent {
  ticker: string;
  market: string;
  company_name?: string | null;
  requested_period: string;
  executive_summary: string;
  company_overview: string;
  fundamental_analysis: string;
  technical_analysis: string;
  news_and_sentiment_analysis: string;
  risk_assessment: string;
  conflicting_evidence: string[];
  bullish_factors: string[];
  bearish_factors: string[];
  missing_information: string[];
  data_source_references: SourceReference[];
  research_timestamp: string;
  overall_research_conclusion: string;
  verified_numerical_data: Record<string, unknown>;
  historical_observations: string[];
  ai_generated_interpretations: string[];
  unverified_assumptions: string[];
  supervisor_summary?: {
    execution_plan?: string[];
    task_assignments?: Record<string, string>;
    retry_counts?: Record<string, number>;
    validation_notes?: string[];
    llm_connectivity?: {
      configured?: boolean;
      reachable?: boolean;
      provider?: string;
      is_free_local?: boolean;
      model?: string;
      duration_ms?: number;
      error_category?: string | null;
      error?: string | null;
    };
    overall_llm_status?:
      | 'ALL AGENTS USING REAL LLM'
      | 'PARTIAL FALLBACK'
      | 'API CONNECTION FAILED'
      | 'DETERMINISTIC FALLBACK (LLM NOT CONFIGURED)'
      | 'INVALID / PLACEHOLDER API KEY'
      | 'DETERMINISTIC FALLBACK (LLM ERRORS)'
      | string;
    agent_statuses?: Record<string, string>;
    agent_execution_modes?: Record<string, AgentModeMetadata>;
  };
  agent_execution_modes?: Record<string, AgentModeMetadata>;
  evaluation_metrics?: {
    calculation_accuracy_pct?: number;
    calculation_checks?: string;
    citation_coverage_pct?: number;
    citation_correctness_pct?: number;
    agent_completion_rate_pct?: number;
    error_recovery?: string;
    response_time_seconds?: number;
    operational_cost_usd?: number;
    report_completeness_pct?: number;
  };
  generation_mode: string;
  disclaimer: string;
}

export interface ResearchReportSummary {
  report_id: string;
  task_id: string;
  report_content: ConsolidatedReportContent;
  summary: string;
  limitations: string[];
  created_at: string;
}

export interface ResearchTaskResponse {
  task_id: string;
  user_id: string;
  ticker: string;
  market: string;
  requested_period: string;
  status: string;
  error_message?: string | null;
  created_at: string;
  completed_at?: string | null;
  agent_results: AgentExecutionSummary[];
  source_documents: SourceReference[];
  report?: ResearchReportSummary | null;
}

export interface ResearchHistoryItem {
  task_id: string;
  ticker: string;
  market: string;
  requested_period: string;
  status: string;
  created_at: string;
  completed_at?: string | null;
  report_id?: string | null;
  summary?: string | null;
  overall_risk?: string | null;
  overall_sentiment?: string | null;
}

export interface ResearchHistoryResponse {
  items: ResearchHistoryItem[];
  total: number;
}

export interface ResearchTaskStatus {
  task_id: string;
  status: string;
  completed_at?: string | null;
  error_message?: string | null;
  has_report: boolean;
}

export interface WatchlistItem {
  saved_stock_id: string;
  ticker: string;
  market?: string | null;
  company_name?: string | null;
  created_at: string;
  latest_price?: number | null;
  price_change_percent?: number | null;
  currency?: string | null;
}

export interface WatchlistListResponse {
  items: WatchlistItem[];
  total: number;
}
