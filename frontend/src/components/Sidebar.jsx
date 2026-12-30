import { Activity, BarChart3, Calculator, ClipboardCheck, FileText, History, LayoutDashboard, LogOut, Newspaper, Search, Settings, ShieldAlert, Star, User, Workflow, X } from "lucide-react";
import { NavLink, useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext.jsx";

const NAV = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard, end: true },
  { to: "/search", label: "Stock Search", icon: Search },
  { to: "/fundamental", label: "Fundamental Analysis", icon: Calculator },
  { to: "/technical", label: "Technical Analysis", icon: Activity },
  { to: "/news", label: "News & Sentiment", icon: Newspaper },
  { to: "/risk", label: "Risk Analysis", icon: ShieldAlert },
  { to: "/multi-agent", label: "Multi-Agent Research", icon: Workflow },
  { to: "/reports", label: "Research Reports", icon: FileText },
  { to: "/evaluation", label: "Testing & Evaluation", icon: ClipboardCheck },
  { to: "/watchlist", label: "My Watchlist", icon: Star },
  { to: "/history", label: "Research History", icon: History },
  { to: "/preferences", label: "Preferences", icon: Settings },
  { to: "/profile", label: "User Profile", icon: User },
];

export default function Sidebar({ open, onClose }) {
  const { logout } = useAuth();
  const navigate = useNavigate();
  const link = ({ isActive }) =>
    `flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition ${
      isActive ? "bg-teal-500/15 text-teal-400" : "text-slate-300 hover:bg-white/5 hover:text-white"}`;

  return (
    <>
      {open && <div className="fixed inset-0 z-30 bg-black/50 lg:hidden" onClick={onClose} />}
      <aside className={`fixed inset-y-0 left-0 z-40 flex w-64 flex-col bg-navy-800 p-4 transition-transform lg:translate-x-0 ${open ? "translate-x-0" : "-translate-x-full"}`}>
        <div className="mb-8 flex items-center justify-between px-2">
          <div className="flex items-center gap-3">
            <div className="rounded-lg bg-teal-500/20 p-2 text-teal-400"><BarChart3 className="h-5 w-5" /></div>
            <span className="text-base font-bold leading-tight text-white">Stock Research<br />Analyst</span>
          </div>
          <button className="text-slate-400 lg:hidden" onClick={onClose} aria-label="Close menu"><X className="h-5 w-5" /></button>
        </div>
        <nav className="flex-1 space-y-1">
          {NAV.map(({ to, label, icon: Icon, end }) => (
            <NavLink key={to} to={to} end={end} className={link} onClick={onClose}>
              <Icon className="h-5 w-5" /> {label}
            </NavLink>
          ))}
        </nav>
        <button onClick={() => { logout(); navigate("/login"); }}
          className="flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium text-slate-300 hover:bg-white/5 hover:text-white">
          <LogOut className="h-5 w-5" /> Logout
        </button>
      </aside>
    </>
  );
}
