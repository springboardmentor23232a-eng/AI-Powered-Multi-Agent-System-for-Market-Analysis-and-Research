import { Bell, Menu, Moon, Search, Sun } from "lucide-react";
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext.jsx";
import { useTheme } from "../context/ThemeContext.jsx";
import { today } from "../utils/format.js";

export default function Header({ onMenu }) {
  const { user } = useAuth();
  const { dark, toggle } = useTheme();
  const navigate = useNavigate();
  const [q, setQ] = useState("");
  const [bell, setBell] = useState(false);
  const initials = (user?.full_name || "?").split(" ").map((w) => w[0]).slice(0, 2).join("").toUpperCase();

  const submit = (e) => {
    e.preventDefault();
    if (q.trim().length >= 2) { navigate(`/search?q=${encodeURIComponent(q.trim())}`); setQ(""); }
  };

  return (
    <header className="sticky top-0 z-20 border-b border-slate-200 bg-white/90 px-4 py-3 backdrop-blur dark:border-slate-800 dark:bg-slate-900/90 sm:px-8">
      <div className="flex items-center gap-3">
        <button className="btn-ghost !px-2 lg:hidden" onClick={onMenu} aria-label="Open menu"><Menu className="h-5 w-5" /></button>
        <div className="hidden min-w-0 md:block">
          <p className="truncate text-sm font-semibold">Welcome back, {user?.full_name}</p>
          <p className="text-xs text-slate-500">{today()}</p>
        </div>
        <form onSubmit={submit} className="relative ml-auto w-full max-w-md">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
          <input className="input pl-9" placeholder="Search company or ticker…" value={q} onChange={(e) => setQ(e.target.value)} />
        </form>
        <button className="btn-ghost !px-2" onClick={toggle} aria-label="Toggle theme">{dark ? <Sun className="h-5 w-5" /> : <Moon className="h-5 w-5" />}</button>
        <div className="relative">
          <button className="btn-ghost !px-2" onClick={() => setBell((b) => !b)} aria-label="Notifications"><Bell className="h-5 w-5" /></button>
          {bell && (
            <div className="absolute right-0 mt-2 w-64 rounded-lg border border-slate-200 bg-white p-4 text-sm shadow-lg dark:border-slate-700 dark:bg-slate-800">
              No notifications.
            </div>
          )}
        </div>
        <button onClick={() => navigate("/profile")} aria-label="Profile"
          className="grid h-9 w-9 shrink-0 place-items-center rounded-full bg-brand-500 text-sm font-semibold text-white">{initials}</button>
      </div>
      <p className="mt-2 text-xs text-slate-500 md:hidden">Welcome back, {user?.full_name} · {today()}</p>
    </header>
  );
}
