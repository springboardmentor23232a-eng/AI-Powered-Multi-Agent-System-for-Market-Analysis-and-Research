import type { Claim, Signal, TaskStatus } from "../api/types";
import { formatTaskStatus } from "../lib/format";

const STATUS: Record<string, string> = {
  queued: "bg-[#171A20] text-zinc-400 border border-[#282D36] font-medium",
  running: "bg-blue-950/40 text-blue-400 border border-blue-800/60 animate-pulse font-semibold",
  completed: "bg-emerald-950/40 text-emerald-400 border border-emerald-800/60 font-semibold",
  partial: "bg-amber-950/40 text-amber-400 border border-amber-800/60 font-semibold",
  failed: "bg-rose-950/40 text-rose-400 border border-rose-800/60 font-semibold",
  success: "bg-emerald-950/40 text-emerald-400 border border-emerald-800/60 font-semibold",
  unavailable: "bg-[#171A20] text-zinc-500 border border-[#282D36]",
};

export function StatusPill({ status }: { status: TaskStatus | string }) {
  const label = formatTaskStatus(status);
  const key = typeof status === "string" ? status.toLowerCase() : status;
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs ${STATUS[key] ?? STATUS.queued}`}>
      <span className="size-1.5 rounded-full bg-current" aria-hidden="true" />
      <span>{label}</span>
    </span>
  );
}

const SIGNAL: Record<Signal, string> = {
  bullish: "bg-emerald-950/40 text-emerald-400 font-semibold border border-emerald-800/60",
  bearish: "bg-rose-950/40 text-rose-400 font-semibold border border-rose-800/60",
  neutral: "bg-[#171A20] text-zinc-300 font-medium border border-[#282D36]",
};

export function SignalPill({ signal }: { signal: Signal | null | undefined }) {
  if (!signal) return <span className="text-xs text-zinc-500 font-medium">no signal</span>;
  return (
    <span className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs uppercase tracking-wide ${SIGNAL[signal]}`}>
      <span className="size-1.5 rounded-full bg-current" aria-hidden="true" />
      <span>{signal}</span>
    </span>
  );
}

const CLAIM: Record<Claim["type"], { label: string; cls: string; dot: string }> = {
  FACT: {
    label: "FACT",
    cls: "bg-[#111318] text-white font-bold border border-[#282D36]",
    dot: "bg-emerald-400",
  },
  CALCULATED: {
    label: "CALC",
    cls: "bg-[#111318] text-blue-300 font-bold border border-blue-900/40",
    dot: "bg-blue-400",
  },
  INTERPRETATION: {
    label: "AI",
    cls: "bg-[#171A20] text-zinc-300 font-bold border border-[#282D36]",
    dot: "bg-zinc-400",
  },
};

export function ClaimTag({ type }: { type: Claim["type"] }) {
  const c = CLAIM[type] ?? CLAIM.INTERPRETATION;
  return (
    <span className={`inline-flex items-center gap-1 rounded px-2 py-0.5 text-[10px] tracking-wider uppercase ${c.cls}`}>
      <span className={`size-1 rounded-full ${c.dot}`} aria-hidden="true" />
      <span>{c.label}</span>
    </span>
  );
}

export function EvidenceBadge({ verified, total, percent }: { verified: number; total: number; percent: number }) {
  return (
    <div
      className="inline-flex items-baseline gap-2 rounded-xl border border-[#282D36] bg-[#111318] px-3.5 py-1.5 text-white shadow-sm"
      title="Claims verified against sources or recomputed by tools"
    >
      <span className="text-[10px] font-bold uppercase tracking-wider text-red-500">Evidence</span>
      <span className="text-base font-bold font-mono text-white">{percent}%</span>
      <span className="text-xs font-medium text-zinc-400">({verified}/{total} verified)</span>
    </div>
  );
}
