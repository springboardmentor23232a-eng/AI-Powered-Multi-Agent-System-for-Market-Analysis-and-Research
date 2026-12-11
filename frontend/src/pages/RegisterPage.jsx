/**
 * RegisterPage.jsx
 * Full-page layout that wraps RegistrationForm inside a glass card
 * centred on a dark gradient background with decorative market-chart SVG.
 * Color theme: Pitch black (#060608), dark charcoal (#0d0d13), crimson accents (#e11d48)
 */

import React from 'react';
import { Link } from 'react-router-dom';
import { TrendingUp } from 'lucide-react';
import RegistrationForm from '../components/auth/RegistrationForm';

// ── Decorative background financial chart line ───────
function ChartDecoration() {
  return (
    <svg
      viewBox="0 0 500 120"
      xmlns="http://www.w3.org/2000/svg"
      className="absolute bottom-0 left-0 right-0 w-full opacity-35"
      preserveAspectRatio="none"
      aria-hidden="true"
    >
      <defs>
        <linearGradient id="registerCrimsonGrad" x1="0%" y1="0%" x2="0%" y2="100%">
          <stop offset="0%" stopColor="#e11d48" stopOpacity="0.4" />
          <stop offset="100%" stopColor="#060608" stopOpacity="0" />
        </linearGradient>
      </defs>
      <polyline
        points="0,95 40,82 85,88 130,62 175,70 220,40 265,52 310,28 355,42 400,18 450,30 500,12"
        fill="none"
        stroke="#f43f5e"
        strokeWidth="2.5"
        strokeLinejoin="round"
        strokeLinecap="round"
      />
      <polygon
        points="0,95 40,82 85,88 130,62 175,70 220,40 265,52 310,28 355,42 400,18 450,30 500,12 500,120 0,120"
        fill="url(#registerCrimsonGrad)"
      />
    </svg>
  );
}

export default function RegisterPage() {
  return (
    <div className="relative flex min-h-screen flex-col items-center justify-center overflow-hidden bg-[#eef2f7] px-4 py-12">
      {/* Chart decoration */}
      <div className="pointer-events-none absolute inset-x-0 bottom-0 h-44 overflow-hidden opacity-25">
        <ChartDecoration />
      </div>

      {/* ── Card ── */}
      <div className="neu-card relative z-10 w-full max-w-md animate-neu-enter p-8 sm:p-10">
        {/* Brand header */}
        <header className="mb-8 text-center">
          {/* Logo mark */}
          <div className="mx-auto mb-4 flex h-14 w-14 items-center justify-center rounded-2xl neu-inset text-blue-600">
            <TrendingUp className="h-7 w-7 text-blue-600" aria-hidden="true" />
          </div>

          <div className="inline-flex items-center gap-1.5 px-3 py-1 mb-2.5 rounded-full neu-inset text-[11px] font-semibold tracking-wider uppercase text-slate-600">
            <span className="h-1.5 w-1.5 rounded-full bg-blue-600" />
            SAI ANALYSIS
          </div>

          <h1 className="text-2xl sm:text-3xl font-extrabold text-slate-900 tracking-tight leading-tight">
            Create an <span className="text-blue-600">Account</span>
          </h1>
          <p className="mt-2 text-xs sm:text-sm text-slate-500">
            Multi-Agent Stock Research & Market Intelligence
          </p>
        </header>

        {/* Registration form */}
        <RegistrationForm />

        {/* Footer link to login */}
        <p className="mt-7 text-center text-xs sm:text-sm text-slate-500">
          Already have an account?{' '}
          <Link
            to="/login"
            className="font-semibold text-blue-600 underline-offset-2 hover:underline hover:text-blue-700 transition-colors"
          >
            Sign in
          </Link>
        </p>
      </div>

      {/* Footer stamp */}
      <p className="relative z-10 mt-6 text-xs text-slate-500 select-none font-mono">
        © {new Date().getFullYear()} SAI ANALYSIS • Multi-Agent Stock Research & Market Intelligence
      </p>
    </div>
  );
}
