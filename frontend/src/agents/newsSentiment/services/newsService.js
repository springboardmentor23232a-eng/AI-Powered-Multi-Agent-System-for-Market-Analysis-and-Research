/**
 * newsService.js
 * Frontend API client for Module 5 — Task 1: Financial News Retrieval.
 */

export async function fetchFinancialNews(ticker, days = 7, limit = 20) {
  const clean = (ticker || '').trim().toUpperCase();
  if (!clean) {
    throw new Error('Stock ticker symbol is required.');
  }

  const query = new URLSearchParams({
    days: String(days),
    limit: String(limit),
  });

  const res = await fetch(`/api/sentiment/${encodeURIComponent(clean)}/news?${query.toString()}`, {
    method: 'GET',
    headers: { Accept: 'application/json' },
    credentials: 'include',
  });

  if (!res.ok) {
    const errBody = await res.json().catch(() => ({}));
    throw new Error(errBody.detail || `Request failed with status ${res.status}`);
  }

  return await res.json();
}

export async function fetchOfficialAnnouncements(ticker, days = 30, limit = 20) {
  const clean = (ticker || '').trim().toUpperCase();
  if (!clean) {
    throw new Error('Stock ticker symbol is required.');
  }

  const query = new URLSearchParams({
    days: String(days),
    limit: String(limit),
  });

  const res = await fetch(`/api/sentiment/${encodeURIComponent(clean)}/announcements?${query.toString()}`, {
    method: 'GET',
    headers: { Accept: 'application/json' },
    credentials: 'include',
  });

  if (!res.ok) {
    const errBody = await res.json().catch(() => ({}));
    throw new Error(errBody.detail || `Request failed with status ${res.status}`);
  }

  return await res.json();
}

export async function fetchCorporateEvents(ticker, days = 30, limit = 20) {
  const clean = (ticker || '').trim().toUpperCase();
  if (!clean) {
    throw new Error('Stock ticker symbol is required.');
  }

  const query = new URLSearchParams({
    days: String(days),
    limit: String(limit),
  });

  const res = await fetch(`/api/sentiment/${encodeURIComponent(clean)}/events?${query.toString()}`, {
    method: 'GET',
    headers: { Accept: 'application/json' },
    credentials: 'include',
  });

  if (!res.ok) {
    const errBody = await res.json().catch(() => ({}));
    throw new Error(errBody.detail || `Request failed with status ${res.status}`);
  }

  return await res.json();
}


export async function fetchFinancialDevelopments(ticker, days = 30, limit = 20) {
  const clean = (ticker || '').trim().toUpperCase();
  if (!clean) {
    throw new Error('Stock ticker symbol is required.');
  }

  const query = new URLSearchParams({
    days: String(days),
    limit: String(limit),
  });

  const res = await fetch(`/api/sentiment/${encodeURIComponent(clean)}/developments?${query.toString()}`, {
    method: 'GET',
    headers: { Accept: 'application/json' },
    credentials: 'include',
  });

  if (!res.ok) {
    const errBody = await res.json().catch(() => ({}));
    throw new Error(errBody.detail || `Request failed with status ${res.status}`);
  }

  return await res.json();
}


export async function fetchNewsSentimentClassification(ticker, days = 30, limit = 20) {
  const clean = (ticker || '').trim().toUpperCase();
  if (!clean) {
    throw new Error('Stock ticker symbol is required.');
  }

  const query = new URLSearchParams({
    days: String(days),
    limit: String(limit),
  });

  const res = await fetch(`/api/sentiment/${encodeURIComponent(clean)}/classify?${query.toString()}`, {
    method: 'GET',
    headers: { Accept: 'application/json' },
    credentials: 'include',
  });

  if (!res.ok) {
    const errBody = await res.json().catch(() => ({}));
    throw new Error(errBody.detail || `Request failed with status ${res.status}`);
  }

  return await res.json();
}


export async function fetchConflictsAndUncertainty(ticker, days = 30, limit = 20) {
  const clean = (ticker || '').trim().toUpperCase();
  if (!clean) {
    throw new Error('Stock ticker symbol is required.');
  }

  const query = new URLSearchParams({
    days: String(days),
    limit: String(limit),
  });

  const res = await fetch(`/api/sentiment/${encodeURIComponent(clean)}/conflicts?${query.toString()}`, {
    method: 'GET',
    headers: { Accept: 'application/json' },
    credentials: 'include',
  });

  if (!res.ok) {
    const errBody = await res.json().catch(() => ({}));
    throw new Error(errBody.detail || `Request failed with status ${res.status}`);
  }

  return await res.json();
}
