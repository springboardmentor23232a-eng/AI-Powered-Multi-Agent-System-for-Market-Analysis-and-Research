import { useEffect, useState } from "react";
import ThemeToggle from "./ThemeToggle.jsx";

// Normal trading hours only (holidays are NOT considered) - shown with that caveat.
const SESSIONS = {
  NSE: { tz: "Asia/Kolkata", open: [9, 15], close: [15, 30], label: "IST" }, BSE: { tz: "Asia/Kolkata", open: [9, 15], close: [15, 30], label: "IST" },
  NASDAQ: { tz: "America/New_York", open: [9, 30], close: [16, 0], label: "ET" }, NYSE: { tz: "America/New_York", open: [9, 30], close: [16, 0], label: "ET" },
};

function sessionState(market, now) {
  const s = SESSIONS[market] || SESSIONS.NSE;
  const parts = Object.fromEntries(new Intl.DateTimeFormat("en-GB", { timeZone: s.tz, weekday: "short", hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false }).formatToParts(now).map((p) => [p.type, p.value]));
  const mins = Number(parts.hour) * 60 + Number(parts.minute);
  const weekday = !["Sat", "Sun"].includes(parts.weekday);
  const open = weekday && mins >= s.open[0] * 60 + s.open[1] && mins < s.close[0] * 60 + s.close[1];
  const hh = (a) => `${String(a[0]).padStart(2, "0")}:${String(a[1]).padStart(2, "0")}`;
  return { open, clock: `${parts.weekday} ${parts.hour}:${parts.minute}:${parts.second} ${s.label}`, hours: `${hh(s.open)}–${hh(s.close)} ${s.label}, Mon–Fri` };
}

export default function SiteHeader({ user, market, onLogout }) {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => { const t = setInterval(() => setNow(new Date()), 1000); return () => clearInterval(t); }, []);
  const st = sessionState(market, now);
  const links = [["#explorer", "Stock explorer"], ["#research", "Research"], ["#watchlist", "Watchlist"], ["#history", "History & reports"]];
  return (
    <>
      <div className="site-top">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-x-4 gap-y-1 px-4 py-1.5">
          <div className="flex flex-wrap items-center gap-x-3">
            <span className="flex items-center gap-1.5" title={`Normal session hours ${st.hours}. Exchange holidays are not considered.`}>
              <span className="market-dot" style={{ background: st.open ? "#4ade80" : "#ff8b82" }} />
              {market} session hours: <b>{st.open ? "in session" : "closed"}</b>
            </span>
            <span className="tabular-nums opacity-80" aria-label="Current time">{st.clock}</span>
          </div>
          <div className="flex items-center gap-3">
            <span className="hidden opacity-80 md:inline">Internship study project · independent of, and not affiliated with, any exchange</span>
            <ThemeToggle className="!h-7 !w-7" />
          </div>
        </div>
      </div>
      <header className="site-nav relative z-10">
        <div className="mx-auto flex max-w-7xl items-center justify-between gap-3 px-4 py-2.5">
          <div className="flex items-center gap-6">
            <a href="#top" className="flex items-center gap-2.5" aria-label="Stock Research Analyst home">
              <span className="flex h-9 w-9 items-center justify-center rounded bg-nse-navy text-sm font-extrabold tracking-tight text-white">SR<span className="text-nse-orange">A</span></span>
              <span className="leading-tight"><span className="block text-sm font-bold text-nse-navy dark:text-white">Stock Research Analyst</span><span className="block text-[11px] text-slate-500">Multi-agent market research</span></span>
            </a>
            <nav className="hidden items-center gap-1 lg:flex" aria-label="Sections">{links.map(([h, t]) => <a key={h} href={h} className="nav-link">{t}</a>)}</nav>
          </div>
          <div className="flex items-center gap-3">
            <span className="hidden text-sm text-slate-600 sm:inline">Hi, <b>{user.full_name}</b></span>
            <button className="btn-ghost" onClick={onLogout}>Logout</button>
          </div>
        </div>
      </header>
    </>
  );
}
