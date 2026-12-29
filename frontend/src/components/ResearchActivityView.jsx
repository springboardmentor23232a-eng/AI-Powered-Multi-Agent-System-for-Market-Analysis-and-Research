import React, { useEffect, useMemo, useState } from 'react';
import {
  Activity,
  ArrowRight,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  FileText,
  History,
  Loader2,
  Star,
} from 'lucide-react';
import { api } from '../api/client';
import StockLogo from './StockLogo';

const INITIAL_VISIBLE_RECORDS = 5;
const BATCH_SIZE = 50;

function formatActivityDate(dateStr) {
  if (!dateStr) return '—';
  try {
    const d = new Date(dateStr);
    return d.toLocaleDateString('en-US', {
      day: 'numeric',
      month: 'short',
      year: 'numeric',
    });
  } catch {
    return dateStr;
  }
}

function getStatusBadgeStyle(status) {
  switch (status) {
    case 'COMPLETED':
      return 'bg-[#E8F8EA] text-[#1E7E34] border-[#C3E6CB]';
    case 'FAILED':
      return 'bg-rose-50 text-rose-700 border-rose-200';
    default:
      return 'bg-amber-50 text-amber-800 border-amber-200';
  }
}

export default function ResearchActivityView({
  user,
  onSelectSession,
  onNavigateToHistory,
  onNavigateToResearch,
}) {
  const [loading, setLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState(null);
  const [stats, setStats] = useState({
    totalReports: 0,
    completedSessions: 0,
    watchlistCount: 0,
  });
  const [allSessions, setAllSessions] = useState([]);
  const [isExpanded, setIsExpanded] = useState(false);

  useEffect(() => {
    let active = true;

    const loadActivity = async () => {
      setLoading(true);
      setError(null);
      try {
        const [analyticsData, sessionsData, watchlistData] = await Promise.all([
          api.getWorkspaceAnalytics().catch(() => null),
          api.listSessions(BATCH_SIZE, 0),
          api.getWatchlist().catch(() => []),
        ]);
        if (!active) return;

        const sessionRows = Array.isArray(sessionsData?.sessions)
          ? sessionsData.sessions
          : Array.isArray(sessionsData)
          ? sessionsData
          : [];

        const sortedRows = [...sessionRows].sort(
          (a, b) => new Date(b.created_at || 0).getTime() - new Date(a.created_at || 0).getTime()
        );

        const watchlistCount = Array.isArray(watchlistData)
          ? watchlistData.length
          : Array.isArray(watchlistData?.items)
          ? watchlistData.items.length
          : Number(watchlistData?.total || 0);

        const completedSessions =
          analyticsData?.status_counts?.completed ??
          sortedRows.filter((s) => s.status === 'COMPLETED').length;

        const totalReports =
          analyticsData?.total_sessions ?? sessionsData?.total ?? sortedRows.length;

        setStats({
          totalReports,
          completedSessions,
          watchlistCount,
        });
        setAllSessions(sortedRows);
        setIsExpanded(false);
      } catch (err) {
        if (active) {
          setError(err.message || 'Unable to load your research activity.');
        }
      } finally {
        if (active) setLoading(false);
      }
    };

    loadActivity();
    return () => {
      active = false;
    };
  }, [user?.user_id]);

  const handleToggleExpand = async () => {
    if (isExpanded) {
      setIsExpanded(false);
      return;
    }

    // If backend has more records beyond the initial batch, load remaining pages cleanly
    if (allSessions.length < stats.totalReports) {
      setLoadingMore(true);
      try {
        const existingIds = new Set(allSessions.map((s) => s.id));
        const merged = [...allSessions];
        let offset = allSessions.length;

        while (merged.length < stats.totalReports) {
          const nextPage = await api.listSessions(BATCH_SIZE, offset);
          const rows = Array.isArray(nextPage?.sessions) ? nextPage.sessions : [];
          if (rows.length === 0) break;
          for (const row of rows) {
            if (!existingIds.has(row.id)) {
              existingIds.add(row.id);
              merged.push(row);
            }
          }
          offset += rows.length;
        }

        merged.sort(
          (a, b) => new Date(b.created_at || 0).getTime() - new Date(a.created_at || 0).getTime()
        );
        setAllSessions(merged);
      } catch (err) {
        setError(err.message || 'Unable to load remaining research records.');
      } finally {
        setLoadingMore(false);
      }
    }

    setIsExpanded(true);
  };

  const totalCount = Math.max(allSessions.length, stats.totalReports);
  const displayedSessions = useMemo(
    () => (isExpanded ? allSessions : allSessions.slice(0, INITIAL_VISIBLE_RECORDS)),
    [allSessions, isExpanded]
  );

  const recentCompanies = useMemo(() => {
    const seen = new Set();
    const unique = [];
    for (const row of displayedSessions) {
      if (!row?.ticker || seen.has(row.ticker)) continue;
      seen.add(row.ticker);
      unique.push({
        ticker: row.ticker,
        company_name: row.company_name || row.ticker,
        session_id: row.id,
        status: row.status,
      });
    }
    return unique;
  }, [displayedSessions]);

  const showToggleControls = !loading && totalCount > INITIAL_VISIBLE_RECORDS;

  return (
    <div className="space-y-6 animate-fadeIn">
      {/* Summary KPI Row */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 sm:gap-5">
        <div className="p-5 sm:p-6 rounded-3xl bg-white border border-[#DCE7F6] shadow-xs flex items-center gap-4">
          <div className="w-12 h-12 rounded-2xl bg-[#F8FAFC] border border-[#DCE7F6] flex items-center justify-center text-[#111318] shrink-0">
            <FileText className="w-5 h-5" />
          </div>
          <div>
            <div className="text-xs font-bold text-[#64748B]">Total Research Reports</div>
            <div className="text-2xl sm:text-3xl font-black text-[#111318] tabular-nums mt-0.5">
              {loading ? '—' : stats.totalReports}
            </div>
          </div>
        </div>

        <div className="p-5 sm:p-6 rounded-3xl bg-white border border-[#DCE7F6] shadow-xs flex items-center gap-4">
          <div className="w-12 h-12 rounded-2xl bg-[#E8F8EA] border border-[#C3E6CB] flex items-center justify-center text-[#1E7E34] shrink-0">
            <CheckCircle2 className="w-5 h-5" />
          </div>
          <div>
            <div className="text-xs font-bold text-[#64748B]">Completed Sessions</div>
            <div className="text-2xl sm:text-3xl font-black text-[#111318] tabular-nums mt-0.5">
              {loading ? '—' : stats.completedSessions}
            </div>
          </div>
        </div>

        <div className="p-5 sm:p-6 rounded-3xl bg-white border border-[#DCE7F6] shadow-xs flex items-center gap-4">
          <div className="w-12 h-12 rounded-2xl bg-[#17191F] flex items-center justify-center text-[#C5F500] shrink-0">
            <Star className="w-5 h-5" />
          </div>
          <div>
            <div className="text-xs font-bold text-[#64748B]">Saved Stocks / Watchlist</div>
            <div className="text-2xl sm:text-3xl font-black text-[#111318] tabular-nums mt-0.5">
              {loading ? '—' : stats.watchlistCount}
            </div>
          </div>
        </div>
      </div>

      {/* Main Activity Card */}
      <div className="bg-white rounded-3xl p-6 sm:p-8 border border-[#DCE7F6] shadow-xs space-y-6">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div className="flex items-center gap-2.5">
            <Activity className="w-5 h-5 text-[#111318]" />
            <div>
              <h2 className="text-lg font-black text-[#111318] tracking-tight">
                Recent Research Activity
              </h2>
              <p className="text-xs text-[#64748B]">
                Authenticated research sessions generated under {user?.full_name || 'your account'}
              </p>
            </div>
          </div>

          {onNavigateToHistory && (
            <button
              type="button"
              onClick={onNavigateToHistory}
              className="self-start sm:self-auto px-4 py-2.5 rounded-full bg-[#17191F] hover:bg-black text-[#C5F500] text-xs font-black inline-flex items-center gap-2 transition cursor-pointer shrink-0"
            >
              <History className="w-3.5 h-3.5" />
              <span>Open Research History</span>
            </button>
          )}
        </div>

        {/* Recently Researched Companies Pills */}
        {!loading && recentCompanies.length > 0 && (
          <div className="space-y-2.5">
            <span className="text-[11px] font-black uppercase tracking-wider text-[#64748B] block">
              Recently Researched Companies
            </span>
            <div className="flex flex-wrap gap-2">
              {recentCompanies.map((item) => (
                <button
                  key={item.ticker}
                  type="button"
                  onClick={() => {
                    if (onSelectSession) {
                      onSelectSession(
                        item.session_id,
                        item.status === 'COMPLETED' ? 'report' : 'research'
                      );
                    }
                  }}
                  className="inline-flex items-center gap-2 px-3 py-1.5 rounded-full bg-[#F8FAFC] hover:bg-[#EEF4FF] border border-[#DCE7F6] text-xs font-bold text-[#111318] transition cursor-pointer"
                >
                  <StockLogo ticker={item.ticker} size="xs" />
                  <span>{item.ticker}</span>
                </button>
              ))}
            </div>
          </div>
        )}

        {/* Sessions List / Empty / Error */}
        {loading ? (
          <div className="py-12 flex items-center justify-center gap-2.5 text-xs font-bold text-[#64748B]">
            <Loader2 className="w-4 h-4 animate-spin text-[#111318]" />
            <span>Loading your research records...</span>
          </div>
        ) : error ? (
          <div className="p-4 rounded-2xl bg-rose-50 border border-rose-200 text-xs text-rose-700 font-semibold">
            {error}
          </div>
        ) : displayedSessions.length === 0 ? (
          <div className="p-8 rounded-2xl bg-[#F8FAFC] border border-dashed border-[#C3D6F0] text-center space-y-3">
            <p className="text-sm font-black text-[#111318]">No research sessions yet</p>
            <p className="text-xs text-[#64748B] max-w-md mx-auto">
              Start an analysis on Stock Research to build your personal FinCrew dossier archive.
            </p>
            {onNavigateToResearch && (
              <button
                type="button"
                onClick={onNavigateToResearch}
                className="px-5 py-2.5 rounded-full bg-[#C5F500] hover:bg-[#b8e600] text-[#111318] text-xs font-black inline-flex items-center gap-1.5 transition cursor-pointer"
              >
                <span>Start Stock Research</span>
                <ArrowRight className="w-3.5 h-3.5" />
              </button>
            )}
          </div>
        ) : (
          <div className="space-y-4">
            <div className="divide-y divide-gray-100 border border-[#DCE7F6] rounded-2xl overflow-hidden">
              {displayedSessions.map((session) => {
                const isIndia =
                  session.ticker?.endsWith('.NS') || session.ticker?.endsWith('.BO');
                const marketLabel = isIndia ? 'India (INR ₹)' : 'US (USD $)';
                const isCompleted = session.status === 'COMPLETED';
                return (
                  <div
                    key={session.id}
                    className="px-4 sm:px-5 py-4 bg-white hover:bg-[#F8FAFC] flex flex-col sm:flex-row sm:items-center justify-between gap-3 transition"
                  >
                    <div className="flex items-center gap-3.5 min-w-0">
                      <StockLogo ticker={session.ticker} size="sm" />
                      <div className="min-w-0">
                        <div className="flex items-center gap-2 flex-wrap">
                          <span className="text-sm font-black text-[#111318]">
                            {session.ticker}
                          </span>
                          <span className="text-xs font-semibold text-[#64748B] truncate">
                            {session.company_name || session.ticker}
                          </span>
                        </div>
                        <div className="text-[11px] font-medium text-[#64748B] mt-0.5">
                          {marketLabel} • {formatActivityDate(session.created_at)}
                        </div>
                      </div>
                    </div>

                    <div className="flex items-center gap-3 shrink-0 self-end sm:self-center">
                      <span
                        className={`px-2.5 py-0.5 rounded-full border text-[10px] font-black uppercase ${getStatusBadgeStyle(
                          session.status
                        )}`}
                      >
                        {session.status}
                      </span>

                      <button
                        type="button"
                        onClick={() => {
                          if (onSelectSession) {
                            onSelectSession(session.id, isCompleted ? 'report' : 'research');
                          }
                        }}
                        className={`px-3.5 py-1.5 rounded-full text-xs font-black inline-flex items-center gap-1.5 transition cursor-pointer ${
                          isCompleted
                            ? 'bg-[#C5F500] hover:bg-[#b8e600] text-[#111318]'
                            : 'bg-gray-100 hover:bg-gray-200 text-[#111318]'
                        }`}
                      >
                        <span>{isCompleted ? 'Open Report' : 'View Session'}</span>
                        <ArrowRight className="w-3 h-3" />
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>

            {showToggleControls && (
              <div className="flex flex-col sm:flex-row items-center justify-between gap-3 pt-1">
                <span className="text-xs font-semibold text-[#64748B]">
                  Showing {displayedSessions.length} of {totalCount} records
                </span>
                <button
                  type="button"
                  onClick={handleToggleExpand}
                  disabled={loadingMore}
                  className="px-4 py-2 rounded-full bg-[#F8FAFC] hover:bg-[#EEF4FF] border border-[#DCE7F6] text-xs font-black text-[#111318] inline-flex items-center gap-1.5 transition cursor-pointer disabled:opacity-60"
                >
                  {loadingMore ? (
                    <>
                      <Loader2 className="w-3.5 h-3.5 animate-spin" />
                      <span>Loading records...</span>
                    </>
                  ) : isExpanded ? (
                    <>
                      <span>Show Less</span>
                      <ChevronUp className="w-3.5 h-3.5" />
                    </>
                  ) : (
                    <>
                      <span>Show More</span>
                      <ChevronDown className="w-3.5 h-3.5" />
                    </>
                  )}
                </button>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
