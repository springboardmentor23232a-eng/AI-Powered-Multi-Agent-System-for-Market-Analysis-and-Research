import React from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight, ArrowUpRight, Server, Shield, Cpu, Layers } from 'lucide-react';
import { SaiLogoMark } from './LandingNavbar';

const ARCHITECTURE_LAYERS = [
  {
    layer: '01 · Presentation & Motion',
    icon: Layers,
    accent: 'text-cyan-300 border-cyan-400/30 bg-cyan-500/10',
    items: ['React 19 + Vite', 'Tailwind CSS 3', 'GSAP + ScrollTrigger', 'Lenis Smooth Scroll', 'jsPDF + AutoTable'],
  },
  {
    layer: '02 · API & Security Gateway',
    icon: Shield,
    accent: 'text-blue-300 border-blue-400/30 bg-blue-500/10',
    items: ['Python + FastAPI', 'Pydantic v2 Validation', 'PyJWT Session Auth', 'bcrypt Password Hashing', 'Route-Scoped Endpoints'],
  },
  {
    layer: '03 · Analytical & ML Agents',
    icon: Cpu,
    accent: 'text-violet-300 border-violet-400/30 bg-violet-500/10',
    items: ['pandas & numpy', 'scikit-learn Pipelines', 'XGBoost Regressors', 'Sentiment & Conflict Parser', 'Dataset Quality Engine'],
  },
  {
    layer: '04 · Persistence & Market Feeds',
    icon: Server,
    accent: 'text-emerald-300 border-emerald-400/30 bg-emerald-500/10',
    items: ['PostgreSQL + SQLAlchemy', 'yfinance OHLCV & News', 'SEC EDGAR / NSE / BSE Filings', 'TTL Memory Cache', 'Watchlist & Archive DB'],
  },
];

