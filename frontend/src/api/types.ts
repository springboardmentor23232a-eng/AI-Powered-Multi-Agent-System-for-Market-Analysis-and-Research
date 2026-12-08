export type Signal = "bullish" | "bearish" | "neutral";
export type TaskStatus = "queued" | "running" | "completed" | "partial" | "failed";
export type AgentName = "fundamental" | "technical" | "news" | "risk";

export interface TaskProgressStep {
  step: string;
  status: "pending" | "running" | "completed" | "success" | "failed" | "unavailable";
  started_at: string | null;
  finished_at: string | null;
  duration_ms: number;
  attempts: number;
}

export interface TaskSummary {
  task_id: string;
  ticker: string;
  company_name?: string | null;
  market: string;
  requested_period?: string;
  status: TaskStatus;
  created_at: string;
  completed_at: string | null;
  evidence_percent?: number | null;
  progress_percent?: number | null;
}

export interface TaskDetail extends TaskSummary {
  period: string;
  as_of: string | null;
  latency_ms: number | null;
  tokens_used: number | null;
  error: string | null;
  agents: { agent: AgentName; status: string; attempts: number; latency_ms: number | null; error: string | null }[];
  evidence: { total: number; verified: number; percent: number };
  progress?: TaskProgressStep[];
  progress_percent?: number;
}

export interface FundamentalCriterion {
  key: string;
  label: string;
  status: "met" | "not_met" | "n/a";
  value: number | null;
}

export interface FundamentalData {
  metrics: Record<string, number | null>;
  criteria?: FundamentalCriterion[];
  fiscal_year?: number | null;
  peer_comparisons?: Record<string, number>;
  peer_ranks?: Record<string, { rank: number; total: number }>;
  multi_year_cagr?: Record<string, {
    value: number | null;
    start_year: number | null;
    end_year: number | null;
  }>;
  historical_rows?: {
    year: number;
    revenue: number | null;
    net_income: number | null;
    revenue_yoy: number | null;
    net_income_yoy: number | null;
    net_margin: number | null;
  }[];
  best_net_margin_year?: number | null;
  worst_net_margin_year?: number | null;
  sections_summary?: Record<string, string>;
  valuation_basis?: string | null;
  data_quality_issues?: string[];
  trend: Record<string, number[]>;
  signal: Signal;
  summary: string;
  model_insights?: Record<string, any> | null;
}

export interface ChartSeries {
  dates: string[];
  open?: number[];
  high?: number[];
  low?: number[];
  close: number[];
  volume?: number[];
  sma20?: (number | null)[];
  ema20?: (number | null)[];
  sma50: (number | null)[];
  ema50?: (number | null)[];
  sma200: (number | null)[];
  rsi14: (number | null)[];
  macd: (number | null)[];
  macd_signal: (number | null)[];
  macd_histogram?: (number | null)[];
  rolling_vol20?: (number | null)[];
}

export interface TechnicalConditionResult {
  id: string;
  label: string;
  status: "true" | "false" | "unavailable";
  direction: "upward" | "downward" | "neutral";
  crossover_date?: string | null;
}

export interface TechnicalData {
  indicators: Record<string, number | null>;
  conditions: string[];
  condition_results?: TechnicalConditionResult[];
  trend_label?: "Upward" | "Mixed" | "Downward" | string;
  sections_summary?: Record<string, string>;
  disclaimer?: string;
  signal: Signal;
  summary: string;
  chart: ChartSeries;
  model_insights?: Record<string, any> | null;
}

export interface NewsItem {
  title: string;
  url: string;
  published_at: string | null;
  sentiment: "positive" | "negative" | "neutral";
  event_type: string | null;
  publisher?: string | null;
  source_tier?: string;
  confidence?: number | null;
}

export interface NewsData {
  items: NewsItem[];
  signal: Signal;
  summary: string;
  model_insights?: Record<string, any> | null;
}

export interface Contradiction {
  agent_a: string;
  agent_b: string;
  severity: string;
  description: string;
}

export interface RiskData {
  volatility_annualized: number | null;
  max_drawdown: number | null;
  risks: string[];
  scenarios: string[];
  stale_or_missing: string[];
  contradictions: Contradiction[];
  summary: string;
  model_insights?: Record<string, any> | null;
}

export interface AgentOutput<T> {
  agent: AgentName;
  status: string;
  attempts: number;
  error: string | null;
  data: T;
  limitations: string[];
}

