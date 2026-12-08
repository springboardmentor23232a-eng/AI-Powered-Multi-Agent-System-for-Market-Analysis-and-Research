import type {
  AgentName, AgentOutput, AuthProvidersResponse, Claim, Contradiction, MarketItem, Preferences, SearchHit, StockOverview, TaskDetail, TaskSummary, UserProfile, WatchItem, WatchlistSheetsResponse,
} from "./types";

function getBaseUrl(): string {
  if (import.meta.env.VITE_API_URL) return import.meta.env.VITE_API_URL;
  if (typeof window !== "undefined") {
    if (window.location.port === "8080" || window.location.port === "80" || window.location.port === "443" || window.location.port === "") {
      return "/api";
    }
    return `${window.location.protocol}//${window.location.hostname}:8001`;
  }
  return "http://localhost:8000";
}

const BASE: string = getBaseUrl();

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

let onUnauthorized: (() => void) | null = null;
export const setUnauthorizedHandler = (fn: (() => void) | null) => {
  onUnauthorized = fn;
};

function getCsrfToken(): string | null {
  if (typeof document === "undefined" || !document.cookie) return null;
  const match = document.cookie.match(/(?:^|;\s*)csrf_token=([^;]+)/);
  return match ? decodeURIComponent(match[1]) : null;
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  if (init.body && !headers.has("Content-Type")) headers.set("Content-Type", "application/json");
  const method = (init.method || "GET").toUpperCase();
  if (["POST", "PUT", "DELETE", "PATCH"].includes(method)) {
    const csrf = getCsrfToken();
    if (csrf && !headers.has("X-CSRF-Token")) {
      headers.set("X-CSRF-Token", csrf);
    }
  }
  const res = await fetch(`${BASE}${path}`, { credentials: init.credentials ?? "include", ...init, headers });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail ?? body);
    } catch {
      /* keep statusText */
    }
    if (res.status === 401 && !path.startsWith("/auth/")) {
      onUnauthorized?.();
    }
    throw new ApiError(res.status, detail);
  }
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

const post = <T,>(path: string, body: unknown) => request<T>(path, { method: "POST", body: JSON.stringify(body) });

