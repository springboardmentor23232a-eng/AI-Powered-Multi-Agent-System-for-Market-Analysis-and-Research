import { Link } from 'react-router-dom'

import { useAuth } from '../auth/AuthContext'
import StockSearch from './StockSearch'
import { Button } from './ui'

export default function AppHeader() {
  const { user, logout } = useAuth()

  return (
    <header className="sticky top-0 z-30 border-b border-slate-200 bg-white/95 backdrop-blur">
      <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-4 px-4 py-3">
        <Link to="/" className="font-semibold text-slate-900">Stock Research Analyst</Link>
        <div className="order-3 w-full md:order-2 md:w-auto md:flex-1">
          <StockSearch />
        </div>
        <div className="order-2 ml-auto flex items-center gap-3 text-sm md:order-3">
          <span className="hidden text-slate-600 sm:inline">{user.email}</span>
          <Button variant="secondary" onClick={logout}>Sign out</Button>
        </div>
      </div>
    </header>
  )
}
