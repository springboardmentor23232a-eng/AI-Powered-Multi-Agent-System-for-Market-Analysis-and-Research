import React, { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight, ArrowUpRight, Activity, ShieldCheck, Layers } from 'lucide-react';

// Explicitly illustrative sample candlesticks for the hero visualization
const HERO_CANDLES = [
  { o: 68, h: 74, l: 64, c: 72, v: 32 },
  { o: 72, h: 76, l: 69, c: 70, v: 26 },
  { o: 70, h: 79, l: 68, c: 77, v: 44 },
  { o: 77, h: 83, l: 75, c: 81, v: 52 },
  { o: 81, h: 84, l: 74, c: 76, v: 38 },
  { o: 76, h: 86, l: 75, c: 85, v: 64 },
  { o: 85, h: 90, l: 82, c: 88, v: 58 },
  { o: 88, h: 92, l: 84, c: 86, v: 41 },
  { o: 86, h: 95, l: 85, c: 93, v: 72 },
  { o: 93, h: 97, l: 89, c: 96, v: 68 },
  { o: 96, h: 102, l: 94, c: 100, v: 79 },
  { o: 100, h: 104, l: 97, c: 98, v: 49 },
  { o: 98, h: 108, l: 96, c: 106, v: 86 },
  { o: 106, h: 112, l: 103, c: 110, v: 92 },
];

const HERO_HEADLINE_WORDS = ['THE', 'FUTURE', 'OF', 'FINANCIAL', 'RESEARCH.'];

