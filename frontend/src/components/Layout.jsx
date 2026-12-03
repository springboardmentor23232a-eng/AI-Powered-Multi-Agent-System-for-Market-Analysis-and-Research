import { Link, NavLink, Outlet, useNavigate } from 'react-router-dom'
import { useAuth } from '../auth'

export default function Layout({ children }) {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  const signOut = async () => {
    navigate('/', { replace: true })
    await logout()
  }
  const navClass = ({ isActive }) =>
    `rounded-md px-3 py-1.5 text-sm font-medium ${isActive ? 'bg-ink-800 text-beige-50' : 'text-beige-300 hover:text-beige-50'}`

  return (
    <div className="min-h-screen">
      <header className="sticky top-0 z-10 border-b border-ink-700 bg-ink-950/85 backdrop-blur">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-4 py-3">
          <Link to="/" className="flex items-center gap-2">
            <span className="grid h-8 w-8 place-items-center rounded-lg bg-orange-500 text-sm font-bold text-ink-950">SR</span>
            <span className="font-semibold text-beige-50">Multi-Agent <span className="text-orange-400">Stock Research</span></span>
          </Link>
          <nav className="flex items-center gap-1">
            <NavLink to="/" end className={navClass}>
              Dashboard
            </NavLink>
            <NavLink to="/compare" className={navClass}>
              Compare
            </NavLink>
            <span className="mx-2 hidden text-sm text-beige-400 sm:inline">{user?.full_name}</span>
            <button onClick={signOut} className="glass glass-ghost rounded-md px-3 py-1.5 text-sm">
              Sign out
            </button>
          </nav>
        </div>
      </header>
      <main className="mx-auto max-w-7xl px-4 py-6">
        {children ?? <Outlet />}
      </main>
    </div>
  )
}
