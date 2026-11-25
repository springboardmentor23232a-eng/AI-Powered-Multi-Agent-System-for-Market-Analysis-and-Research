import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import type { AuthProvidersResponse, MarketItem } from "../api/types";

const DEFAULT_MARKETS: MarketItem[] = [
  {
    code: "NSE",
    name: "National Stock Exchange of India",
    currency: "INR",
    timezone: "Asia/Kolkata",
    close_time: "15:30",
    close_buffer_minutes: 30,
    yahoo_suffix: ".NS",
    status: "supported",
    tickers_count: 20,
    reason: null,
  },
  {
    code: "BSE",
    name: "Bombay Stock Exchange",
    currency: "INR",
    timezone: "Asia/Kolkata",
    close_time: "15:30",
    close_buffer_minutes: 30,
    yahoo_suffix: ".BO",
    status: "supported",
    tickers_count: 20,
    reason: null,
  },
  {
    code: "NASDAQ",
    name: "Nasdaq Stock Market",
    currency: "USD",
    timezone: "America/New_York",
    close_time: "16:00",
    close_buffer_minutes: 30,
    yahoo_suffix: "",
    status: "not_supported",
    tickers_count: 0,
    reason: "Not in this version",
  },
  {
    code: "NYSE",
    name: "New York Stock Exchange",
    currency: "USD",
    timezone: "America/New_York",
    close_time: "16:00",
    close_buffer_minutes: 30,
    yahoo_suffix: "",
    status: "not_supported",
    tickers_count: 0,
    reason: "Not in this version",
  },
];

interface FeatureItem {
  id: string;
  module: string;
  title: string;
  description: string;
  isMarket?: boolean;
  marketCode?: string;
  defaultStatus: "supported" | "not_supported";
}

const FEATURE_DEFINITIONS: FeatureItem[] = [
  {
    id: "market-nse",
    module: "Module 1",
    title: "National Stock Exchange of India (NSE)",
    description: "Primary exchange coverage for 20 liquid large-cap equities with Asia/Kolkata 15:30 IST session close.",
    isMarket: true,
    marketCode: "NSE",
    defaultStatus: "supported",
  },
  {
    id: "market-bse",
    module: "Module 1",
    title: "Bombay Stock Exchange (BSE)",
    description: "Dual-listed exchange routing with fallback pricing support and Asia/Kolkata session timing.",
    isMarket: true,
    marketCode: "BSE",
    defaultStatus: "supported",
  },
  {
    id: "market-nasdaq",
    module: "Module 2",
    title: "Nasdaq Stock Market (NASDAQ)",
    description: "US equity market coverage with America/New_York session timing.",
    isMarket: true,
    marketCode: "NASDAQ",
    defaultStatus: "not_supported",
  },
  {
    id: "market-nyse",
    module: "Module 2",
    title: "New York Stock Exchange (NYSE)",
    description: "US exchange trading equities with America/New_York session timing.",
    isMarket: true,
    marketCode: "NYSE",
    defaultStatus: "not_supported",
  },
  {
    id: "multi-agent-analysis",
    module: "Core Platform",
    title: "4 Specialized Analysis Agents",
    description: "Concurrent Fundamental, Technical, News Sentiment, and Risk agents orchestrated via LangGraph.",
    defaultStatus: "supported",
  },
  {
    id: "claim-verification",
    module: "Core Platform",
    title: "Typed Claim Verification Ledger",
    description: "FACT quotes checked against source excerpts; CALCULATED figures reproduced by mathematical tools.",
    defaultStatus: "supported",
  },
  {
    id: "contradiction-matrix",
    module: "Core Platform",
    title: "Cross-Agent Contradiction Matrix",
    description: "Automated detection and reporting of signal divergence between valuation, price momentum, and news.",
    defaultStatus: "supported",
  },
  {
    id: "point-in-time-replay",
    module: "Core Platform",
    title: "Point-in-Time Historical Replay",
    description: "Re-run research as of a past historical session date with calibrated technical and financial context.",
    defaultStatus: "supported",
  },
  {
    id: "report-export",
    module: "Core Platform",
    title: "Markdown & Print-to-PDF Reports",
    description: "Auditable structured dossiers exportable to Markdown or printed directly to PDF without recommendations.",
    defaultStatus: "supported",
  },
];

