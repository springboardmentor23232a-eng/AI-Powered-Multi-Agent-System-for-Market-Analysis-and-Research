import type { Claim, Signal, TaskStatus } from "../api/types";
import { formatTaskStatus } from "../lib/format";

const STATUS: Record<string, string> = {
  queued: "bg-zinc-900 text-zinc-400 border border-zinc-800 font-semibold",
  running: "bg-red-950/80 text-red-400 border border-red-700/80 animate-pulse font-bold shadow-xs",
  completed: "bg-zinc-900 text-white border border-zinc-700 font-bold",
  partial: "bg-red-950 text-red-300 border border-red-800 font-bold",
  failed: "bg-red-900 text-white border border-red-600 font-bold",
  success: "bg-zinc-900 text-white border border-zinc-700 font-bold",
  unavailable: "bg-zinc-900 text-zinc-500 border border-zinc-800",
};

export function StatusPill({ status }: { status: TaskStatus | string }) {
  const label = formatTaskStatus(status);
  const key = typeof status === "string" ? status.toLowerCase() : status;
  return (
    <span className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs ${STATUS[key] ?? STATUS.queued}`}>
      {label}
    </span>
  );
}

const SIGNAL: Record<Signal, string> = {
  bullish: "bg-zinc-900 text-white font-bold border border-zinc-700",
  bearish: "bg-red-950 text-red-400 font-bold border border-red-800",
  neutral: "bg-zinc-900 text-zinc-400 font-semibold border border-zinc-800",
};

export function SignalPill({ signal }: { signal: Signal | null | undefined }) {
  if (!signal) return <span className="text-xs text-zinc-500 font-medium">no signal</span>;
  return (
    <span className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs uppercase tracking-wide ${SIGNAL[signal]}`}>
      {signal}
    </span>
  );
}

const CLAIM: Record<Claim["type"], { label: string; cls: string }> = {
  FACT: { label: "FACT", cls: "bg-zinc-900 text-white font-black border border-zinc-700" },
  CALCULATED: { label: "CALC", cls: "bg-zinc-950 text-zinc-300 font-black border border-zinc-800" },
  INTERPRETATION: { label: "AI", cls: "bg-red-950 text-red-400 font-black border border-red-800 shadow-xs" },
};

export function ClaimTag({ type }: { type: Claim["type"] }) {
  const c = CLAIM[type];
  return (
    <span className={`inline-block rounded px-2 py-0.5 text-[10px] tracking-wider uppercase ${c.cls}`}>
      {c.label}
    </span>
  );
}

export function EvidenceBadge({ verified, total, percent }: { verified: number; total: number; percent: number }) {
  return (
    <div
      className="inline-flex items-baseline gap-2 rounded-xl border border-zinc-800 bg-[#09090b] px-3.5 py-1.5 text-white shadow-sm ring-1 ring-white/5"
      title="Claims verified against sources or recomputed by tools"
    >
      <span className="text-[10px] font-black uppercase tracking-wider text-red-500">Evidence</span>
      <span className="text-base font-black font-mono text-white">{percent}%</span>
      <span className="text-xs font-medium text-zinc-400">({verified}/{total} verified)</span>
    </div>
  );
}