export interface Claim {
  claim_id: string;
  agent: AgentName;
  type: "FACT" | "CALCULATED" | "INTERPRETATION";
  text: string;
  evidence: Record<string, unknown>;
  verified: boolean;
  note: string | null;
}

export interface SearchHit {
  ticker: string;
  name: string;
  market: string;
}

export interface WatchItem {
  ticker: string;
  name: string | null;
  market?: string;
  added_at?: string;
  last_close?: number | null;
  change?: number | null;
  change_pct?: number | null;
  as_of?: string | null;
  sheet?: string;
}

export interface WatchlistSheetsResponse {
  sheets: string[];
  active: string;
  counts: Record<string, number>;
}

export interface StockOverview {
  ticker: string;
  name: string;
  sector: string | null;
  industry: string | null;
  last_close: number | null;
  prev_close: number | null;
  change: number | null;
  change_pct: number | null;
  as_of: string | null;
  retrieval_time: string | null;
}

export interface Preferences {
  market: string;
  analysis_period: string;
}

export interface ValidationIssue {
  code: string;
  severity: "warning" | "error";
  message: string;
  count?: number;
}

export interface ValidationReport {
  rows_in: number;
  rows_out: number;
  issues: ValidationIssue[];
  is_usable: boolean;
}

export interface MarketSource {
  provider: string;
  retrieved_at: string;
  retrieved_at_local?: string | null;
  timezone?: string;
  content_hash?: string;
  from_cache?: boolean;
}

export interface PricesResponse {
  ticker: string;
  market: string;
  symbol: string;
  period: string;
  as_of: string | null;
  rows: {
    date: string;
    open: number;
    high: number;
    low: number;
    close: number;
    volume: number;
  }[];
  validation?: ValidationReport;
  source?: MarketSource;
  url?: string;
}

export interface AnnualFinancialRow {
  year: number;
  revenue?: number | null;
  gross_profit?: number | null;
  operating_income?: number | null;
  net_income?: number | null;
  total_assets?: number | null;
  total_liabilities?: number | null;
  total_debt?: number | null;
  total_equity?: number | null;
  cash?: number | null;
  operating_cash_flow?: number | null;
  capital_expenditure?: number | null;
  free_cash_flow?: number | null;
}

export interface CompanyFinancialsResponse {
  ticker: string;
  market: string;
  symbol: string;
  as_of?: string | null;
  data: {
    profile?: {
      longName?: string;
      sector?: string;
      industry?: string;
      exchange?: string;
      marketCap?: number;
      currency?: string;
      sharesOutstanding?: number;
      trailingPE?: number;
      priceToBook?: number;
      returnOnEquity?: number;
    };
    annual?: AnnualFinancialRow[];
  };
  issues?: ValidationIssue[];
  source?: MarketSource;
  url?: string;
}

export interface UserProfile {
  user_id: string;
  email: string;
  full_name: string | null;
  preferences: Record<string, unknown> | null;
}

export interface MarketItem {
  code: string;
  name: string;
  currency: string;
  timezone: string;
  close_time: string;
  close_buffer_minutes: number;
  yahoo_suffix: string;
  status: "supported" | "not_supported";
  tickers_count: number;
  reason: string | null;
}

export interface AuthProvidersResponse {
  google: boolean;
  google_client_id?: string | null;
  is_placeholder_client_id?: boolean;
  email_password: boolean;
}

export type EvolutionStatus =
  | "NEW"
  | "RESOLVED"
  | "PERSISTENT"
  | "WORSENING"
  | "IMPROVING"
  | "CHANGED"
  | "INCOMPARABLE";

export interface EvolutionFinding {
  dimension: string;
  name: string;
  status: EvolutionStatus;
  before: string | null;
  after: string | null;
  detail: string;
}

export interface ComparisonTaskMeta {
  task_id: string;
  created_at: string;
  completed_at: string | null;
  status: string;
  requested_period: string;
  fiscal_year: number | null;
  total_claims: number;
  verified_claims: number;
  evidence_percent: number;
  source_count: number;
  latest_retrieved_at: string | null;
}

export interface ResearchComparison {
  has_prior: boolean;
  ticker: string;
  market: string;
  current_task_id?: string;
  baseline_task?: ComparisonTaskMeta;
  current_task?: ComparisonTaskMeta;
  counts: Record<string, number>;
  incomparability_notes: string[];
  findings: EvolutionFinding[];
}
