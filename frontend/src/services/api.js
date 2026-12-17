import axios from 'axios';

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || '';

const api = axios.create({
  baseURL: API_BASE_URL,
  withCredentials: true, // Crucial for sending/receiving HTTP-only JWT cookies
  headers: {
    'Content-Type': 'application/json',
  },
});

export const authService = {
  register: async (payload) => {
    const response = await api.post('/api/auth/register', payload);
    return response.data;
  },

  login: async (credentials) => {
    const response = await api.post('/api/auth/login', credentials);
    return response.data;
  },

  logout: async () => {
    const response = await api.post('/api/auth/logout');
    return response.data;
  },

  getMe: async () => {
    const response = await api.get('/api/auth/me');
    return response.data;
  },

  getGoogleAuthUrl: () => `${API_BASE_URL || 'http://localhost:8000'}/api/auth/google/login`,
  getAppleAuthUrl: () => `${API_BASE_URL || 'http://localhost:8000'}/api/auth/apple/login`,
};

export const stockService = {
  search: async (query) => {
    const response = await api.get(`/api/stocks/search`, {
      params: { q: query },
    });
    return response.data;
  },

  getHistorical: async (ticker, period = '1y') => {
    const response = await api.get(`/api/stocks/${encodeURIComponent(ticker)}/historical`, {
      params: { period },
    });
    return response.data;
  },

  getProfile: async (ticker) => {
    const response = await api.get(`/api/stocks/${encodeURIComponent(ticker)}/profile`);
    return response.data;
  },

  getFinancials: async (ticker) => {
    const response = await api.get(`/api/stocks/${encodeURIComponent(ticker)}/financials`);
    return response.data;
  },

  getFundamentalAnalysis: async (ticker, peer = null) => {
    const params = peer ? { peer } : {};
    const response = await api.get(`/api/stocks/${encodeURIComponent(ticker)}/fundamental`, { params });
    return response.data;
  },

  getTechnicalAnalysis: async (ticker, period = '1y') => {
    const response = await api.get(`/api/stocks/${encodeURIComponent(ticker)}/technical`, {
      params: { period },
    });
    return response.data;
  },

  getNewsSentiment: async (ticker) => {
    const response = await api.get(`/api/stocks/${encodeURIComponent(ticker)}/news`);
    return response.data;
  },

  getRiskAnalysis: async (ticker) => {
    const response = await api.get(`/api/stocks/${encodeURIComponent(ticker)}/risk`);
    return response.data;
  },
};

export const dashboardService = {
  getWatchlists: async () => {
    const response = await api.get('/api/dashboard/watchlists');
    return response.data;
  },

  createWatchlist: async (name) => {
    const response = await api.post('/api/dashboard/watchlists', { name });
    return response.data;
  },

  deleteWatchlist: async (watchlistId) => {
    const response = await api.delete(`/api/dashboard/watchlists/${watchlistId}`);
    return response.data;
  },

  getWatchlist: async (watchlistId = null) => {
    const params = watchlistId ? { watchlist_id: watchlistId } : {};
    const response = await api.get('/api/dashboard/watchlist', { params });
    return response.data;
  },

  addToWatchlist: async (ticker, watchlistId = null) => {
    const payload = watchlistId ? { ticker, watchlist_id: watchlistId } : { ticker };
    const response = await api.post('/api/dashboard/watchlist', payload);
    return response.data;
  },

  removeFromWatchlist: async (savedStockId) => {
    const response = await api.delete(`/api/dashboard/watchlist/${savedStockId}`);
    return response.data;
  },

  getRecentResearch: async () => {
    const response = await api.get('/api/dashboard/recent-research');
    return response.data;
  },

  createResearchTask: async (taskData) => {
    const response = await api.post('/api/dashboard/research', taskData);
    return response.data;
  },

  getResearchReport: async (taskId) => {
    const response = await api.get(`/api/dashboard/research/${taskId}/report`);
    return response.data;
  },

  downloadResearchExcel: async (taskId) => {
    const response = await api.get(`/api/dashboard/research/${taskId}/excel`, {
      responseType: 'blob',
    });
    return response.data;
  },

  deleteResearch: async (taskId) => {
    const response = await api.delete(`/api/dashboard/research/${taskId}`);
    return response.data;
  },

  getPreferences: async () => {
    const response = await api.get('/api/dashboard/preferences');
    return response.data;
  },

  updatePreferences: async (preferences) => {
    const response = await api.put('/api/dashboard/preferences', preferences);
    return response.data;
  },
};

export default api;
