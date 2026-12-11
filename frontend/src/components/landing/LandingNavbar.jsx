import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { Menu, X, ArrowUpRight } from 'lucide-react';

const NAV_LINKS = [
  { label: 'Platform', href: '#platform' },
  { label: 'Capabilities', href: '#capabilities' },
  { label: 'Modules', href: '#modules' },
  { label: 'Technology', href: '#technology' },
  { label: 'About', href: '#about' },
];

/**
 * Custom geometric SAI ANALYSIS monogram & brand mark
 */
export function SaiLogoMark({ className = 'h-9 w-9' }) {
  return (
    <svg viewBox="0 0 40 40" fill="none" className={className} aria-hidden="true">
      <defs>
        <linearGradient id="saiLogoGrad" x1="4" y1="4" x2="36" y2="36" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#38BDF8" />
          <stop offset="55%" stopColor="#3B82F6" />
          <stop offset="100%" stopColor="#8B5CF6" />
        </linearGradient>
      </defs>
      <rect x="2" y="2" width="36" height="36" rx="9" fill="#0B1220" stroke="url(#saiLogoGrad)" strokeWidth="1.5" />
      <path d="M10 26L16 19L21 22.5L30 12" stroke="url(#saiLogoGrad)" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" />
      <path d="M25 12H30V17" stroke="#22D3EE" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" />
      <rect x="10" y="28" width="4" height="3" rx="0.8" fill="#3B82F6" opacity="0.7" />
      <rect x="16" y="25" width="4" height="6" rx="0.8" fill="#22D3EE" opacity="0.85" />
      <rect x="22" y="26.5" width="4" height="4.5" rx="0.8" fill="#8B5CF6" opacity="0.8" />
    </svg>
  );
}

export default function LandingNavbar({ onScrollTo }) {
  const [mobileOpen, setMobileOpen] = useState(false);

  const handleNavClick = (e, href) => {
    e.preventDefault();
    setMobileOpen(false);
    if (onScrollTo) onScrollTo(href);
  };

  return (
    <header className="sticky top-0 z-40 border-b border-white/[0.08] bg-[#05070C]/80 backdrop-blur-xl">
      <div className="mx-auto flex max-w-7xl items-center justify-between px-4 sm:px-6 lg:px-8 h-16 sm:h-20">
        {/* Brand */}
        <a
          href="#hero"
          onClick={(e) => handleNavClick(e, '#hero')}
          className="flex items-center gap-3 group focus:outline-none"
        >
          <SaiLogoMark className="h-9 w-9 transition-transform duration-300 group-hover:scale-105" />
          <div className="flex flex-col">
            <span className="text-sm sm:text-base font-extrabold tracking-[0.14em] text-white uppercase">
              SAI ANALYSIS
            </span>
            <span className="text-[10px] font-mono tracking-[0.2em] text-cyan-400 uppercase">
              Financial Intelligence
            </span>
          </div>
        </a>

        {/* Desktop Nav */}
        <nav className="hidden lg:flex items-center gap-7" aria-label="Landing Navigation">
          {NAV_LINKS.map((item) => (
            <a
              key={item.href}
              href={item.href}
              onClick={(e) => handleNavClick(e, item.href)}
              className="text-xs font-medium tracking-wide text-slate-300 hover:text-cyan-300 transition-colors"
            >
              {item.label}
            </a>
          ))}
        </nav>

        {/* Actions */}
        <div className="hidden md:flex items-center gap-3">
          <Link
            to="/login"
            className="px-3.5 py-2 text-xs font-semibold text-slate-200 hover:text-white transition-colors"
          >
            Sign In
          </Link>
          <Link
            to="/dashboard"
            data-magnetic
            className="inline-flex items-center gap-1.5 rounded-lg border border-cyan-400/40 bg-gradient-to-r from-blue-600 to-cyan-500 px-4 py-2 text-xs font-bold tracking-wide text-white shadow-[0_0_24px_rgba(37,99,235,0.45)] hover:shadow-[0_0_32px_rgba(34,211,238,0.55)] transition-all"
          >
            <span>Launch Terminal</span>
            <ArrowUpRight className="h-3.5 w-3.5" />
          </Link>
        </div>

        {/* Mobile Menu Trigger */}
        <button
          type="button"
          onClick={() => setMobileOpen((v) => !v)}
          className="lg:hidden inline-flex items-center justify-center rounded-lg border border-white/10 bg-white/[0.04] p-2 text-slate-200 hover:text-white"
          aria-label={mobileOpen ? 'Close navigation menu' : 'Open navigation menu'}
        >
          {mobileOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
        </button>
      </div>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="lg:hidden border-t border-white/[0.08] bg-[#070B14]/95 backdrop-blur-xl px-4 py-4 space-y-2">
          {NAV_LINKS.map((item) => (
            <a
              key={item.href}
              href={item.href}
              onClick={(e) => handleNavClick(e, item.href)}
              className="block rounded-lg px-3 py-2.5 text-sm font-medium text-slate-200 hover:bg-white/[0.06] hover:text-cyan-300"
            >
              {item.label}
            </a>
          ))}
          <div className="pt-2 border-t border-white/10 flex items-center gap-3">
            <Link
              to="/login"
              className="flex-1 text-center rounded-lg border border-white/15 bg-white/[0.04] py-2.5 text-xs font-semibold text-slate-200"
            >
              Sign In
            </Link>
            <Link
              to="/dashboard"
              className="flex-1 text-center rounded-lg bg-gradient-to-r from-blue-600 to-cyan-500 py-2.5 text-xs font-bold text-white"
            >
              Launch Terminal
            </Link>
          </div>
        </div>
      )}
    </header>
  );
}
