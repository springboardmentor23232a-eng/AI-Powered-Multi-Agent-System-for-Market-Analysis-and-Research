import React, { useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Clock,
  Cpu,
  Loader2,
  ShieldCheck,
  XCircle,
} from 'lucide-react';
import type { AgentExecutionSummary, AgentModeMetadata } from '../types';

interface SupervisorSummaryInfo {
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
}

interface AgentStatusGridProps {
  agents: AgentExecutionSummary[];
  workflowStatus?: string;
  isRunning?: boolean;
  supervisorSummary?: SupervisorSummaryInfo;
}

const EXPECTED_AGENTS = [
  'Fundamental Analysis',
  'Technical Analysis',
  'News Analysis',
  'Risk Analysis',
];

export const AgentStatusGrid: React.FC<AgentStatusGridProps> = ({
  agents,
  workflowStatus,
  isRunning = false,
  supervisorSummary,
}) => {
  const [showPlan, setShowPlan] = useState(false);
  const byName = new Map(agents.map((a) => [a.agent_name, a]));

  const renderBadge = (status: string) => {
    if (status === 'completed') {
      return (
        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-medium bg-emerald-500/15 text-emerald-300 border border-emerald-500/30">
          <CheckCircle2 className="w-3 h-3" /> COMPLETED
        </span>
      );
    }
    if (status === 'unavailable') {
      return (
        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-medium bg-amber-500/15 text-amber-300 border border-amber-500/30">
          <AlertTriangle className="w-3 h-3" /> UNAVAILABLE
        </span>
      );
    }
    if (status === 'failed') {
      return (
        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-medium bg-red-500/15 text-red-300 border border-red-500/30">
          <XCircle className="w-3 h-3" /> FAILED
        </span>
      );
    }
    if (status === 'running' || isRunning) {
      return (
        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-medium bg-blue-500/15 text-blue-300 border border-blue-500/30">
          <Loader2 className="w-3 h-3 animate-spin" /> RUNNING
        </span>
      );
    }
    return (
      <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-medium bg-slate-700/40 text-slate-300 border border-slate-600/40">
        <Clock className="w-3 h-3" /> {(status || 'PENDING').toUpperCase()}
      </span>
    );
  };

  const llmConn = isRunning ? undefined : supervisorSummary?.llm_connectivity;
  const resolvedAgentModes = EXPECTED_AGENTS.map((name) => {
    if (isRunning) return 'PENDING';
    const item = byName.get(name);
    const out = (item?.output_json || {}) as Record<string, unknown>;
    const status = item?.status || 'pending';
    const legacyMode = out.generation_mode as string | undefined;
    return (
      (out.execution_mode as string) ||
      (status === 'failed'
        ? 'FAILED'
        : legacyMode === 'llm'
        ? 'REAL_LLM'
        : item
        ? 'DETERMINISTIC_FALLBACK'
        : 'PENDING')
    );
  });

  const realCount = resolvedAgentModes.filter((m) => m === 'REAL_LLM').length;
  const hasCompletedAny = agents.length > 0 && !isRunning;
  const overallStatusBadge = isRunning
    ? null
    : supervisorSummary?.overall_llm_status ||
      (hasCompletedAny
        ? realCount === EXPECTED_AGENTS.length
          ? 'ALL AGENTS USING REAL LLM'
          : realCount > 0
          ? 'PARTIAL FALLBACK'
          : 'API CONNECTION FAILED'
        : null);

  const badgeClass =
    overallStatusBadge === 'ALL AGENTS USING REAL LLM'
      ? 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30'
      : overallStatusBadge === 'PARTIAL FALLBACK'
      ? 'bg-amber-500/15 text-amber-300 border-amber-500/30'
      : overallStatusBadge === 'DETERMINISTIC FALLBACK (LLM NOT CONFIGURED)'
      ? 'bg-slate-700/50 text-slate-200 border-slate-600/60'
      : 'bg-red-500/15 text-red-300 border-red-500/30';

  return (
    <div className="bg-[#121a2d] border border-slate-800 rounded-xl p-4 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 className="text-sm font-semibold text-white">LangGraph Multi-Agent Execution Status</h3>
          <p className="text-xs text-slate-400">
            Actual execution mode, model, duration, retry count, and Pydantic schema validation per agent
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {overallStatusBadge && (
            <span
              className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-[11px] font-semibold border ${badgeClass}`}
            >
              <Cpu className="w-3 h-3" />
              {overallStatusBadge}
            </span>
          )}
          {llmConn && (
            <span
              className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-[11px] font-medium border ${
                llmConn.reachable
                  ? 'bg-purple-500/15 text-purple-300 border-purple-500/30'
                  : 'bg-amber-500/10 text-amber-300 border-amber-500/30'
              }`}
              title={llmConn.error || undefined}
            >
              {llmConn.reachable
                ? llmConn.is_free_local || llmConn.provider === 'ollama'
                  ? `Ollama Connected (${llmConn.model || 'llama3.2'} · Free)`
                  : `LLM Connected (${llmConn.model || 'gpt-4o-mini'})`
                : `Connectivity: ${llmConn.error_category || 'unavailable'}`}
            </span>
          )}
          {!isRunning && supervisorSummary?.execution_plan && supervisorSummary.execution_plan.length > 0 && (
            <button
              type="button"
              onClick={() => setShowPlan((v) => !v)}
              className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-xs font-medium bg-[#0d1322] hover:bg-slate-800 text-slate-300 border border-slate-700"
            >
              <span>Supervisor Plan</span>
              {showPlan ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
            </button>
          )}
          {(isRunning || workflowStatus) && (
            <span
              className={`px-2.5 py-1 rounded-lg text-xs font-medium border uppercase ${
                isRunning
                  ? 'bg-blue-500/15 text-blue-300 border-blue-500/30'
                  : workflowStatus === 'completed'
                  ? 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30'
                  : workflowStatus === 'completed_with_warnings'
                  ? 'bg-amber-500/15 text-amber-300 border-amber-500/30'
                  : workflowStatus === 'failed'
                  ? 'bg-red-500/15 text-red-300 border-red-500/30'
                  : 'bg-blue-500/15 text-blue-300 border-blue-500/30'
              }`}
            >
              Supervisor: {isRunning ? 'running' : workflowStatus!.replace(/_/g, ' ')}
            </span>
          )}
        </div>
      </div>

      {!isRunning && llmConn && !llmConn.reachable && llmConn.error && (
        <div className="flex items-start gap-2 rounded-lg border border-red-500/30 bg-red-500/10 px-3 py-2 text-xs text-red-200">
          <AlertTriangle className="w-4 h-4 text-red-400 shrink-0 mt-0.5" />
          <div>
            <span className="font-semibold">LLM Connectivity Notice ({llmConn.error_category || 'error'}): </span>
            <span>{llmConn.error}</span>
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
        {EXPECTED_AGENTS.map((name) => {
          const item = isRunning ? undefined : byName.get(name);
          const out = (item?.output_json || {}) as Record<string, unknown>;
          const status = isRunning ? 'running' : item?.status || 'pending';

          const legacyMode = out.generation_mode as string | undefined;
          const executionMode =
            (out.execution_mode as string) ||
            (status === 'failed'
              ? 'FAILED'
              : legacyMode === 'llm'
              ? 'REAL_LLM'
              : item
              ? 'DETERMINISTIC_FALLBACK'
              : 'PENDING');

          const modelName = (out.llm_model as string | null) || null;
          const durationMs = typeof out.duration_ms === 'number' ? out.duration_ms : null;
          const retryCount = typeof out.retry_count === 'number' ? out.retry_count : 0;
          const schemaStatus =
            (out.schema_validation_status as string) ||
            (status === 'failed' ? 'VALIDATION_FAILED' : item ? 'VALIDATED' : 'NOT_RUN');
          const reason = item?.error_message || (out.fallback_reason as string | null) || null;

          return (
            <div
              key={name}
              className="bg-[#0d1322] border border-slate-800/90 rounded-lg p-3 flex flex-col justify-between gap-2 text-[11px]"
            >
              <div className="flex items-start justify-between gap-2">
                <span className="text-xs font-semibold text-slate-100">{name}</span>
                {renderBadge(status)}
              </div>

              {item ? (
                <div className="space-y-1 text-slate-300">
                  <div className="flex items-center justify-between">
                    <span className="text-slate-400">Mode:</span>
                    <span
                      className={`font-mono font-semibold ${
                        executionMode === 'REAL_LLM'
                          ? 'text-purple-300'
                          : executionMode === 'FAILED'
                          ? 'text-red-300'
                          : 'text-amber-300'
                      }`}
                    >
                      {executionMode}
                    </span>
                  </div>
                  <div className="flex items-center justify-between">
                    <span className="text-slate-400">Model:</span>
                    <span className="font-mono text-slate-200">{modelName || 'N/A'}</span>
                  </div>
                  <div className="flex items-center justify-between">
                    <span className="text-slate-400">Schema:</span>
                    <span
                      className={`inline-flex items-center gap-1 font-mono ${
                        schemaStatus === 'VALIDATED' ? 'text-emerald-300' : 'text-red-300'
                      }`}
                    >
                      <ShieldCheck className="w-3 h-3" /> {schemaStatus}
                    </span>
                  </div>
                  <div className="flex items-center justify-between text-slate-400">
                    <span>Duration / Retries:</span>
                    <span className="font-mono text-slate-200">
                      {durationMs !== null ? `${Math.round(durationMs)} ms` : '—'} · {retryCount} retry
                    </span>
                  </div>
                  {reason && (
                    <div className="pt-1 border-t border-slate-800/80 flex items-start gap-1 text-amber-300/90">
                      <AlertTriangle className="w-3 h-3 shrink-0 mt-0.5" />
                      <span className="line-clamp-2" title={reason}>
                        {reason}
                      </span>
                    </div>
                  )}
                </div>
              ) : (
                <div className="text-slate-400">
                  {isRunning ? 'Executing inside LangGraph...' : 'Awaiting supervisor dispatch'}
                </div>
              )}
            </div>
          );
        })}
      </div>

      {!isRunning && showPlan && supervisorSummary && (
        <div className="bg-[#0d1322] border border-slate-800 rounded-lg p-3.5 grid grid-cols-1 lg:grid-cols-2 gap-4 text-xs">
          <div className="space-y-2">
            <div className="font-semibold text-blue-300">Supervisor Execution Plan</div>
            <ul className="space-y-1 text-slate-300">
              {(supervisorSummary.execution_plan || []).map((step, i) => (
                <li key={i}>{step}</li>
              ))}
            </ul>
            {llmConn && !llmConn.reachable && llmConn.error && (
              <div className="p-2 rounded bg-amber-500/10 border border-amber-500/25 text-amber-200">
                <span className="font-semibold">LLM Connectivity Detail: </span>
                {llmConn.error}
              </div>
            )}
          </div>
          <div className="space-y-2">
            <div>
              <div className="font-semibold text-purple-300 mb-1">Schema Validation & Mode Notes</div>
              <ul className="space-y-1 text-slate-300">
                {(supervisorSummary.validation_notes || []).map((note, i) => (
                  <li key={i}>• {note}</li>
                ))}
              </ul>
            </div>
            {supervisorSummary.retry_counts && (
              <div className="text-[11px] text-slate-400">
                Retries attempted:{' '}
                {Object.entries(supervisorSummary.retry_counts)
                  .map(([k, v]) => `${k}: ${v}`)
                  .join(' · ')}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
