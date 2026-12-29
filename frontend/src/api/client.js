/**
 * FinCrew Authenticated API Client
 * Centralizes all communication with backend endpoints (/api/*)
 * Enforces Bearer JWT token injection, error handling, and file downloads.
 */

const RAW_API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || '').trim();

/**
 * Resolved API base URL. Empty string in local development so Vite's /api proxy handles requests.
 */
export const API_BASE_URL = RAW_API_BASE_URL.replace(/\/+$/, '');

/**
 * Builds an API endpoint URL using VITE_API_BASE_URL when configured (production)
 * or a relative /api/... path in local development.
 */
export function buildApiUrl(path) {
  if (!path) return API_BASE_URL || '/';
  if (/^https?:\/\//i.test(path)) return path;
  const normalizedPath = path.startsWith('/') ? path : `/${path}`;
  return `${API_BASE_URL}${normalizedPath}`;
}

export function getAuthToken() {
  return localStorage.getItem('fincrew_token') || '';
}

export function setAuthSession(token, user) {
  if (token) localStorage.setItem('fincrew_token', token);
  if (user) localStorage.setItem('fincrew_user', JSON.stringify(user));
}

export function clearAuthSession() {
  localStorage.removeItem('fincrew_token');
  localStorage.removeItem('fincrew_user');
}

export async function fetchWithAuth(url, options = {}) {
  const token = getAuthToken();
  const headers = {
    'Content-Type': 'application/json',
    ...(options.headers || {}),
  };

  if (token) {
    headers['Authorization'] = `Bearer ${token}`;
  }

  const response = await fetch(buildApiUrl(url), {
    ...options,
    headers,
  });

  if (response.status === 401) {
    clearAuthSession();
    window.dispatchEvent(new CustomEvent('fincrew-session-expired'));
  }

  return response;
}

async function postPublicJson(path, body, fallbackError) {
  let res;
  try {
    res = await fetch(buildApiUrl(path), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
  } catch {
    throw new Error('Network connection error. Is the FinCrew backend running?');
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    let message = fallbackError;
    if (typeof data.detail === 'string') {
      message = data.detail;
    } else if (Array.isArray(data.detail)) {
      message = data.detail.map((item) => item.msg || item.message).join(', ');
    }
    const err = new Error(message);
    err.status = res.status;
    throw err;
  }
  return data;
}

export const api = {
  // Auth
  async getMe() {
    const res = await fetchWithAuth('/api/auth/me');
    if (!res.ok) throw new Error('Failed to fetch user profile');
    return res.json();
  },

  async getPreferences() {
    const res = await fetchWithAuth('/api/auth/preferences');
    if (!res.ok) throw new Error('Failed to fetch user preferences');
    return res.json();
  },

  async updatePreferences(prefs) {
    const res = await fetchWithAuth('/api/auth/preferences', {
      method: 'PUT',
      body: JSON.stringify(prefs),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || 'Failed to save user preferences');
    }
    return res.json();
  },

  async updateProfile(profilePayload) {
    const res = await fetchWithAuth('/api/auth/profile', {
      method: 'PUT',
      body: JSON.stringify(profilePayload),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      let msg = 'Failed to update profile';
      if (typeof err.detail === 'string') msg = err.detail;
      else if (Array.isArray(err.detail)) msg = err.detail.map((e) => e.msg).join(', ');
      throw new Error(msg);
    }
    return res.json();
  },

  async uploadAvatar(file) {
    const token = getAuthToken();
    const formData = new FormData();
    formData.append('file', file);
    const res = await fetch(buildApiUrl('/api/auth/profile/avatar'), {
      method: 'POST',
      headers: token ? { Authorization: `Bearer ${token}` } : {},
      body: formData,
    });
    if (res.status === 401) {
      clearAuthSession();
      window.dispatchEvent(new CustomEvent('fincrew-session-expired'));
    }
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || 'Failed to upload profile picture');
    }
    return res.json();
  },

  async deleteAvatar() {
    const res = await fetchWithAuth('/api/auth/profile/avatar', {
      method: 'DELETE',
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || 'Failed to remove profile picture');
    }
    return res.json();
  },

  async sendProfilePhoneOtp(countryCode, phoneNumber) {
    const res = await fetchWithAuth('/api/auth/phone/send-otp', {
      method: 'POST',
      body: JSON.stringify({ country_code: countryCode, phone_number: phoneNumber }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || 'Failed to send verification OTP');
    }
    return res.json();
  },

  async verifyProfilePhoneOtp(countryCode, phoneNumber, otp) {
    const res = await fetchWithAuth('/api/auth/phone/verify-otp', {
      method: 'POST',
      body: JSON.stringify({ country_code: countryCode, phone_number: phoneNumber, otp }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || 'Phone verification failed');
    }
    return res.json();
  },

  async sendPhoneLoginOtp(countryCode, phoneNumber) {
    return postPublicJson(
      '/api/auth/login/phone/send-otp',
      { country_code: countryCode, phone_number: phoneNumber },
      'Failed to send login OTP'
    );
  },

  async verifyPhoneLoginOtp(countryCode, phoneNumber, otp) {
    return postPublicJson(
      '/api/auth/login/phone/verify-otp',
      { country_code: countryCode, phone_number: phoneNumber, otp },
      'Invalid verification code'
    );
  },

  async sendEmailLoginOtp(email) {
    return postPublicJson(
      '/api/auth/login/email/send-otp',
      { email: email.trim().toLowerCase() },
      'Failed to send email login OTP'
    );
  },

  async verifyEmailLoginOtp(email, otp) {
    return postPublicJson(
      '/api/auth/login/email/verify-otp',
      { email: email.trim().toLowerCase(), otp },
      'Invalid email verification code'
    );
  },

  async sendPasswordResetOtp(email) {
    return postPublicJson(
      '/api/auth/password/forgot/send-otp',
      { email: email.trim().toLowerCase() },
      'Failed to send password reset code'
    );
  },

  async confirmPasswordReset({ email, otp, newPassword, confirmPassword }) {
    return postPublicJson(
      '/api/auth/password/forgot/reset',
      {
        email: email.trim().toLowerCase(),
        otp: otp.trim(),
        new_password: newPassword,
        confirm_password: confirmPassword,
      },
      'Unable to reset password'
    );
  },

  async initiateRegistration({ fullName, email, countryCode, phoneNumber, password, confirmPassword }) {
    return postPublicJson(
      '/api/auth/register/initiate',
      {
        full_name: fullName.trim(),
        email: email && email.trim() ? email.trim().toLowerCase() : null,
        country_code: countryCode || '+91',
        phone_number: phoneNumber && phoneNumber.trim() ? phoneNumber.trim() : null,
        password,
        confirm_password: confirmPassword,
      },
      'Unable to start registration'
    );
  },

  async register({ fullName, email, password, confirmPassword }) {
    return postPublicJson(
      '/api/auth/register',
      {
        full_name: fullName.trim(),
        email: email.trim().toLowerCase(),
        password,
        confirm_password: confirmPassword,
      },
      'Unable to create account'
    );
  },

  async verifyRegistrationOtp({ email, countryCode, phoneNumber, emailOtp, phoneOtp }) {
    return postPublicJson(
      '/api/auth/register/verify-otp',
      {
        email: email && email.trim() ? email.trim().toLowerCase() : null,
        country_code: countryCode || '+91',
        phone_number: phoneNumber && phoneNumber.trim() ? phoneNumber.trim() : null,
        email_otp: emailOtp && emailOtp.trim() ? emailOtp.trim() : null,
        phone_otp: phoneOtp && phoneOtp.trim() ? phoneOtp.trim() : null,
      },
      'OTP verification failed'
    );
  },

  async resendRegistrationOtp({ email, countryCode, phoneNumber, channel = null }) {
    return postPublicJson(
      '/api/auth/register/resend-otp',
      {
        email: email && email.trim() ? email.trim().toLowerCase() : null,
        country_code: countryCode || '+91',
        phone_number: phoneNumber && phoneNumber.trim() ? phoneNumber.trim() : null,
        channel,
      },
      'Unable to resend verification code'
    );
  },

  async logout() {
    try {
      await fetchWithAuth('/api/auth/logout', { method: 'POST' });
    } finally {
      clearAuthSession();
    }
  },

  async getOtpStatus() {
    const res = await fetch(buildApiUrl('/api/auth/otp-status'));
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || 'Unable to fetch OTP provider status');
    }
    return res.json();
  },

  async verifyOtpStatus(channel = 'all') {
    const params = new URLSearchParams({ channel });
    const res = await fetchWithAuth(`/api/auth/otp-status/verify?${params.toString()}`, {
      method: 'POST',
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || 'Unable to verify OTP provider connectivity');
    }
    return res.json();
  },

  // Research Analytics
  async getWorkspaceAnalytics() {
    const res = await fetchWithAuth('/api/research/analytics/summary');
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || 'Failed to fetch analytics summary');
    }
    return res.json();
  },

  // Research Sessions
  async listSessions(limit = 50, offset = 0, filters = {}) {
    const params = new URLSearchParams({
      limit: String(limit),
      offset: String(offset),
    });
    if (filters?.q && String(filters.q).trim()) params.set('q', String(filters.q).trim());
    if (filters?.market && filters.market !== 'ALL') params.set('market', filters.market);
    if (filters?.status && filters.status !== 'ALL') params.set('status', filters.status);
    if (filters?.date_from) params.set('date_from', filters.date_from);
    if (filters?.date_to) params.set('date_to', filters.date_to);
    const res = await fetchWithAuth(`/api/research/sessions?${params.toString()}`);
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || 'Failed to fetch research sessions');
    }
    return res.json();
  },

  async getSession(sessionId) {
    const res = await fetchWithAuth(`/api/research/sessions/${sessionId}`);
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || `Failed to fetch session ${sessionId}`);
    }
    return res.json();
  },

  async getReport(sessionId) {
    const res = await fetchWithAuth(`/api/research/sessions/${sessionId}/report`);
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || `Failed to fetch report for session ${sessionId}`);
    }
    return res.json();
  },

  async generateAiReport(sessionId, regenerate = false) {
    const res = await fetchWithAuth(`/api/research/sessions/${sessionId}/report/generate`, {
      method: 'POST',
      body: JSON.stringify({ regenerate }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || `Failed to generate AI report for session ${sessionId}`);
    }
    return res.json();
  },

  async startAnalysis(ticker, runSync = false, analysisPeriod = null) {
    const payload = { ticker: ticker.trim().toUpperCase() };
    if (analysisPeriod) payload.analysis_period = analysisPeriod;
    const res = await fetchWithAuth(`/api/research/analyze?run_sync=${runSync}`, {
      method: 'POST',
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      let msg = 'Failed to initiate research analysis';
      if (typeof err.detail === 'string') msg = err.detail;
      else if (Array.isArray(err.detail)) msg = err.detail.map((e) => e.msg).join(', ');
      throw new Error(msg);
    }
    return res.json();
  },

  async retrySession(sessionId, runSync = false) {
    const res = await fetchWithAuth(`/api/research/sessions/${sessionId}/start?run_sync=${runSync}`, {
      method: 'POST',
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || 'Failed to restart research session');
    }
    return res.json();
  },

  async deleteSession(sessionId) {
    const res = await fetchWithAuth(`/api/research/sessions/${sessionId}`, {
      method: 'DELETE',
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || `Failed to delete session ${sessionId}`);
    }
    return res.json();
  },

  // Stock Search
  async searchStocks(query, market = 'ALL', limit = 12) {
    const params = new URLSearchParams({
      q: query || '',
      market: market || 'ALL',
      limit: String(limit),
    });
    const res = await fetchWithAuth(`/api/stocks/search?${params.toString()}`);
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || 'Stock search failed');
    }
    return res.json();
  },

  // Watchlist
  async getWatchlist() {
    const res = await fetchWithAuth('/api/watchlist');
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || 'Failed to fetch watchlist');
    }
    return res.json();
  },

  async addToWatchlist(ticker, companyName = null, market = null) {
    const res = await fetchWithAuth('/api/watchlist', {
      method: 'POST',
      body: JSON.stringify({
        ticker: ticker.trim().toUpperCase(),
        company_name: companyName,
        market,
      }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || 'Failed to save stock to watchlist');
    }
    return res.json();
  },

  async removeFromWatchlist(itemId) {
    const res = await fetchWithAuth(`/api/watchlist/${itemId}`, {
      method: 'DELETE',
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || 'Failed to remove stock from watchlist');
    }
    return res.json();
  },

  // Comparative Analysis
  async compareStocks(sessionIds) {
    const res = await fetchWithAuth('/api/research/compare', {
      method: 'POST',
      body: JSON.stringify({ session_ids: sessionIds }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || 'Comparative analysis failed');
    }
    return res.json();
  },

  // Report Export File Download
  async downloadReport(sessionId, format = 'pdf', ticker = 'REPORT') {
    const token = getAuthToken();
    const url = buildApiUrl(`/api/research/sessions/${sessionId}/export?format=${format}`);
    const res = await fetch(url, {
      headers: {
        Authorization: `Bearer ${token}`,
      },
    });

    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || `Export failed for format ${format}`);
    }

    // Determine filename
    let filename = `${ticker}_research_${sessionId}.${format === 'markdown' ? 'md' : format}`;
    const disposition = res.headers.get('content-disposition');
    if (disposition && disposition.includes('filename=')) {
      const match = disposition.match(/filename="?([^"]+)"?/);
      if (match && match[1]) {
        filename = match[1];
      }
    }

    const blob = await res.blob();
    const blobUrl = window.URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = blobUrl;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    window.URL.revokeObjectURL(blobUrl);
    return true;
  },
};
