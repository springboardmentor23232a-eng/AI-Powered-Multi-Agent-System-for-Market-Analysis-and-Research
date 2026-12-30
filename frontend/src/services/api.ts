import axios from 'axios';
import type {
  AuthTokenResponse,
  MarketOption,
  PeriodOption,
  ResearchHistoryResponse,
  ResearchReportSummary,
  ResearchTaskResponse,
  ResearchTaskStatus,
  StockFinancialsResponse,
  StockHistoryResponse,
  StockQuote,
  StockSearchResponse,
  User,
  UserPreference,
  UserPreferenceUpdatePayload,
  WatchlistItem,
  WatchlistListResponse,
} from '../types';

const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL?.toString().trim() || 'http://localhost:8000';

export const TOKEN_STORAGE_KEY = 'stock_analyst_jwt_token';

export const RESEARCH_TIMEOUT_MS = 240000;

const apiClient = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    'Content-Type': 'application/json',
  },
  timeout: 90000,
});

apiClient.interceptors.request.use((config) => {
  const token = localStorage.getItem(TOKEN_STORAGE_KEY);
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

apiClient.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401) {
      localStorage.removeItem(TOKEN_STORAGE_KEY);
    }
    return Promise.reject(error);
  }
);

export function extractErrorMessage(err: unknown, fallback = 'An unexpected error occurred.'): string {
  if (axios.isAxiosError(err)) {
    const detail = err.response?.data?.detail;
    if (typeof detail === 'string') return detail;
    if (err.message) return err.message;
  }
  if (err instanceof Error) return err.message;
  return fallback;
}

export const authApi = {
  async register(email: string, password: string, fullName?: string): Promise<AuthTokenResponse> {
    const { data } = await apiClient.post<AuthTokenResponse>('/api/auth/register', {
      email,
      password,
      full_name: fullName || undefined,
    });
    return data;
  },
  async login(email: string, password: string): Promise<AuthTokenResponse> {
    const { data } = await apiClient.post<AuthTokenResponse>('/api/auth/login', {
      email,
      password,
    });
    return data;
  },
  async me(): Promise<User> {
    const { data } = await apiClient.get<User>('/api/auth/me');
    return data;
  },
};

export const preferenceApi = {
  async get(): Promise<UserPreference> {
    const { data } = await apiClient.get<UserPreference>('/api/auth/preferences');
    return data;
  },
  async update(payload: UserPreferenceUpdatePayload): Promise<UserPreference> {
    const { data } = await apiClient.put<UserPreference>('/api/auth/preferences', payload);
    return data;
  },
};

export const stocksApi = {
  async search(query: string, market: string = 'ALL'): Promise<StockSearchResponse> {
    const { data } = await apiClient.get<StockSearchResponse>('/api/stocks/search', {
      params: { q: query, market, limit: 10 },
    });
    return data;
  },
  async quote(ticker: string, market?: string): Promise<StockQuote> {
    const { data } = await apiClient.get<StockQuote>(`/api/stocks/${encodeURIComponent(ticker)}/quote`, {
      params: market ? { market } : undefined,
    });
    return data;
  },
  async history(ticker: string, period: PeriodOption = '1y', market?: string): Promise<StockHistoryResponse> {
    const { data } = await apiClient.get<StockHistoryResponse>(
      `/api/stocks/${encodeURIComponent(ticker)}/history`,
      { params: { period, interval: '1d', ...(market ? { market } : {}) } }
    );
    return data;
  },
  async financials(ticker: string, market?: string): Promise<StockFinancialsResponse> {
    const { data } = await apiClient.get<StockFinancialsResponse>(
      `/api/stocks/${encodeURIComponent(ticker)}/financials`,
      { params: { include_peers: true, ...(market ? { market } : {}) } }
    );
    return data;
  },
};

export const researchApi = {
  async create(
    ticker: string,
    market: MarketOption,
    period: PeriodOption
  ): Promise<ResearchTaskResponse> {
    const { data } = await apiClient.post<ResearchTaskResponse>(
      '/api/research',
      {
        ticker,
        market,
        period,
      },
      {
        // Short timeout — just long enough to submit the task. The backend
        // returns 202 immediately when async=true, so 15 s is ample.
        timeout: 15000,
        params: { async: true },
      }
    );
    return data;
  },
  async getTask(taskId: string): Promise<ResearchTaskResponse> {
    const { data } = await apiClient.get<ResearchTaskResponse>(`/api/research/${taskId}`);
    return data;
  },
  async getTaskStatus(taskId: string): Promise<ResearchTaskStatus> {
    const { data } = await apiClient.get<ResearchTaskStatus>(`/api/research/${taskId}/status`);
    return data;
  },
  async history(limit = 30, offset = 0): Promise<ResearchHistoryResponse> {
    const { data } = await apiClient.get<ResearchHistoryResponse>('/api/research/history', {
      params: { limit, offset },
    });
    return data;
  },
  async getTaskReport(taskId: string): Promise<ResearchReportSummary> {
    const { data } = await apiClient.get<ResearchReportSummary>(`/api/research/${taskId}/report`);
    return data;
  },
  async getReportById(reportId: string): Promise<ResearchReportSummary> {
    const { data } = await apiClient.get<ResearchReportSummary>(`/api/reports/${reportId}`);
    return data;
  },
  async downloadReport(
    reportId: string,
    format: 'markdown' | 'pdf',
    ticker: string
  ): Promise<void> {
    const response = await apiClient.get<Blob>(`/api/reports/${reportId}/export`, {
      params: { format },
      responseType: 'blob',
    });
    const ext = format === 'pdf' ? 'pdf' : 'md';
    const mime = format === 'pdf' ? 'application/pdf' : 'text/markdown;charset=utf-8';
    const blob = new Blob([response.data], { type: mime });
    const url = window.URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.setAttribute('download', `${ticker}_research_report.${ext}`);
    document.body.appendChild(link);
    link.click();
    link.remove();
    window.URL.revokeObjectURL(url);
  },
};

export const watchlistApi = {
  async list(includeQuotes = true): Promise<WatchlistListResponse> {
    const { data } = await apiClient.get<WatchlistListResponse>('/api/watchlist', {
      params: { include_quotes: includeQuotes },
    });
    return data;
  },
  async add(ticker: string, market?: string, companyName?: string): Promise<WatchlistItem> {
    const { data } = await apiClient.post<WatchlistItem>('/api/watchlist', {
      ticker,
      market,
      company_name: companyName,
    });
    return data;
  },
  async remove(ticker: string): Promise<void> {
    await apiClient.delete(`/api/watchlist/${encodeURIComponent(ticker)}`);
  },
};

export default apiClient;
