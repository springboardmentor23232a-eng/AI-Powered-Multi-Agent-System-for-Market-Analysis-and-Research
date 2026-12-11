import { useState, useEffect, useRef } from 'react';

/**
 * Shared debounced stock/company search hook backed by GET /api/stocks/search?q=...
 */
export function useCompanySearch(query, { minLength = 2, debounceMs = 250, enabled = true } = {}) {
  const cleanQuery = (query || '').trim();
  const isEligible = enabled && cleanQuery.length >= minLength;

  const [state, setState] = useState({
    queryKey: '',
    results: [],
    loading: false,
    error: null,
    hasSearched: false,
  });
  const seqRef = useRef(0);

  useEffect(() => {
    if (!isEligible) {
      return undefined;
    }

    const seq = ++seqRef.current;
    const controller = new AbortController();

    const timer = setTimeout(async () => {
      setState({
        queryKey: cleanQuery,
        results: [],
        loading: true,
        error: null,
        hasSearched: false,
      });
      try {
        const res = await fetch(`/api/stocks/search?q=${encodeURIComponent(cleanQuery)}`, {
          credentials: 'include',
          signal: controller.signal,
        });
        if (!res.ok) {
          const errJson = await res.json().catch(() => ({}));
          throw new Error(errJson.detail || `Search failed (HTTP ${res.status})`);
        }
        const json = await res.json();
        if (seq === seqRef.current) {
          setState({
            queryKey: cleanQuery,
            results: Array.isArray(json.results) ? json.results : [],
            loading: false,
            error: null,
            hasSearched: true,
          });
        }
      } catch (err) {
        if (err.name === 'AbortError') return;
        if (seq === seqRef.current) {
          setState({
            queryKey: cleanQuery,
            results: [],
            loading: false,
            error: err.message || 'Failed to fetch company suggestions.',
            hasSearched: true,
          });
        }
      }
    }, debounceMs);

    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [cleanQuery, isEligible, debounceMs]);

  const matchesCurrent = isEligible && state.queryKey === cleanQuery;
  return {
    results: matchesCurrent ? state.results : [],
    searching: matchesCurrent ? state.loading : false,
    searchError: matchesCurrent ? state.error : null,
    hasSearched: matchesCurrent ? state.hasSearched : false,
    isEligible,
  };
}