const TICKER_SAMPLES = [
  { symbol: "RELIANCE", name: "Reliance Industries", price: "₹2,942.50", change: "+0.8%" },
  { symbol: "TCS", name: "Tata Consultancy Services", price: "₹3,980.50", change: "+1.2%" },
  { symbol: "HDFCBANK", name: "HDFC Bank Ltd", price: "₹1,684.20", change: "-0.3%" },
  { symbol: "BAJFINANCE", name: "Bajaj Finance Ltd", price: "₹7,140.00", change: "+2.1%" },
  { symbol: "INFY", name: "Infosys Ltd", price: "₹1,822.40", change: "+1.5%" },
  { symbol: "ICICIBANK", name: "ICICI Bank Ltd", price: "₹1,248.60", change: "+0.6%" },
  { symbol: "ITC", name: "ITC Ltd", price: "₹488.20", change: "+0.4%" },
  { symbol: "BHARTIARTL", name: "Bharti Airtel Ltd", price: "₹1,560.00", change: "+1.1%" },
];

export default function LandingPage() {
  const [markets, setMarkets] = useState<MarketItem[]>(DEFAULT_MARKETS);
  const [authProviders, setAuthProviders] = useState<AuthProvidersResponse>({
    google: false,
    email_password: true,
  });

  useEffect(() => {
    document.title = "Veritas Equity Research | Research Smarter. Verify Everything.";

    let active = true;
    api.markets()
      .then((res) => {
        if (active && res.markets && res.markets.length > 0) {
          setMarkets(res.markets);
        }
      })
      .catch(() => {});

    api.authProviders()
      .then((res) => {
        if (active) {
          setAuthProviders(res);
        }
      })
      .catch(() => {});

    return () => {
      active = false;
    };
  }, []);

  const getMarketInfo = (code?: string): MarketItem | undefined => {
    if (!code) return undefined;
    return markets.find((m) => m.code.toUpperCase() === code.toUpperCase());
  };

  const nseMarket = getMarketInfo("NSE");
  const supportedCount = nseMarket?.tickers_count ?? 20;
  const supportedMarkets = markets.filter((m) => m.status === "supported");
  const supportedMarketsLabel = supportedMarkets.length
    ? supportedMarkets.map((m) => m.code).join(", ")
    : "NSE";
  const totalSupportedTickers = supportedMarkets.length
    ? supportedMarkets.reduce((sum, m) => sum + (m.tickers_count ?? 0), 0)
    : supportedCount;

  return (
    <div className="min-h-screen bg-black text-zinc-100 antialiased selection:bg-red-600 selection:text-white">
      {/* Skip Link for Accessibility */}
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded-xl focus:bg-red-600 focus:px-4 focus:py-2.5 focus:text-sm focus:font-semibold focus:text-white focus:shadow-2xl focus:outline-none focus:ring-2 focus:ring-white"
      >
        Skip to main content
      </a>

      {/* Semantic Institutional Header */}
      <header role="banner" className="sticky top-0 z-40 border-b border-zinc-800/80 bg-black/90 backdrop-blur-xl">
        <div className="mx-auto flex h-20 max-w-7xl items-center justify-between px-4 sm:px-6 lg:px-8">
          <Link to="/" className="flex items-center gap-3.5 transition hover:opacity-90" aria-label="Veritas Home">
            <span className="flex size-11 items-center justify-center rounded-xl bg-gradient-to-br from-red-600 to-red-800 text-xl font-black text-white shadow-lg shadow-red-900/50 ring-1 ring-red-500/40" aria-hidden="true">
              V
            </span>
            <span>
              <span className="block text-xl font-black tracking-tight text-white">Veritas</span>
              <span className="block text-[10px] font-bold uppercase tracking-[0.22em] text-red-500">Equity Research</span>
            </span>
          </Link>

          {/* Navigation Links */}
          <nav aria-label="Main Navigation" className="hidden items-center gap-8 md:flex">
            <a href="#features" className="text-sm font-medium text-zinc-400 transition hover:text-white focus-ring rounded-lg px-2 py-1">
              Features
            </a>
            <a href="#how-it-works" className="text-sm font-medium text-zinc-400 transition hover:text-white focus-ring rounded-lg px-2 py-1">
              How It Works
            </a>
            <a href="#data-sources" className="text-sm font-medium text-zinc-400 transition hover:text-white focus-ring rounded-lg px-2 py-1">
              Data & Sources
            </a>
            <a href="#scope" className="text-sm font-medium text-zinc-400 transition hover:text-white focus-ring rounded-lg px-2 py-1">
              Scope
            </a>
          </nav>

          {/* Action CTAs */}
          <div className="flex items-center gap-3">
            <Link
              to="/login"
              className="focus-ring inline-flex h-10 items-center justify-center rounded-xl border border-zinc-800 bg-[#09090b] px-4 text-xs font-bold text-white shadow-sm transition hover:bg-zinc-900 hover:border-zinc-700"
            >
              Sign In
            </Link>
            <Link
              to="/register"
              className="focus-ring inline-flex h-10 items-center justify-center rounded-xl bg-gradient-to-r from-red-700 to-red-600 px-4 text-xs font-bold text-white shadow-lg shadow-red-900/40 transition hover:from-red-800 hover:to-red-700"
            >
              Create Account
            </Link>
          </div>
        </div>
      </header>

      {/* Main Content Landmark */}
      <main id="main-content">
        {/* Hero Section with Luxury Radial Glow */}
        <section
          aria-labelledby="hero-heading"
          className="relative overflow-hidden bg-black py-16 sm:py-24 border-b border-zinc-900"
          style={{
            background: "radial-gradient(ellipse 80% 50% at 50% -10%, rgba(185, 28, 28, 0.20), rgba(0, 0, 0, 0) 70%), #000000",
          }}
        >
          <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
            <div className="grid items-center gap-12 lg:grid-cols-12">
              <div className="text-center lg:col-span-7 lg:text-left">
                {/* Active Universe Status Pill */}
                <div className="inline-flex items-center gap-2 rounded-full border border-red-900/60 bg-red-950/40 px-3.5 py-1.5 text-xs font-semibold text-red-400 shadow-[0_0_20px_rgba(220,38,38,0.25)]">
                  <span className="flex size-2 rounded-full bg-emerald-400 animate-pulse" aria-hidden="true" />
                  <span>{totalSupportedTickers} Equities Supported ({supportedMarketsLabel}) · Daily Session Closes</span>
                </div>

                {/* Single H1 Tag */}
                <h1 id="hero-heading" className="mt-6 text-4xl font-black tracking-tight text-white sm:text-5xl lg:text-6xl leading-[1.08]">
                  Research Smarter.{" "}
                  <span className="bg-gradient-to-r from-red-500 via-rose-500 to-red-600 bg-clip-text text-transparent">
                    Verify Everything.
                  </span>
                </h1>

                {/* Value Statement */}
                <p className="mt-6 text-base leading-7 text-zinc-300 sm:text-lg sm:leading-8 max-w-2xl">
                  An evidence-first equity research platform across {supportedMarketsLabel} where every report line is a typed, auditable claim backed by stored source excerpts and mathematical formulas.
                </p>

                {/* Hero CTAs */}
                <div className="mt-8 flex flex-col gap-4 sm:flex-row sm:items-center">
                  <Link
                    to="/register"
                    className="focus-ring inline-flex h-12 items-center justify-center rounded-xl bg-gradient-to-r from-red-700 via-red-600 to-red-700 px-7 text-sm font-bold text-white shadow-xl shadow-red-900/50 transition hover:from-red-800 hover:to-red-600 hover:shadow-red-700/60"
                  >
                    Start Research Free
                  </Link>
                  <a
                    href="#how-it-works"
                    className="focus-ring inline-flex h-12 items-center justify-center rounded-xl border border-zinc-800 bg-[#09090b] px-6 text-sm font-bold text-white shadow-sm transition hover:bg-zinc-900 hover:border-zinc-700"
                  >
                    Explore How It Works
                  </a>
                  {authProviders.google && (
                    <Link
                      to="/login"
                      className="focus-ring inline-flex h-12 items-center justify-center gap-2.5 rounded-xl border border-zinc-800 bg-[#09090b] px-5 text-xs font-bold text-zinc-300 shadow-sm transition hover:bg-zinc-900 hover:border-zinc-700 hover:text-white"
                    >
                      <svg className="size-4" viewBox="0 0 24 24" aria-hidden="true">
                        <path fill="#4285F4" d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z" />
                        <path fill="#34A853" d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z" />
                        <path fill="#FBBC05" d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.06H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.94l2.85-2.22.81-.63z" />
                        <path fill="#EA4335" d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.06l3.66 2.84c.87-2.6 3.3-4.52 6.16-4.52z" />
                      </svg>
                      Continue with Google
                    </Link>
                  )}
                </div>

                {/* Sub-text Trust Badges */}
                <div className="mt-8 flex flex-wrap items-center gap-6 text-xs font-semibold text-zinc-400">
                  <span className="flex items-center gap-1.5">
                    <span className="text-red-500 font-bold" aria-hidden="true">✓</span> Zero unverified opinions
                  </span>
                  <span className="flex items-center gap-1.5">
                    <span className="text-red-500 font-bold" aria-hidden="true">✓</span> Typed FACT · CALC · AI claims
                  </span>
                  <span className="flex items-center gap-1.5">
                    <span className="text-red-500 font-bold" aria-hidden="true">✓</span> Rule-based contradiction detection
                  </span>
                </div>
              </div>

              {/* Interactive Dossier Terminal Card (Labelled "Example, synthetic data") */}
              <div className="lg:col-span-5">
                <div className="relative rounded-2xl border border-zinc-800 bg-[#09090b] p-6 shadow-2xl ring-1 ring-red-950/60">
                  {/* Visual Header with Terminal Controls */}
                  <div className="mb-4 flex items-center justify-between border-b border-zinc-800/80 pb-3">
                    <div className="flex items-center gap-2">
                      <div className="flex items-center gap-1.5 mr-2">
                        <span className="size-2.5 rounded-full bg-red-600/80" />
                        <span className="size-2.5 rounded-full bg-zinc-700" />
                        <span className="size-2.5 rounded-full bg-zinc-800" />
                      </div>
                      <span className="text-xs font-bold uppercase tracking-wider text-zinc-400">
                        Research Dossier Preview
                      </span>
                    </div>
                    <span className="inline-flex items-center rounded-md border border-red-900/50 bg-red-950/40 px-2.5 py-0.5 text-[10px] font-bold text-red-400">
                      Example, synthetic data
                    </span>
                  </div>

                  {/* Stock Header Tile */}
                  <div className="rounded-xl bg-[#121215] border border-zinc-800/80 p-4">
                    <div className="flex items-start justify-between">
                      <div>
                        <h2 className="text-base font-bold text-white">Tata Consultancy Services</h2>
                        <p className="text-xs font-medium text-zinc-400">TCS · NSE · Technology</p>
                      </div>
                      <div className="text-right">
                        <span className="text-base font-black text-white">₹3,980.50</span>
                        <p className="text-xs font-bold text-emerald-400">+1.2% (1D)</p>
                      </div>
                    </div>
                    <p className="mt-2 text-[10px] text-zinc-500">
                      As of last completed session close (2026-11-05 15:30 IST)
                    </p>
                  </div>

                  {/* Agent Signal Alignment Row */}
                  <div className="mt-4">
                    <p className="text-[11px] font-bold uppercase tracking-wider text-zinc-400">
                      Agent Signal Alignment (3 Aligned)
                    </p>
                    <div className="mt-2 grid grid-cols-4 gap-2 text-center text-xs">
                      <div className="rounded-lg border border-zinc-800 bg-[#0c0c0e] p-2">
                        <span className="block text-[10px] text-zinc-400">Fundamental</span>
                        <span className="font-bold text-emerald-400">Bullish</span>
                      </div>
                      <div className="rounded-lg border border-zinc-800 bg-[#0c0c0e] p-2">
                        <span className="block text-[10px] text-zinc-400">Technical</span>
                        <span className="font-bold text-zinc-300">Neutral</span>
                      </div>
                      <div className="rounded-lg border border-zinc-800 bg-[#0c0c0e] p-2">
                        <span className="block text-[10px] text-zinc-400">Sentiment</span>
                        <span className="font-bold text-emerald-400">Bullish</span>
                      </div>
                      <div className="rounded-lg border border-zinc-800 bg-[#0c0c0e] p-2">
                        <span className="block text-[10px] text-zinc-400">Risk Level</span>
                        <span className="font-bold text-amber-400">Moderate</span>
                      </div>
                    </div>
                  </div>

                  {/* Typed Claims Ledger Sample */}
                  <div className="mt-4 space-y-2">
                    <p className="text-[11px] font-bold uppercase tracking-wider text-zinc-400">
                      Typed Evidence Ledger
                    </p>
                    <div className="rounded-lg border border-zinc-800 bg-[#0c0c0e] p-2.5 text-xs">
                      <div className="flex items-center gap-1.5">
                        <span className="rounded bg-zinc-800 border border-zinc-700 px-1.5 py-0.5 text-[10px] font-black text-white">FACT</span>
                        <span className="font-semibold text-zinc-300">Source Verified Excerpt</span>
                      </div>
                      <p className="mt-1 text-zinc-400 italic">
                        &quot;Consolidated net profit rose 5.0% YoY to ₹11,909 Cr for the quarter.&quot;
                      </p>
                    </div>

                    <div className="rounded-lg border border-zinc-800 bg-[#0c0c0e] p-2.5 text-xs">
                      <div className="flex items-center gap-1.5">
                        <span className="rounded bg-emerald-950/60 border border-emerald-800/60 px-1.5 py-0.5 text-[10px] font-bold text-emerald-400">CALC</span>
                        <span className="font-semibold text-zinc-300">Mathematical Tool Re-run</span>
                      </div>
                      <p className="mt-1 text-zinc-400">
                        RSI (14-day): 54.2 · Annualised Volatility: 18.4% · Max Drawdown: -8.2%
                      </p>
                    </div>

                    <div className="rounded-lg border border-red-950/60 bg-red-950/20 p-2.5 text-xs">
                      <div className="flex items-center gap-1.5">
                        <span className="rounded bg-red-900/60 border border-red-800/80 px-1.5 py-0.5 text-[10px] font-bold text-red-300">CONTRADICTION</span>
                        <span className="font-semibold text-red-300">Signal Divergence Detected</span>
                      </div>
                      <p className="mt-1 text-red-400/90">
                        Fundamental Bullish (revenue growth +5.0%) vs Technical Neutral (price below SMA 50).
                      </p>
                    </div>
                  </div>
                </div>
              </div>
            </div>

            {/* Live 20 NSE Large-Caps Ticker Ribbon */}
            <div className="mt-14 border-t border-zinc-900 pt-6">
              <p className="text-[10px] font-bold uppercase tracking-[0.2em] text-zinc-500 mb-3 text-center sm:text-left">
                Tracked NSE 20 Large Caps · Asia/Kolkata 15:30 IST Session Closes
              </p>
              <div className="grid grid-cols-2 gap-2 sm:grid-cols-4 lg:grid-cols-8">
                {TICKER_SAMPLES.map((item) => (
                  <div
                    key={item.symbol}
                    className="flex flex-col rounded-xl border border-zinc-800/80 bg-[#09090b] p-2.5 transition hover:border-red-600/50 hover:shadow-[0_0_15px_rgba(220,38,38,0.2)]"
                  >
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-black text-white">{item.symbol}</span>
                      <span className={`text-[10px] font-bold ${item.change.startsWith("+") ? "text-emerald-400" : "text-rose-400"}`}>
                        {item.change}
                      </span>
                    </div>
                    <span className="mt-1 text-xs font-medium text-zinc-400">{item.price}</span>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </section>

        {/* Features Section */}
        <section id="features" aria-labelledby="features-heading" className="border-t border-zinc-900 bg-[#050505] py-20 sm:py-28">
          <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
            <div className="text-center">
              <p className="text-xs font-bold uppercase tracking-[0.2em] text-red-500">Comprehensive Capability Matrix</p>
              <h2 id="features-heading" className="mt-3 text-3xl font-black tracking-tight text-white sm:text-4xl">
                Modules 1, 2 & Core Platform Capabilities
              </h2>
              <p className="mx-auto mt-4 max-w-2xl text-base text-zinc-400">
                Every feature status dynamically follows the API registry. Transparent, tested, and evidence-grounded.
              </p>
            </div>

            <div className="mt-14 grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
              {FEATURE_DEFINITIONS.map((feature) => {
                let isSupported = feature.defaultStatus === "supported";
                let badgeText = "Supported";

                if (feature.isMarket && feature.marketCode) {
                  const m = getMarketInfo(feature.marketCode);
                  if (m) {
                    isSupported = m.status === "supported";
                    badgeText = isSupported ? `Supported (${m.tickers_count} Equities)` : (m.reason || "Not in this version");
                  }
                }

                return (
                  <div
                    key={feature.id}
                    className="flex flex-col justify-between rounded-2xl border border-zinc-800 bg-[#09090b] p-6 shadow-sm transition hover:border-red-600/50 hover:shadow-[0_0_25px_rgba(220,38,38,0.15)]"
                  >
                    <div>
                      <div className="flex items-center justify-between">
                        <span className="text-[11px] font-bold uppercase tracking-wider text-zinc-500">
                          {feature.module}
                        </span>
                        <span
                          className={`inline-flex items-center rounded-md px-2.5 py-0.5 text-xs font-semibold ${
                            isSupported
                              ? "bg-red-950/40 text-red-400 border border-red-900/50"
                              : "bg-zinc-900 text-zinc-500 border border-zinc-800"
                          }`}
                        >
                          {badgeText}
                        </span>
                      </div>
                      <h3 className="mt-4 text-base font-bold text-white">{feature.title}</h3>
                      <p className="mt-2 text-sm leading-6 text-zinc-400">{feature.description}</p>
                    </div>
                    <div className="mt-5 border-t border-zinc-800/80 pt-3">
                      <span className="text-xs font-medium text-zinc-500">
                        {isSupported ? "✓ Available in current build" : "Planned in future roadmap"}
                      </span>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        </section>

        {/* How It Works Section */}
        <section id="how-it-works" aria-labelledby="how-it-works-heading" className="border-t border-zinc-900 bg-black py-20 sm:py-28">
          <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
            <div className="text-center">
              <p className="text-xs font-bold uppercase tracking-[0.2em] text-red-500">Multi-Agent Architecture</p>
              <h2 id="how-it-works-heading" className="mt-3 text-3xl font-black tracking-tight text-white sm:text-4xl">
                How Veritas Generates Auditable Research
              </h2>
              <p className="mx-auto mt-4 max-w-2xl text-base text-zinc-400">
                A deterministic, bounded 5-stage pipeline orchestrated by LangGraph with parallel worker nodes.
              </p>
            </div>

            <div className="mt-14 grid gap-6 md:grid-cols-5">
              {/* Step 1 */}
              <div className="relative rounded-2xl border border-zinc-800 bg-[#09090b] p-6 shadow-sm transition hover:border-red-600/50 hover:shadow-[0_0_20px_rgba(220,38,38,0.2)]">
                <span className="flex size-9 items-center justify-center rounded-xl bg-gradient-to-br from-red-600 to-red-800 text-sm font-black text-white shadow-md shadow-red-900/40">
                  1
                </span>
                <h3 className="mt-4 text-base font-bold text-white">Plan & Cache</h3>
                <p className="mt-2 text-xs leading-5 text-zinc-400">
                  Validates ticker, enforces universe scope, and warms the market data snapshot cache.
                </p>
              </div>

              {/* Step 2 */}
              <div className="relative rounded-2xl border border-zinc-800 bg-[#09090b] p-6 shadow-sm transition hover:border-red-600/50 hover:shadow-[0_0_20px_rgba(220,38,38,0.2)]">
                <span className="flex size-9 items-center justify-center rounded-xl bg-gradient-to-br from-red-600 to-red-800 text-sm font-black text-white shadow-md shadow-red-900/40">
                  2
                </span>
                <h3 className="mt-4 text-base font-bold text-white">Parallel Agents</h3>
                <p className="mt-2 text-xs leading-5 text-zinc-400">
                  Fundamental, Technical, and News agents run concurrently with bounded provider retries.
                </p>
              </div>

              {/* Step 3 */}
              <div className="relative rounded-2xl border border-zinc-800 bg-[#09090b] p-6 shadow-sm transition hover:border-red-600/50 hover:shadow-[0_0_20px_rgba(220,38,38,0.2)]">
                <span className="flex size-9 items-center justify-center rounded-xl bg-gradient-to-br from-red-600 to-red-800 text-sm font-black text-white shadow-md shadow-red-900/40">
                  3
                </span>
                <h3 className="mt-4 text-base font-bold text-white">Risk & Contradictions</h3>
                <p className="mt-2 text-xs leading-5 text-zinc-400">
                  Computes volatility and maximum drawdown, then executes the rule-based contradiction matrix.
                </p>
              </div>

              {/* Step 4 */}
              <div className="relative rounded-2xl border border-zinc-800 bg-[#09090b] p-6 shadow-sm transition hover:border-red-600/50 hover:shadow-[0_0_20px_rgba(220,38,38,0.2)]">
                <span className="flex size-9 items-center justify-center rounded-xl bg-gradient-to-br from-red-600 to-red-800 text-sm font-black text-white shadow-md shadow-red-900/40">
                  4
                </span>
                <h3 className="mt-4 text-base font-bold text-white">Claim Verification</h3>
                <p className="mt-2 text-xs leading-5 text-zinc-400">
                  FACT quotes verified against stored document text; CALCULATED metrics verified against tool logic.
                </p>
              </div>

              {/* Step 5 */}
              <div className="relative rounded-2xl border border-zinc-800 bg-[#09090b] p-6 shadow-sm transition hover:border-red-600/50 hover:shadow-[0_0_20px_rgba(220,38,38,0.2)]">
                <span className="flex size-9 items-center justify-center rounded-xl bg-gradient-to-br from-red-600 to-red-800 text-sm font-black text-white shadow-md shadow-red-900/40">
                  5
                </span>
                <h3 className="mt-4 text-base font-bold text-white">Dossier Assembly</h3>
                <p className="mt-2 text-xs leading-5 text-zinc-400">
                  Assembles the verified report with source links, signals, and exportable Markdown and PDF views.
                </p>
              </div>
            </div>
          </div>
        </section>

        {/* Data & Sources Section */}
        <section id="data-sources" aria-labelledby="data-sources-heading" className="border-t border-zinc-900 bg-[#050505] py-20 sm:py-28">
          <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
            <div className="grid items-center gap-12 lg:grid-cols-2">
              <div>
                <p className="text-xs font-bold uppercase tracking-[0.2em] text-red-500">Honest Disclosure</p>
                <h2 id="data-sources-heading" className="mt-3 text-3xl font-black tracking-tight text-white sm:text-4xl">
                  Data Providers & Session Timing
                </h2>
                <p className="mt-4 text-base leading-7 text-zinc-400">
                  Veritas is fully transparent about data sources and limitations. All market prices represent daily session data as of the last completed trading session.
                </p>

                <div className="mt-8 space-y-4">
                  <div className="rounded-xl border border-zinc-800 bg-[#09090b] p-4 transition hover:border-zinc-700">
                    <h3 className="text-sm font-bold text-white">Daily Market Data</h3>
                    <p className="mt-1 text-xs leading-5 text-zinc-400">
                      Sourced via unofficial Yahoo Finance library. Completed session bars only; mid-session unfinished bars before 16:00 IST are dropped to maintain statistical integrity.
                    </p>
                  </div>

                  <div className="rounded-xl border border-zinc-800 bg-[#09090b] p-4 transition hover:border-zinc-700">
                    <h3 className="text-sm font-bold text-white">News & Headlines</h3>
                    <p className="mt-1 text-xs leading-5 text-zinc-400">
                      Google News RSS headlines. Filtered post-fetch to exclude generic quote pages, chart index pages, and auto-generated price commentary from sentiment scoring.
                    </p>
                  </div>

                  <div className="rounded-xl border border-zinc-800 bg-[#09090b] p-4 transition hover:border-zinc-700">
                    <h3 className="text-sm font-bold text-white">Auditability & Timestamps</h3>
                    <p className="mt-1 text-xs leading-5 text-zinc-400">
                      Every dataset links directly to historical provider URLs with as-of dates and retrieval timestamps in Asia/Kolkata (IST).
                    </p>
                  </div>
                </div>
              </div>

              <div className="rounded-2xl border border-zinc-800 bg-[#09090b] p-8 text-white shadow-xl ring-1 ring-red-950/40">
                <h3 className="text-lg font-bold text-white">System Limitations & Boundaries</h3>
                <p className="mt-2 text-xs leading-5 text-zinc-400">
                  Clear boundaries documented in line with our academic research guidelines:
                </p>
                <ul className="mt-6 space-y-3.5 text-xs text-zinc-300">
                  <li className="flex items-start gap-2.5">
                    <span className="font-bold text-red-500">•</span>
                    <span><strong>Not Official Filings:</strong> Financial data is sourced from unofficial feeds and not directly from regulatory exchange-filed statements.</span>
                  </li>
                  <li className="flex items-start gap-2.5">
                    <span className="font-bold text-red-500">•</span>
                    <span><strong>Banking & NBFC Sector Metrics:</strong> Operating income and debt-to-equity ratios are excluded for financial institutions due to differing capital structures.</span>
                  </li>
                  <li className="flex items-start gap-2.5">
                    <span className="font-bold text-red-500">•</span>
                    <span><strong>Historical Replay Scope:</strong> Point-in-time replay reproduces historical technical indicators; news feeds are not stored historically.</span>
                  </li>
                  <li className="flex items-start gap-2.5">
                    <span className="font-bold text-red-500">•</span>
                    <span><strong>Data Provider Fallbacks:</strong> Single background worker with rate-limited quotas (3 active tasks, 30 tasks per day per account).</span>
                  </li>
                </ul>
              </div>
            </div>
          </div>
        </section>

        {/* Scope & Not Investment Advice Section */}
        <section id="scope" aria-labelledby="scope-heading" className="border-t border-zinc-900 bg-black py-20 sm:py-28">
          <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
            <div className="text-center">
              <p className="text-xs font-bold uppercase tracking-[0.2em] text-red-500">Universe & Compliance</p>
              <h2 id="scope-heading" className="mt-3 text-3xl font-black tracking-tight text-white sm:text-4xl">
                Supported Scope & Compliance Notice
              </h2>
              <p className="mx-auto mt-4 max-w-2xl text-base text-zinc-400">
                Veritas operates over validated equity universes across {supportedMarketsLabel} ({totalSupportedTickers} total listings), including the {supportedCount} primary NSE large-cap equities below.
              </p>
            </div>

            {/* Scope Pill List */}
            <div className="mt-10 flex flex-wrap justify-center gap-2.5">
              {[
                "RELIANCE", "TCS", "HDFCBANK", "INFY", "ICICIBANK", "HINDUNILVR",
                "ITC", "SBIN", "BHARTIARTL", "KOTAKBANK", "LT", "AXISBANK",
                "ASIANPAINT", "MARUTI", "SUNPHARMA", "TITAN", "BAJFINANCE",
                "NESTLEIND", "WIPRO", "ULTRACEMCO"
              ].map((ticker) => (
                <span
                  key={ticker}
                  className="rounded-lg border border-zinc-800 bg-[#09090b] px-3.5 py-1.5 text-xs font-bold text-white shadow-sm transition hover:border-red-600/50 hover:shadow-[0_0_15px_rgba(220,38,38,0.25)]"
                >
                  {ticker}
                </span>
              ))}
            </div>

            {/* Not Investment Advice Box with Executive Crimson Ring */}
            <div className="mt-14 rounded-2xl border border-red-900/60 bg-[#09090b] p-8 text-center sm:p-10 shadow-2xl ring-1 ring-red-950/60">
              <div className="mx-auto flex size-12 items-center justify-center rounded-full bg-red-950/60 border border-red-900/60 text-red-400" aria-hidden="true">
                ℹ
              </div>
              <h3 className="mt-4 text-base font-bold text-white">
                Important Notice: Not Investment Advice
              </h3>
              <p className="mx-auto mt-3 max-w-3xl text-sm leading-6 text-zinc-400">
                Veritas Equity Research is an academic and research platform designed to evaluate evidence verification and multi-agent coordination in equity analysis. It does not provide financial advice, personalized recommendations, or buy/sell/hold ratings. All insights are rule-based and derived deterministically from historical data.
              </p>
            </div>
          </div>
        </section>
      </main>

      {/* Semantic Institutional Footer */}
      <footer role="contentinfo" className="border-t border-zinc-900 bg-black text-zinc-500 py-12">
        <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
          <div className="flex flex-col items-center justify-between gap-6 sm:flex-row">
            <div className="flex items-center gap-3">
              <span className="flex size-9 items-center justify-center rounded-xl bg-gradient-to-br from-red-600 to-red-800 text-base font-black text-white shadow-md shadow-red-900/40">
                V
              </span>
              <span className="text-base font-black text-white tracking-tight">Veritas Equity Research</span>
            </div>

            <div className="flex flex-wrap items-center gap-6 text-xs font-semibold">
              <a href="#features" className="hover:text-white transition">Features</a>
              <a href="#how-it-works" className="hover:text-white transition">How It Works</a>
              <a href="#data-sources" className="hover:text-white transition">Data & Sources</a>
              <a href="#scope" className="hover:text-white transition">Scope</a>
              <Link to="/login" className="hover:text-white transition">Sign In</Link>
              <Link to="/register" className="hover:text-white transition">Register</Link>
            </div>
          </div>

          <div className="mt-8 border-t border-zinc-900 pt-8 text-center text-xs text-zinc-500">
            <p>
              Built with FastAPI, LangGraph, React, TypeScript, and PostgreSQL. Strict claim verification with stored source citations.
            </p>
            <p className="mt-1">
              Daily market data as of the last completed session. Unofficial Yahoo Finance and Google News data.
            </p>
          </div>
        </div>
      </footer>
    </div>
  );
}
