import type { Claim, Signal, TaskStatus } from "../api/types";
import { formatTaskStatus } from "../lib/format";

const STATUS: Record<string, string> = {
  queued: "bg-zinc-100 text-black border border-zinc-300 font-semibold",
  running: "bg-red-50 text-red-600 border border-red-300 animate-pulse font-bold",
  completed: "bg-black text-white font-bold",
  partial: "bg-red-100 text-red-900 border border-red-300 font-bold",
  failed: "bg-red-600 text-white font-bold",
  success: "bg-black text-white font-bold",
  unavailable: "bg-zinc-100 text-zinc-600 border border-zinc-300",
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
  bullish: "bg-black text-white font-bold border border-black",
  bearish: "bg-red-600 text-white font-bold border border-red-600",
  neutral: "bg-zinc-100 text-black font-semibold border border-zinc-300",
};

export function SignalPill({ signal }: { signal: Signal | null | undefined }) {
  if (!signal) return <span className="text-xs text-zinc-400 font-medium">no signal</span>;
  return (
    <span className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs uppercase tracking-wide ${SIGNAL[signal]}`}>
      {signal}
    </span>
  );
}

const CLAIM: Record<Claim["type"], { label: string; cls: string }> = {
  FACT: { label: "FACT", cls: "bg-black text-white font-black" },
  CALCULATED: { label: "CALC", cls: "bg-zinc-800 text-white font-black" },
  INTERPRETATION: { label: "AI", cls: "bg-red-600 text-white font-black shadow-xs" },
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
      className="inline-flex items-baseline gap-2 rounded-xl border border-zinc-300 bg-white px-3.5 py-1.5 text-black shadow-xs"
      title="Claims verified against sources or recomputed by tools"
    >
      <span className="text-[10px] font-black uppercase tracking-wider text-red-600">Evidence</span>
      <span className="text-base font-black font-mono text-black">{percent}%</span>
      <span className="text-xs font-medium text-zinc-600">({verified}/{total} verified)</span>
    </div>
  );
}