export const api = {
  register: async (email: string, password: string, full_name?: string, confirm_password?: string): Promise<void> => {
    await post("/auth/register", {
      email,
      password,
      ...(full_name ? { full_name } : {}),
      ...(confirm_password ? { confirm_password } : {}),
    });
  },
  login: async (email: string, password: string): Promise<UserProfile> => {
    await post("/auth/login", { email, password });
    return api.me();
  },
  googleNonce: () => post<{ nonce: string }>("/auth/google/nonce", {}),
  googleLogin: async (id_token?: string, code?: string, email?: string, name?: string, nonce?: string): Promise<UserProfile> => {
    await post("/auth/google", {
      ...(id_token ? { id_token } : {}),
      ...(code ? { code } : {}),
      ...(email ? { email } : {}),
      ...(name ? { name } : {}),
      ...(nonce ? { nonce } : {}),
    });
    return api.me();
  },
  logout: () => post<{ status: string }>("/auth/logout", {}),
  me: () => request<UserProfile>("/auth/me"),
  search: (q: string, market?: string) =>
    request<{ results: SearchHit[] }>(`/stocks/search?q=${encodeURIComponent(q)}${market ? `&market=${encodeURIComponent(market)}` : ""}`),
  universe: (market = "NSE") =>
    request<{ market: string; items: { ticker: string; name: string; sector: string; market: string }[] }>(
      `/stocks/universe?market=${encodeURIComponent(market)}`
    ),
  startResearch: (ticker: string, asOf?: string, market?: string) =>
    post<TaskSummary>("/research", {
      ticker,
      ...(asOf ? { as_of: asOf } : {}),
      ...(market ? { market } : {}),
    }),
  history: () => request<TaskSummary[]>("/research"),
  detail: (id: string) => request<TaskDetail>(`/research/${id}`),
  agent: <T,>(id: string, name: AgentName) => request<AgentOutput<T>>(`/research/${id}/agents/${name}`),
  claims: (id: string) => request<Claim[]>(`/research/${id}/claims`),
  contradictions: (id: string) => request<Contradiction[]>(`/research/${id}/contradictions`),
  report: (id: string) => request<{ content: string; summary: string }>(`/research/${id}/report`),
  versions: (id: string) => request<TaskSummary[]>(`/research/${id}/versions`),
  compare: (id: string, withTaskId?: string) =>
    request<import("./types").ResearchComparison>(
      `/research/${id}/compare${withTaskId ? `?with_task_id=${encodeURIComponent(withTaskId)}` : ""}`
    ),
  watchlist: (sheet?: string) =>
    request<WatchItem[]>(sheet ? `/watchlist?sheet=${encodeURIComponent(sheet)}` : "/watchlist"),
  watch: (ticker: string, sheet?: string, market?: string) =>
    post<WatchItem>("/watchlist", { ticker, ...(sheet ? { sheet } : {}), ...(market ? { market } : {}) }),
  unwatch: (ticker: string, sheet?: string) =>
    request<void>(
      sheet
        ? `/watchlist/${encodeURIComponent(ticker)}?sheet=${encodeURIComponent(sheet)}`
        : `/watchlist/${encodeURIComponent(ticker)}`,
      { method: "DELETE" }
    ),
  getWatchlistSheets: () => request<WatchlistSheetsResponse>("/watchlist/sheets"),
  createWatchlistSheet: (name: string) => post<WatchlistSheetsResponse>("/watchlist/sheets", { name }),
  deleteWatchlistSheet: (name: string) =>
    request<WatchlistSheetsResponse>(`/watchlist/sheets/${encodeURIComponent(name)}`, { method: "DELETE" }),
  renameWatchlistSheet: (old_name: string, new_name: string) =>
    request<WatchlistSheetsResponse>("/watchlist/sheets/rename", {
      method: "PUT",
      body: JSON.stringify({ old_name, new_name }),
    }),
  setActiveWatchlistSheet: (name: string) =>
    request<WatchlistSheetsResponse>("/watchlist/sheets/active", {
      method: "PUT",
      body: JSON.stringify({ name }),
    }),
  preferences: () => request<Preferences>("/preferences"),
  setPreferences: (p: Preferences) => request<Preferences>("/preferences", { method: "PUT", body: JSON.stringify(p) }),
  overview: (ticker: string, market?: string) =>
    request<StockOverview>(
      `/stocks/${encodeURIComponent(ticker)}/overview${market ? `?market=${encodeURIComponent(market)}` : ""}`
    ),
  health: () => request<{ status: string; provider?: string; synthetic?: boolean }>("/health?detail=true"),
  markets: () => request<{ markets: MarketItem[] }>("/markets"),
  authProviders: () => request<AuthProvidersResponse>("/auth/providers"),
  financials: (ticker: string, market?: string) =>
    request<import("./types").CompanyFinancialsResponse>(
      `/stocks/${encodeURIComponent(ticker)}/financials${market ? `?market=${encodeURIComponent(market)}` : ""}`
    ),
  prices: (ticker: string, period = "2y", as_of?: string, market?: string) =>
    request<import("./types").PricesResponse>(
      `/stocks/${encodeURIComponent(ticker)}/prices?period=${period}${as_of ? `&as_of=${encodeURIComponent(as_of)}` : ""}${market ? `&market=${encodeURIComponent(market)}` : ""}`
    ),
};

export async function downloadReport(id: string, ticker: string): Promise<void> {
  const res = await fetch(`${BASE}/research/${id}/report?format=md`, {
    credentials: "include",
  });
  if (!res.ok) throw new ApiError(res.status, "Report download failed");
  const url = URL.createObjectURL(await res.blob());
  const a = document.createElement("a");
  a.href = url;
  a.download = `${ticker}_research_report.md`;
  a.click();
  URL.revokeObjectURL(url);
}