export default function HeroSection({ onExplore, reducedMotion = false }) {
  const heroRef = useRef(null);
  const visualRef = useRef(null);
  const [parallax, setParallax] = useState({ x: 0, y: 0 });
  const [activeCandleIdx, setActiveCandleIdx] = useState(11);

  useEffect(() => {
    if (reducedMotion || window.matchMedia('(pointer: coarse)').matches) return undefined;
    const el = heroRef.current;
    if (!el) return undefined;

    const onMove = (e) => {
      const rect = el.getBoundingClientRect();
      const nx = (e.clientX - rect.left) / rect.width - 0.5;
      const ny = (e.clientY - rect.top) / rect.height - 0.5;
      setParallax({ x: nx * 16, y: ny * 12 });
    };

    el.addEventListener('mousemove', onMove, { passive: true });
    return () => el.removeEventListener('mousemove', onMove);
  }, [reducedMotion]);

  const activeCandle = HERO_CANDLES[activeCandleIdx] || HERO_CANDLES[11];

  return (
    <section
      id="hero"
      ref={heroRef}
      className="relative min-h-[calc(100vh-4rem)] flex items-center py-14 sm:py-20 overflow-hidden"
    >
      {/* Background radial atmosphere & architectural grid */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0"
        style={{
          background:
            'radial-gradient(ellipse 70% 55% at 22% 25%, rgba(37,99,235,0.22), transparent 70%), radial-gradient(ellipse 60% 50% at 80% 35%, rgba(6,182,212,0.16), transparent 65%), radial-gradient(ellipse 45% 40% at 65% 85%, rgba(124,58,237,0.14), transparent 70%)',
        }}
      />
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 opacity-[0.14]"
        style={{
          backgroundImage:
            'linear-gradient(to right, rgba(148,163,184,0.15) 1px, transparent 1px), linear-gradient(to bottom, rgba(148,163,184,0.15) 1px, transparent 1px)',
          backgroundSize: '56px 56px',
          maskImage: 'radial-gradient(ellipse 80% 75% at 50% 45%, black 35%, transparent 100%)',
        }}
      />

      <div className="relative z-10 mx-auto max-w-7xl w-full px-4 sm:px-6 lg:px-8">
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-10 lg:gap-12 items-center">
          {/* Left Copy Column */}
          <div className="lg:col-span-6 space-y-6">
            <div className="inline-flex items-center gap-2.5 rounded-full border border-cyan-400/30 bg-cyan-500/10 px-3.5 py-1.5 backdrop-blur-md">
              <span className="h-2 w-2 rounded-full bg-cyan-400 shadow-[0_0_10px_#22d3ee]" />
              <span className="text-[11px] font-mono font-semibold tracking-[0.18em] text-cyan-200 uppercase">
                Modules 1–5 Unified Financial Suite
              </span>
            </div>

            <h1 className="text-4xl sm:text-5xl xl:text-[3.75rem] font-extrabold tracking-[-0.03em] leading-[1.03] text-white">
              {HERO_HEADLINE_WORDS.map((word, idx) => (
                <span
                  key={word}
                  className={`hero-reveal-word inline-block mr-3 ${
                    word === 'FINANCIAL' || word === 'RESEARCH.'
                      ? 'bg-gradient-to-r from-cyan-300 via-blue-400 to-violet-400 bg-clip-text text-transparent'
                      : 'text-white'
                  }`}
                  style={{ transitionDelay: `${idx * 45}ms` }}
                >
                  {word}
                </span>
              ))}
            </h1>

            <p className="hero-fade-up text-lg sm:text-xl font-semibold tracking-tight text-cyan-200/95">
              Intelligence. Analysis. Insight.
            </p>

            <p className="hero-fade-up text-sm sm:text-base text-slate-300 leading-relaxed max-w-xl">
              Explore an intelligent financial research platform that brings market data, company fundamentals, technical analysis, predictive insights and financial news together in one unified experience.
            </p>

            {/* Primary & Secondary CTAs */}
            <div className="hero-fade-up flex flex-wrap items-center gap-4 pt-2">
              <button
                type="button"
                data-magnetic
                onClick={() => onExplore && onExplore('#platform')}
                className="inline-flex items-center gap-2.5 rounded-xl bg-gradient-to-r from-blue-600 via-blue-500 to-cyan-500 px-6 py-3.5 text-sm font-bold text-white shadow-[0_0_32px_rgba(37,99,235,0.45)] hover:shadow-[0_0_40px_rgba(34,211,238,0.6)] transition-all"
              >
                <span>Explore the Platform</span>
                <ArrowRight className="h-4 w-4" />
              </button>

              <Link
                to="/dashboard"
                data-magnetic
                className="inline-flex items-center gap-2 rounded-xl border border-white/15 bg-white/[0.04] px-6 py-3.5 text-sm font-semibold text-slate-100 backdrop-blur-md hover:border-cyan-400/50 hover:bg-white/[0.08] transition-all"
              >
                <span>Launch Terminal</span>
                <ArrowUpRight className="h-4 w-4 text-cyan-300" />
              </Link>
            </div>

            {/* Grounded Capability Summary Strip */}
            <div className="hero-fade-up grid grid-cols-3 gap-4 pt-5 border-t border-white/10 max-w-lg">
              <div>
                <div className="text-xl sm:text-2xl font-mono font-bold text-white">5</div>
                <div className="text-[11px] font-mono text-slate-400 uppercase tracking-wider">Active Modules</div>
              </div>
              <div>
                <div className="text-xl sm:text-2xl font-mono font-bold text-cyan-300">6-Tab</div>
                <div className="text-[11px] font-mono text-slate-400 uppercase tracking-wider">News & Conflicts</div>
              </div>
              <div>
                <div className="text-xl sm:text-2xl font-mono font-bold text-blue-400">PDF</div>
                <div className="text-[11px] font-mono text-slate-400 uppercase tracking-wider">Multi-Page Export</div>
              </div>
            </div>
          </div>

          {/* Right Layered Financial Intelligence Environment */}
          <div className="lg:col-span-6">
            <div
              ref={visualRef}
              data-cursor-label="INSPECT"
              className="relative rounded-2xl border border-white/[0.12] bg-[#0A101E]/85 p-5 sm:p-6 shadow-[0_30px_90px_rgba(0,0,0,0.65),0_0_60px_rgba(37,99,235,0.16)] backdrop-blur-xl transition-transform duration-200 ease-out"
              style={{
                transform: reducedMotion
                  ? undefined
                  : `perspective(1200px) rotateY(${parallax.x * 0.25}deg) rotateX(${-parallax.y * 0.25}deg)`,
              }}
            >
              {/* Top Bar */}
              <div className="flex items-center justify-between border-b border-white/[0.08] pb-3.5 mb-4">
                <div className="flex items-center gap-2.5">
                  <Activity className="h-4 w-4 text-cyan-400" />
                  <span className="text-xs font-mono font-bold tracking-wider text-white uppercase">
                    SAI Terminal Workspace
                  </span>
                </div>
                <span className="rounded-md border border-cyan-400/30 bg-cyan-500/10 px-2.5 py-0.5 text-[10px] font-mono font-semibold text-cyan-300 uppercase">
                  Illustrative Preview
                </span>
              </div>

              {/* Interactive SVG Candlestick + Volume Preview */}
              <div className="relative rounded-xl border border-white/[0.07] bg-[#060913]/90 p-3 sm:p-4">
                <div className="flex flex-wrap items-center justify-between gap-2 mb-3 text-[11px] font-mono">
                  <div className="flex items-center gap-3 text-slate-300">
                    <span>O: <strong className="text-white">{activeCandle.o}</strong></span>
                    <span>H: <strong className="text-cyan-300">{activeCandle.h}</strong></span>
                    <span>L: <strong className="text-rose-400">{activeCandle.l}</strong></span>
                    <span>C: <strong className="text-emerald-300">{activeCandle.c}</strong></span>
                  </div>
                  <span className="text-slate-400">Vol Index: {activeCandle.v}</span>
                </div>

                <svg viewBox="0 0 420 190" className="w-full h-44 sm:h-52 overflow-visible" aria-label="Illustrative Candlestick Preview">
                  <defs>
                    <linearGradient id="heroLineGlow" x1="0%" y1="0%" x2="100%" y2="0%">
                      <stop offset="0%" stopColor="#3B82F6" />
                      <stop offset="50%" stopColor="#22D3EE" />
                      <stop offset="100%" stopColor="#8B5CF6" />
                    </linearGradient>
                  </defs>

                  {/* Horizontal guide lines */}
                  {[35, 75, 115, 150].map((y) => (
                    <line
                      key={y}
                      x1="12"
                      y1={y}
                      x2="408"
                      y2={y}
                      stroke="rgba(148,163,184,0.12)"
                      strokeDasharray="3 4"
                    />
                  ))}

                  {/* Volume Bars */}
                  {HERO_CANDLES.map((c, idx) => {
                    const x = 22 + idx * 28;
                    const vh = (c.v / 100) * 30;
                    const bullish = c.c >= c.o;
                    return (
                      <rect
                        key={`vol-${idx}`}
                        x={x - 5}
                        y={180 - vh}
                        width="10"
                        height={vh}
                        rx="1.5"
                        fill={bullish ? 'rgba(34,211,238,0.28)' : 'rgba(244,63,94,0.25)'}
                      />
                    );
                  })}

                  {/* Smoothed signal overlay line */}
                  <polyline
                    points={HERO_CANDLES.map((c, idx) => `${22 + idx * 28},${165 - (c.c - 58) * 2.2}`).join(' ')}
                    fill="none"
                    stroke="url(#heroLineGlow)"
                    strokeWidth="2"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  />

                  {/* Candlesticks + Hover targets */}
                  {HERO_CANDLES.map((c, idx) => {
                    const x = 22 + idx * 28;
                    const yHigh = 165 - (c.h - 58) * 2.2;
                    const yLow = 165 - (c.l - 58) * 2.2;
                    const yOpen = 165 - (c.o - 58) * 2.2;
                    const yClose = 165 - (c.c - 58) * 2.2;
                    const top = Math.min(yOpen, yClose);
                    const h = Math.max(Math.abs(yClose - yOpen), 3);
                    const bullish = c.c >= c.o;
                    const color = bullish ? '#22D3EE' : '#F43F5E';
                    const isActive = idx === activeCandleIdx;

                    return (
                      <g
                        key={`candle-${idx}`}
                        className="cursor-pointer"
                        onMouseEnter={() => setActiveCandleIdx(idx)}
                      >
                        {isActive && (
                          <line
                            x1={x}
                            y1="10"
                            x2={x}
                            y2="180"
                            stroke="rgba(56,189,248,0.45)"
                            strokeDasharray="3 3"
                          />
                        )}
                        <line x1={x} y1={yHigh} x2={x} y2={yLow} stroke={color} strokeWidth="1.5" />
                        <rect
                          x={x - 6}
                          y={top}
                          width="12"
                          height={h}
                          rx="1.5"
                          fill={color}
                          opacity={isActive ? 1 : 0.82}
                        />
                        <rect x={x - 13} y="10" width="26" height="172" fill="transparent" />
                      </g>
                    );
                  })}
                </svg>
              </div>

              {/* Floating Micro Intelligence Panels */}
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 mt-4">
                <div className="rounded-xl border border-white/[0.08] bg-white/[0.03] p-3">
                  <div className="flex items-center gap-1.5 text-[10px] font-mono text-cyan-300 uppercase">
                    <ShieldCheck className="h-3.5 w-3.5" />
                    <span>Validation Engine</span>
                  </div>
                  <p className="mt-1 text-xs font-semibold text-white">OHLCV Quality Tiers</p>
                  <p className="text-[11px] text-slate-400">Null, gap & outlier checks</p>
                </div>

                <div className="rounded-xl border border-white/[0.08] bg-white/[0.03] p-3">
                  <div className="flex items-center gap-1.5 text-[10px] font-mono text-blue-300 uppercase">
                    <Layers className="h-3.5 w-3.5" />
                    <span>Technical + ML</span>
                  </div>
                  <p className="mt-1 text-xs font-semibold text-white">SMA · EMA · RSI · MACD</p>
                  <p className="text-[11px] text-slate-400">Trend & forecast horizon</p>
                </div>

                <div className="rounded-xl border border-white/[0.08] bg-white/[0.03] p-3">
                  <div className="text-[10px] font-mono text-violet-300 uppercase">News & Conflicts</div>
                  <p className="mt-1 text-xs font-semibold text-white">6 Intelligence Views</p>
                  <p className="text-[11px] text-slate-400">Filings, sentiment & figures</p>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
