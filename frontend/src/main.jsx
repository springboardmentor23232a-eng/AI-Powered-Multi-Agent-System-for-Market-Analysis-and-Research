import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import './index.css'
import { AuthProvider, ProtectedRoute, useAuth } from './auth'
import Layout from './components/Layout'
import { Spinner } from './components/ui'
import { Login, Register } from './pages/AuthPages'
import ComparePage from './pages/ComparePage'
import PreferencesPage from './pages/PreferencesPage'
import ResearchListPage from './pages/ResearchListPage'
import WatchlistPage from './pages/WatchlistPage'
import SourcesPage from './pages/SourcesPage'
import Dashboard from './pages/Dashboard'
import Landing from './pages/Landing'
import ResearchPage from './pages/ResearchPage'
import StockPage from './pages/StockPage'

// "/" is the public landing page for visitors and the dashboard for signed-in users.
function Home() {
  const { user, loading } = useAuth()
  if (loading) return <Spinner className="mt-24" />
  return user ? (
    <Layout>
      <Dashboard />
    </Layout>
  ) : (
    <Landing />
  )
}

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <BrowserRouter>
      <AuthProvider>
        <Routes>
          <Route index element={<Home />} />
          <Route path="/login" element={<Login />} />
          <Route path="/register" element={<Register />} />
          <Route
            element={
              <ProtectedRoute>
                <Layout />
              </ProtectedRoute>
            }
          >
            <Route path="/stock/:market/:ticker" element={<StockPage />} />
            <Route path="/research" element={<ResearchListPage />} />
            <Route path="/research/:id" element={<ResearchPage />} />
            <Route path="/watchlist" element={<WatchlistPage />} />
            <Route path="/preferences" element={<PreferencesPage />} />
            <Route path="/compare" element={<ComparePage />} />
            <Route path="/sources" element={<SourcesPage />} />
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </AuthProvider>
    </BrowserRouter>
  </StrictMode>,
)
