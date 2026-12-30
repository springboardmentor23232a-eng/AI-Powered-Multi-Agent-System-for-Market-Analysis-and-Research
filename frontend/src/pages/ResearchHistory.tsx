import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Download, ExternalLink, History, RefreshCw } from 'lucide-react';
import { extractErrorMessage, researchApi } from '../services/api';
import type { ResearchHistoryItem } from '../types';

export const ResearchHistory: React.FC = () => {
  const navigate = useNavigate();
  const [items, setItems] = useState<ResearchHistoryItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadHistory = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await researchApi.history(50, 0);
      setItems(res.items);
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to load research history.'));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadHistory();
  }, []);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-2.5">
          <History className="w-6 h-6 text-blue-400" />
          <div>
            <h1 className="text-xl font-bold text-white">Research History</h1>
            <p className="text-xs text-slate-400">
              Audit trail of all multi-agent stock research tasks and saved reports
            </p>
          </div>
        </div>
        <button
          type="button"
          onClick={loadHistory}
          className="flex items-center gap-1.5 px-3 py-2 rounded-lg text-xs font-medium bg-[#121a2d] hover:bg-slate-800 border border-slate-700 text-slate-200"
        >
          <RefreshCw className="w-3.5 h-3.5" /> Refresh
        </button>
      </div>

      {error && (
        <div className="p-3 rounded-lg bg-red-500/10 border border-red-500/30 text-xs text-red-300">
          {error}
        </div>
      )}

      {loading ? (
        <div className="bg-[#121a2d] border border-slate-800 rounded-xl p-8 text-center text-sm text-slate-400">
          Loading research history...
        </div>
      ) : items.length === 0 ? (
        <div className="bg-[#121a2d] border border-slate-800 rounded-xl p-8 text-center text-sm text-slate-400">
          No research tasks found yet. Run an analysis from the Dashboard or Stock Research page.
        </div>
      ) : (
        <div className="bg-[#121a2d] border border-slate-800 rounded-xl overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-[#0d1322] text-slate-400 uppercase tracking-wider text-[11px]">
                <tr>
                  <th className="px-4 py-3">Ticker</th>
                  <th className="px-4 py-3">Market / Period</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Risk / Sentiment</th>
                  <th className="px-4 py-3">Created</th>
                  <th className="px-4 py-3 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {items.map((item) => (
                  <tr key={item.task_id} className="hover:bg-slate-800/30">
                    <td className="px-4 py-3 font-mono font-semibold text-white">
                      {item.ticker}
                    </td>
                    <td className="px-4 py-3 text-slate-300">
                      {item.market} · {item.requested_period}
                    </td>
                    <td className="px-4 py-3">
                      <span
                        className={`px-2 py-0.5 rounded-full text-[10px] font-semibold uppercase ${
                          item.status === 'completed'
                            ? 'bg-emerald-500/15 text-emerald-300'
                            : item.status === 'completed_with_warnings'
                            ? 'bg-amber-500/15 text-amber-300'
                            : 'bg-red-500/15 text-red-300'
                        }`}
                      >
                        {item.status.replace(/_/g, ' ')}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-slate-300">
                      {item.overall_risk ? `Risk: ${item.overall_risk}` : '—'}
                      {item.overall_sentiment ? ` · Sent: ${item.overall_sentiment}` : ''}
                    </td>
                    <td className="px-4 py-3 text-slate-400">
                      {new Date(item.created_at).toLocaleString()}
                    </td>
                    <td className="px-4 py-3 text-right">
                      <div className="inline-flex items-center gap-3">
                        {item.report_id && (
                          <>
                            <button
                              type="button"
                              onClick={() =>
                                researchApi
                                  .downloadReport(item.report_id!, 'markdown', item.ticker)
                                  .catch((err) =>
                                    setError(extractErrorMessage(err, 'Markdown export failed.'))
                                  )
                              }
                              className="inline-flex items-center gap-1 text-slate-300 hover:text-white"
                              title="Download Markdown"
                            >
                              <Download className="w-3 h-3" /> MD
                            </button>
                            <button
                              type="button"
                              onClick={() =>
                                researchApi
                                  .downloadReport(item.report_id!, 'pdf', item.ticker)
                                  .catch((err) =>
                                    setError(extractErrorMessage(err, 'PDF export failed.'))
                                  )
                              }
                              className="inline-flex items-center gap-1 text-purple-300 hover:text-purple-200"
                              title="Download PDF"
                            >
                              <Download className="w-3 h-3" /> PDF
                            </button>
                          </>
                        )}
                        <button
                          type="button"
                          onClick={() => navigate(`/research?taskId=${item.task_id}`)}
                          className="inline-flex items-center gap-1 text-blue-400 hover:text-blue-300 font-medium"
                        >
                          Open Report <ExternalLink className="w-3 h-3" />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
};
