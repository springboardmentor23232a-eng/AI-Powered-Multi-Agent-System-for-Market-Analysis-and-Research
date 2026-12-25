import { useEffect, useRef, useState } from 'react'
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { ChevronsLeft, ChevronsRight, Database, GitCompare, LayoutDashboard, LogOut, Menu, Search, Settings2, Sparkles, Star, X } from 'lucide-react'
import { useAuth } from '../auth'
import CommandPalette from './CommandPalette'
import MarketStatus from './MarketStatus'
import StockSearch from './StockSearch'

const NAV = [
  { to: '/', label: 'Dashboard', icon: LayoutDashboard, end: true },
  { to: '/research', label: 'Research', icon: Sparkles },
  { to: '/compare', label: 'Compare', icon: GitCompare },
  { to: '/watchlist', label: 'Watchlist', icon: Star },
  { to: '/sources', label: 'Data sources', icon: Database },
  { to: '/preferences', label: 'Preferences', icon: Settings2 },
]

function Logo({ small }) {
  return (
    <Link to="/" className="flex items-center gap-2.5">
      <span className="grid h-8 w-8 shrink-0 place-items-center rounded-lg bg-orange-500 text-ink-950 shadow-[0_0_20px_rgb(215_242_90/0.25)]" aria-hidden>
        <svg viewBox="0 0 24 24" className="h-4 w-4" fill="currentColor">
          <rect x="3" y="13" width="4" height="8" rx="1" />
          <rect x="10" y="8" width="4" height="13" rx="1" />
          <rect x="17" y="3" width="4" height="18" rx="1" />
        </svg>
      </span>
      {!small && (
        <span className="leading-tight">
          <span className="block text-base font-bold tracking-tight text-beige-50">Stock<span className="text-orange-400">IT</span></span>
          <span className="block text-[10px] uppercase tracking-wider text-beige-500">Multi-agent research</span>
        </span>
      )}
    </Link>
  )
}

function NavItems({ collapsed, onNavigate }) {
  return (
    <nav className="flex flex-col gap-1" aria-label="Main">
      {NAV.map(({ to, label, icon: Icon, end }) => (
        <NavLink
          key={to}
          to={to}
          end={end}
          onClick={onNavigate}
          title={collapsed ? label : undefined}
          className={({ isActive }) =>
            `group relative flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium transition-colors ${
              isActive ? 'bg-orange-500/10 text-orange-200 ring-1 ring-orange-500/20' : 'text-beige-300 hover:bg-white/[0.05] hover:text-beige-50'
            } ${collapsed ? 'justify-center' : ''}`
          }
        >
          {({ isActive }) => (
            <>
              {isActive && <span className="absolute left-0 top-2 bottom-2 w-0.5 rounded-full bg-orange-500" />}
              <Icon size={18} aria-hidden className={isActive ? 'text-orange-400' : ''} />
              {!collapsed && <span>{label}</span>}
              {collapsed && <span className="sr-only">{label}</span>}
            </>
          )}
        </NavLink>
      ))}
    </nav>
  )
}

function UserMenu() {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  const [open, setOpen] = useState(false)
  const box = useRef(null)
  useEffect(() => {
    const close = (e) => box.current && !box.current.contains(e.target) && setOpen(false)
    document.addEventListener('mousedown', close)
    return () => document.removeEventListener('mousedown', close)
  }, [])
  const signOut = async () => {
    navigate('/', { replace: true })
    await logout()
  }
  const initials = (user?.full_name || '?').split(/\s+/).map((w) => w[0]).slice(0, 2).join('').toUpperCase()
  return (
    <div ref={box} className="relative">
      <button onClick={() => setOpen((o) => !o)} aria-haspopup="menu" aria-expanded={open} className="flex items-center gap-2 rounded-xl px-1.5 py-1 hover:bg-white/[0.05]">
        <span className="grid h-8 w-8 place-items-center rounded-full bg-ink-800 text-xs font-semibold text-orange-300 ring-1 ring-white/10">{initials}</span>
        <span className="hidden max-w-[10rem] truncate text-sm text-beige-200 md:block">{user?.full_name}</span>
      </button>
      {open && (
        <div role="menu" className="panel absolute right-0 z-40 mt-2 w-56 p-1.5">
          <p className="truncate px-3 py-2 text-xs text-beige-400">{user?.email}</p>
          <Link role="menuitem" to="/preferences" onClick={() => setOpen(false)} className="flex items-center gap-2 rounded-lg px-3 py-2 text-sm text-beige-200 hover:bg-white/[0.06]">
            <Settings2 size={14} /> Preferences
          </Link>
          <button role="menuitem" onClick={signOut} className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-sm text-beige-200 hover:bg-white/[0.06]">
            <LogOut size={14} /> Sign out
          </button>
        </div>
      )}
    </div>
  )
}

