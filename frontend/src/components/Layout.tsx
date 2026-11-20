import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { api } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import { getUserInitials } from "../auth/navigation";
import type { SearchHit } from "../api/types";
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
      api.search(query.trim()).then((result) => {
        if (active) {
          setHits(result.results);
          setSearchError(null);
        }
      }).catch(() => {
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
    navigate(`/stocks/${encodeURIComponent(hit.ticker)}`);
    setQuery("");
    setHits([]);
  }

  function submitSearch(event: FormEvent) {
    event.preventDefault();
    if (hits[0]) chooseCompany(hits[0]);
  }

  const navItems = (
    <>
      {navigation.map((item) => (
        <NavLink
          key={item.to}
          to={item.to}
          end={item.end}
          onClick={() => setMenuOpen(false)}
          className={({ isActive }) => `shell-nav-link ${isActive ? "shell-nav-link-active" : ""}`}
        >
          <span className="flex w-6 justify-center"><Icon name={item.icon} /></span>
          <span>{item.label}</span>
        </NavLink>
      ))}
      <button onClick={signOut} className="shell-nav-link mt-2 w-full text-left">
        <span className="flex w-6 justify-center"><Icon name="logout" /></span>
        <span>Logout</span>
      </button>
    </>
  );

  return (
    <div className="min-h-screen bg-bg text-slate-800">
      <aside className="shell-sidebar fixed inset-y-0 left-0 z-30 hidden w-64 flex-col px-4 py-6 lg:flex">
        <Link to="/" className="mb-10 flex items-center gap-3 px-2 text-white">
          <span className="flex size-10 items-center justify-center rounded-xl bg-[#ff0000] text-xl font-black text-white shadow-md shadow-red-950/60" aria-hidden="true">V</span>
          <span><span className="block text-lg font-black tracking-tight text-white">Veritas</span><span className="block text-xs font-semibold uppercase tracking-wider text-zinc-400">Equity Research</span></span>
        </Link>
        <nav aria-label="Main navigation" className="space-y-2">{navItems}</nav>
        <div className="mt-auto rounded-xl border border-white/10 bg-zinc-950 p-3 text-xs leading-5 text-zinc-400">
          Daily market data, as of the last completed session.
        </div>
      </aside>

      <div className="min-h-screen lg:pl-64">
        <header className="shell-header sticky top-0 z-20 border-b border-zinc-200 bg-white/95 backdrop-blur">
          <div className="flex min-h-16 items-center gap-3 px-4 py-3 sm:px-6">
            <button
              type="button"
              onClick={() => setMenuOpen((open) => !open)}
              aria-expanded={menuOpen}
              aria-controls="mobile-navigation"
              aria-label={menuOpen ? "Close navigation menu" : "Open navigation menu"}
              className="focus-ring inline-flex size-10 items-center justify-center rounded-lg border border-zinc-300 text-black lg:hidden"
            >
              <Icon name={menuOpen ? "close" : "menu"} />
            </button>
            <Link to="/" className="shrink-0 text-lg font-black tracking-tight text-black lg:hidden">Veritas</Link>
            <form onSubmit={submitSearch} role="search" className="relative mx-auto w-full max-w-xl">
              <label className="sr-only" htmlFor="global-company-search">Search for a company</label>
              <span className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-zinc-400"><Icon name="search" size={18} /></span>
              <input
                id="global-company-search"
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                placeholder="Search for a company (e.g. TCS, INFY)..."
                autoComplete="off"
                className="focus-ring w-full rounded-xl border border-zinc-300 bg-zinc-50 py-2.5 pl-10 pr-3 text-sm text-black placeholder:text-zinc-400 focus:border-[#ff0000] focus:bg-white transition"
              />
              {(hits.length > 0 || searchError) && (
                <div className="absolute left-0 right-0 top-full z-40 mt-2 overflow-hidden rounded-xl border border-zinc-200 bg-white shadow-xl">
                  {searchError && <p role="status" className="px-4 py-3 text-sm text-zinc-600">{searchError}</p>}
                  {hits.map((hit) => (
                    <button key={hit.ticker} type="button" onClick={() => chooseCompany(hit)} className="block w-full px-4 py-3 text-left text-sm hover:bg-zinc-50 focus-visible:bg-zinc-50 border-b border-zinc-100 last:border-0">
                      <span className="font-bold text-black">{hit.name}</span>
                      <span className="ml-2 text-xs font-semibold text-[#ff0000]">{hit.ticker} · {hit.market}</span>
                    </button>
                  ))}
                </div>
              )}
            </form>
            <div className="flex shrink-0 items-center gap-2">
              <span className="hidden max-w-36 truncate text-sm font-semibold text-black sm:inline">
                {profile?.full_name || profile?.email?.split("@")[0] || ""}
              </span>
              <span aria-label={`Signed in as ${profile?.full_name || profile?.email || "user"}`} title={profileError || undefined} className="flex size-10 items-center justify-center rounded-full bg-black text-sm font-bold text-white border border-white/20">
                {initials}
              </span>
            </div>
          </div>
          <nav id="mobile-navigation" aria-label="Main navigation" className={`${menuOpen ? "block" : "hidden"} border-t border-zinc-800 bg-black px-4 py-3 lg:hidden`}>
            <div className="space-y-1">{navItems}</div>
          </nav>
        </header>
        {profileError && (
          <p role="status" className="border-b border-caution/20 bg-caution-bg px-4 py-2 text-sm text-caution sm:px-6 lg:px-8">
            {profileError}.
          </p>
        )}
        <main className="mx-auto w-full max-w-[1440px] px-4 py-6 sm:px-6 lg:px-8">
          {children ?? <Outlet />}
        </main>
      </div>
    </div>
  );
}