export default function TechAndConversionSection({ onExplore }) {
  return (
    <>
      {/* Phase 12 — Verified Technology & Architecture */}
      <section id="technology" className="relative z-10 py-20 sm:py-28 border-t border-white/[0.06] bg-[#060A13]/80">
        <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8 space-y-12">
          <div className="scroll-reveal max-w-3xl space-y-3">
            <span className="text-xs font-mono font-semibold uppercase tracking-[0.2em] text-cyan-400">
              Verified System Architecture
            </span>
            <h2 className="text-3xl sm:text-4xl font-extrabold text-white tracking-tight">
              Engineered With Transparent, Test-Verified Foundations
            </h2>
            <p className="text-sm sm:text-base text-slate-300 leading-relaxed">
              Built directly on the repository’s full-stack architecture combining a React 19 + Vite client with FastAPI microservices, SQLAlchemy/PostgreSQL persistence, and scikit-learn / XGBoost analytics.
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-5">
            {ARCHITECTURE_LAYERS.map((tier) => {
              const Icon = tier.icon;
              return (
                <div
                  key={tier.layer}
                  className="scroll-reveal rounded-2xl border border-white/[0.09] bg-[#0A101E]/90 p-5 space-y-4 hover:border-cyan-400/40 transition-all"
                >
                  <div className="flex items-center gap-2.5">
                    <div className={`flex h-9 w-9 items-center justify-center rounded-lg border ${tier.accent}`}>
                      <Icon className="h-4 w-4" />
                    </div>
                    <h3 className="text-xs font-mono font-bold uppercase tracking-wider text-white">
                      {tier.layer}
                    </h3>
                  </div>

                  <ul className="space-y-2 pt-1">
                    {tier.items.map((tech) => (
                      <li
                        key={tech}
                        className="rounded-lg border border-white/[0.06] bg-white/[0.025] px-3 py-2 text-xs font-mono text-slate-200"
                      >
                        {tech}
                      </li>
                    ))}
                  </ul>
                </div>
              );
            })}
          </div>
        </div>
      </section>

      {/* Phase 13 — Final Conversion & Enrollment Experience */}
      <section id="about" className="relative z-10 py-24 sm:py-32 border-t border-white/[0.06] overflow-hidden">
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0"
          style={{
            background:
              'radial-gradient(ellipse 65% 60% at 50% 50%, rgba(37,99,235,0.22), rgba(6,182,212,0.08) 55%, transparent 75%)',
          }}
        />

        <div className="relative mx-auto max-w-4xl px-4 sm:px-6 lg:px-8 text-center space-y-7 scroll-reveal">
          <span className="inline-flex items-center gap-2 rounded-full border border-cyan-400/35 bg-cyan-500/10 px-4 py-1.5 text-[11px] font-mono font-semibold tracking-[0.2em] text-cyan-200 uppercase">
            SAI ANALYSIS · Ready For Research
          </span>

          <h2 className="text-3xl sm:text-5xl font-extrabold tracking-tight text-white leading-tight">
            YOUR NEXT RESEARCH EXPERIENCE STARTS HERE.
          </h2>

          <p className="text-base sm:text-lg text-slate-300 max-w-2xl mx-auto leading-relaxed">
            Explore SAI ANALYSIS and experience a unified approach to financial research and market intelligence.
          </p>

          <div className="flex flex-wrap items-center justify-center gap-3.5 pt-2">
            <button
              type="button"
              data-magnetic
              onClick={() => onExplore && onExplore('#platform')}
              className="inline-flex items-center gap-2 rounded-xl border border-white/15 bg-white/[0.05] px-5 py-3 text-sm font-semibold text-white hover:border-cyan-400/50 transition-all"
            >
              <span>Explore Platform</span>
              <ArrowRight className="h-4 w-4 text-cyan-300" />
            </button>

            <Link
              to="/dashboard"
              data-magnetic
              className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-blue-600 to-cyan-500 px-6 py-3 text-sm font-bold text-white shadow-[0_0_32px_rgba(37,99,235,0.5)] hover:shadow-[0_0_40px_rgba(34,211,238,0.65)] transition-all"
            >
              <span>Launch Terminal</span>
              <ArrowUpRight className="h-4 w-4" />
            </Link>

            <Link
              to="/login"
              className="inline-flex items-center gap-2 rounded-xl border border-white/15 bg-white/[0.03] px-5 py-3 text-sm font-semibold text-slate-200 hover:text-white hover:border-white/30 transition-all"
            >
              <span>Sign In</span>
            </Link>

            <Link
              to="/register"
              className="inline-flex items-center gap-2 rounded-xl border border-cyan-400/40 bg-cyan-500/10 px-5 py-3 text-sm font-semibold text-cyan-200 hover:bg-cyan-500/20 transition-all"
            >
              <span>Create Account</span>
            </Link>
          </div>

          <p className="text-xs font-mono text-slate-400">
            Integrated directly with existing JWT authentication and registration routes (/login and /register).
          </p>
        </div>
      </section>

      {/* Footer */}
      <footer className="relative z-10 border-t border-white/[0.08] bg-[#04060B] py-8 px-4 sm:px-6 lg:px-8">
        <div className="mx-auto max-w-7xl flex flex-col sm:flex-row items-center justify-between gap-4 text-xs text-slate-400 font-mono">
          <div className="flex items-center gap-3">
            <SaiLogoMark className="h-7 w-7" />
            <span className="text-slate-200 font-semibold">SAI ANALYSIS</span>
            <span>· Multi-Agent Stock Research Platform (Modules 1–5)</span>
          </div>
          <div className="flex items-center gap-5">
            <Link to="/login" className="hover:text-cyan-300 transition-colors">Sign In</Link>
            <Link to="/register" className="hover:text-cyan-300 transition-colors">Register</Link>
            <Link to="/dashboard" className="hover:text-cyan-300 transition-colors">Terminal</Link>
          </div>
        </div>
      </footer>
    </>
  );
}