export default function Layout({ children }) {
  const navigate = useNavigate()
  const location = useLocation()
  const [collapsed, setCollapsed] = useState(() => localStorage.getItem('sidebar-collapsed') === '1')
  const [drawer, setDrawer] = useState(false)
  const [palette, setPalette] = useState(false)

  useEffect(() => localStorage.setItem('sidebar-collapsed', collapsed ? '1' : '0'), [collapsed])
  useEffect(() => setDrawer(false), [location.pathname])
  useEffect(() => {
    const onKey = (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault()
        setPalette((p) => !p)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  return (
    <div className="app-bg relative min-h-screen">
      {/* Desktop sidebar */}
      <aside className={`fixed inset-y-0 left-0 z-30 hidden flex-col border-r border-white/[0.06] bg-ink-950/80 backdrop-blur-xl transition-[width] duration-200 lg:flex ${collapsed ? 'w-[72px]' : 'w-60'}`}>
        <div className={`flex h-16 items-center ${collapsed ? 'justify-center' : 'px-5'}`}><Logo small={collapsed} /></div>
        <div className="flex-1 overflow-y-auto px-3 py-4"><NavItems collapsed={collapsed} /></div>
        <button
          onClick={() => setCollapsed((c) => !c)}
          className="m-3 flex items-center justify-center gap-2 rounded-xl px-3 py-2 text-xs text-beige-400 hover:bg-white/[0.05] hover:text-beige-100"
          aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
        >
          {collapsed ? <ChevronsRight size={16} /> : <><ChevronsLeft size={16} /> Collapse</>}
        </button>
      </aside>

      {/* Mobile drawer */}
      {drawer && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div className="absolute inset-0 bg-black/60 backdrop-blur-sm" onClick={() => setDrawer(false)} />
          <aside className="enter absolute inset-y-0 left-0 flex w-64 flex-col border-r border-white/[0.08] bg-ink-950 p-4">
            <div className="mb-6 flex items-center justify-between">
              <Logo />
              <button onClick={() => setDrawer(false)} aria-label="Close menu" className="rounded-lg p-1.5 text-beige-300 hover:bg-white/[0.06]"><X size={18} /></button>
            </div>
            <NavItems onNavigate={() => setDrawer(false)} />
            <div className="mt-auto border-t border-white/[0.06] pt-4"><MarketStatus /></div>
          </aside>
        </div>
      )}

      <div className={`relative z-10 transition-[padding] duration-200 ${collapsed ? 'lg:pl-[72px]' : 'lg:pl-60'}`}>
        <header className="sticky top-0 z-20 flex h-16 items-center gap-3 border-b border-white/[0.06] bg-ink-950/70 px-4 backdrop-blur-xl sm:px-6">
          <button onClick={() => setDrawer(true)} className="rounded-lg p-2 text-beige-200 hover:bg-white/[0.06] lg:hidden" aria-label="Open menu"><Menu size={18} /></button>
          <div className="lg:hidden"><Logo small /></div>
          <div className="hidden w-full max-w-md md:block">
            <StockSearch onSelect={(r) => navigate(`/stock/${r.market}/${encodeURIComponent(r.ticker)}`)} placeholder="Search any stock…" compact marketSelect watch />
          </div>
          <button
            onClick={() => setPalette(true)}
            className="flex items-center gap-2 rounded-xl border border-white/10 bg-white/[0.03] px-3 py-1.5 text-xs text-beige-400 hover:border-orange-500/30 hover:text-beige-100"
            aria-label="Open command palette (Ctrl+K)"
          >
            <Search size={14} className="md:hidden" />
            <span className="hidden sm:inline">Commands</span>
            <kbd className="rounded border border-white/10 px-1 text-[10px]">Ctrl K</kbd>
          </button>
          <div className="ml-auto flex items-center gap-4">
            <div className="hidden sm:block"><MarketStatus /></div>
            <UserMenu />
          </div>
        </header>
        <main className="mx-auto max-w-[1400px] px-4 py-6 sm:px-6">{children ?? <Outlet />}</main>
      </div>
      <CommandPalette open={palette} onClose={() => setPalette(false)} />
    </div>
  )
}
