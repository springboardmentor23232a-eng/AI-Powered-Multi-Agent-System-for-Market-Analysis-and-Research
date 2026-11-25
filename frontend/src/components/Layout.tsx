import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { api } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import { getUserInitials } from "../auth/navigation";
import type { SearchHit } from "../api/types";
import { useTheme } from "../theme/ThemeContext";
import Icon from "./Icon";

const navigation = [
  { label: "Dashboard", to: "/", icon: "home", end: true },
  { label: "Research Hub", to: "/research", icon: "search", end: false },
  { label: "Watchlist", to: "/watchlist", icon: "watchlist", end: false },
  { label: "History", to: "/history", icon: "history", end: false },
  { label: "Preferences", to: "/preferences", icon: "settings", end: false },
] as const;

export default function Layout({ children }: { children?: ReactNode } = {}) {
  const { profile, profileError, signOut } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const navigate = useNavigate();
  const location = useLocation();
  const [menuOpen, setMenuOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [hits, setHits] = useState<SearchHit[]>([]);
  const [searchError, setSearchError] = useState<string | null>(null);
  const initials = getUserInitials(profile?.full_name, profile?.email);

  useEffect(() => {
    if (!query.trim()) {
      setHits([]);
      setSearchError(null);
      return;
    }
    let active = true;
    const timer = window.setTimeout(() => {
      api.search(query.trim(), "ALL")
        .then((result) => {
          if (active) {
            setHits(result.results);
            setSearchError(null);
          }
        })
        .catch(() => {
          if (active) {
            setHits([]);
            setSearchError("Company search is temporarily unavailable.");
          }
        });
    }, 250);
    return () => {
      active = false;
      window.clearTimeout(timer);
    };
  }, [query]);

  useEffect(() => {
    setMenuOpen(false);
    setQuery("");
  }, [location.pathname]);

  function chooseCompany(hit: SearchHit) {
    navigate(`/stocks/${encodeURIComponent(hit.ticker)}?market=${encodeURIComponent(hit.market || "NSE")}`);
    setQuery("");
    setHits([]);
    setMenuOpen(false);
  }

  function submitSearch(event: FormEvent) {
    event.preventDefault();
    if (hits[0]) chooseCompany(hits[0]);
  }

  const navLinks = (
    <div className="space-y-1">
      {navigation.map((item) => (
        <NavLink
          key={item.to}
          to={item.to}
          end={item.end}
          onClick={() => setMenuOpen(false)}
          className={({ isActive }) => `shell-nav-link ${isActive ? "shell-nav-link-active" : ""}`}
        >
          <span className="flex size-5 shrink-0 items-center justify-center">
            <Icon name={item.icon} size={18} />
          </span>
          <span className="truncate">{item.label}</span>
        </NavLink>
      ))}
      <div className="pt-2">
        <button
          type="button"
          onClick={signOut}
          className="shell-nav-link w-full text-left text-zinc-400 hover:text-rose-400"
        >
          <span className="flex size-5 shrink-0 items-center justify-center">
            <Icon name="logout" size={18} />
          </span>
          <span className="truncate">Logout</span>
        </button>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen bg-[#08090B] text-[#F5F5F6]">
      {/* Desktop Sidebar (Linear-styled) */}
      <aside className="shell-sidebar fixed inset-y-0 left-0 z-30 hidden w-64 flex-col bg-[#111318] border-r border-[#282D36] px-4 py-6 lg:flex">
        {/* Brand identity */}
        <Link to="/" className="mb-8 flex items-center gap-3 px-2 text-white transition hover:opacity-95" aria-label="Veritas Home">
          <span
            className="flex size-9 items-center justify-center rounded-lg bg-[#E50914] text-base font-black text-white shadow-md shadow-red-950/50"
            aria-hidden="true"
          >
            V
          </span>
          <span>
            <span className="block text-base font-black tracking-tight text-white">Veritas</span>
            <span className="block text-[10px] font-bold uppercase tracking-[0.2em] text-[#E50914]">
              Equity Research
            </span>
          </span>
        </Link>

        {/* Sidebar Nav */}
        <nav aria-label="Main navigation" className="flex-1">
          {navLinks}
        </nav>

        {/* Session context footer */}
        <div className="mt-auto rounded-xl border border-[#282D36] bg-[#171A20] p-3 text-[11px] leading-relaxed text-zinc-400">
          <div className="flex items-center gap-1.5 font-semibold text-zinc-300">
            <span className="size-1.5 rounded-full bg-emerald-400" aria-hidden="true" />
            <span>NSE / BSE Session Data</span>
          </div>
          <p className="mt-1 text-[10px] text-zinc-500">
            As of last completed session close (15:30 IST).
          </p>
        </div>
      </aside>

      {/* Main Content Area */}
      <div className="min-h-screen lg:pl-64 flex flex-col">
        {/* Top Header */}
        <header className="shell-header sticky top-0 z-20 border-b border-[#282D36] bg-[#111318]/95 backdrop-blur-md">
          <div className="flex h-16 items-center justify-between gap-3 px-4 sm:px-6">
            {/* Mobile menu toggle & brand */}
            <div className="flex items-center gap-3 lg:hidden">
              <button
                type="button"
                onClick={() => setMenuOpen((open) => !open)}
                aria-expanded={menuOpen}
                aria-controls="mobile-navigation"
                aria-label={menuOpen ? "Close navigation menu" : "Open navigation menu"}
                className="focus-ring inline-flex size-10 items-center justify-center rounded-lg border border-[#282D36] bg-[#171A20] text-zinc-200"
              >
                <Icon name={menuOpen ? "close" : "menu"} size={20} />
              </button>
              <Link to="/" className="flex items-center gap-2 text-white font-black tracking-tight text-lg">
                <span className="flex size-7 items-center justify-center rounded-md bg-[#E50914] text-xs font-black">
                  V
                </span>
                <span>Veritas</span>
              </Link>
            </div>

            {/* Global Company Search Form */}
            <form onSubmit={submitSearch} role="search" className="relative flex-1 max-w-xl mx-auto">
              <label className="sr-only" htmlFor="global-company-search">
                Search for a company
              </label>
              <span className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-zinc-400">
                <Icon name="search" size={16} />
              </span>
              <input
                id="global-company-search"
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                placeholder="Search by name or ticker (e.g. TCS, INFY, BAJFINANCE)..."
                autoComplete="off"
                className="w-full rounded-xl border border-[#282D36] bg-[#171A20] py-2 pl-10 pr-4 text-xs sm:text-sm text-[#F5F5F6] placeholder:text-zinc-500 focus:border-[#E50914] focus:bg-[#111318] focus:outline-none transition"
              />
              {(hits.length > 0 || searchError) && (
                <div className="absolute left-0 right-0 top-full z-40 mt-1.5 max-h-80 overflow-y-auto rounded-xl border border-[#282D36] bg-[#171A20] p-1 shadow-2xl">
                  {searchError && (
                    <p role="status" className="p-3 text-xs text-zinc-400">
                      {searchError}
                    </p>
                  )}
                  {hits.map((hit) => (
                    <button
                      key={hit.ticker}
                      type="button"
                      onClick={() => chooseCompany(hit)}
                      className="flex w-full items-center justify-between rounded-lg px-3.5 py-2.5 text-left text-xs sm:text-sm hover:bg-[#1C2028] transition"
                    >
                      <span className="font-semibold text-white truncate max-w-[240px] sm:max-w-xs">
                        {hit.name}
                      </span>
                      <span className="ml-2 shrink-0 rounded bg-[#111318] px-2 py-0.5 text-[11px] font-bold text-[#E50914] border border-[#282D36]">
                        {hit.ticker} · {hit.market}
                      </span>
                    </button>
                  ))}
                </div>
              )}
            </form>

            {/* Theme Toggle & User Account */}
            <div className="flex shrink-0 items-center gap-3">
              <button
                type="button"
                onClick={toggleTheme}
                aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} mode`}
                title={`Switch to ${theme === "dark" ? "light" : "dark"} mode`}
                className="inline-flex items-center gap-1.5 rounded-xl border border-[#282D36] bg-[#171A20] px-3 py-1.5 text-xs font-semibold text-zinc-300 hover:border-zinc-500 hover:text-white transition"
              >
                {theme === "dark" ? (
                  <svg className="size-3.5 text-amber-400" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                    <circle cx="12" cy="12" r="4" />
                    <path d="M12 2v2m0 16v2M4.93 4.93l1.41 1.41m11.32 11.32 1.41 1.41M2 12h2m16 0h2M4.93 19.07l1.41-1.41m11.32-11.32 1.41-1.41" />
                  </svg>
                ) : (
                  <svg className="size-3.5 text-slate-600" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                    <path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z" />
                  </svg>
                )}
                <span className="hidden sm:inline">{theme === "dark" ? "Light" : "Dark"}</span>
              </button>
              <span className="hidden max-w-36 truncate text-xs font-semibold text-zinc-300 md:inline">
                {profile?.full_name || profile?.email?.split("@")[0] || ""}
              </span>
              <span
                aria-label={`Signed in as ${profile?.full_name || profile?.email || "user"}`}
                title={profileError || undefined}
                className="flex size-9 items-center justify-center rounded-full bg-[#1C2028] text-xs font-bold text-white border border-[#282D36] shadow-sm"
              >
                {initials}
              </span>
            </div>
          </div>

          {/* Mobile Navigation Drawer */}
          <nav
            id="mobile-navigation"
            aria-label="Mobile navigation"
            className={`${menuOpen ? "block" : "hidden"} border-t border-[#282D36] bg-[#111318] px-4 py-4 lg:hidden shadow-2xl`}
          >
            {navLinks}
          </nav>
        </header>

        {profileError && (
          <div role="status" className="border-b border-amber-900/50 bg-amber-950/20 px-4 py-2 text-xs text-amber-400 sm:px-6 lg:px-8">
            {profileError}.
          </div>
        )}

        {/* Main Content Container with Standardized Width */}
        <main className="flex-1 mx-auto w-full max-w-[1440px] px-4 py-6 sm:px-6 lg:px-8">
          {children ?? <Outlet />}
        </main>
      </div>
    </div>
  );
}
