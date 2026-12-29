import { Navigate, Route, Routes } from 'react-router-dom'
import { useAuth } from './auth.jsx'
import AuthPage from './pages/AuthPage.jsx'
import DashboardLayout from './pages/DashboardLayout.jsx'
import CollectionDetail from './pages/CollectionDetail.jsx'
import AnalysisDetail from './pages/AnalysisDetail.jsx'
import FundamentalPage from './pages/FundamentalPage.jsx'
import TechnicalPage from './pages/TechnicalPage.jsx'
import TechnicalDetail from './pages/TechnicalDetail.jsx'
import NewsPage from './pages/NewsPage.jsx'
import NewsDetail from './pages/NewsDetail.jsx'
import RiskPage from './pages/RiskPage.jsx'
import RiskDetail from './pages/RiskDetail.jsx'
import SupervisorPage from './pages/SupervisorPage.jsx'
import SupervisorDetail from './pages/SupervisorDetail.jsx'
import StockDashboard from './pages/StockDashboard.jsx'
import Home from './pages/Home.jsx'
import MarketDataPage from './pages/MarketDataPage.jsx'
import Overview from './pages/Overview.jsx'
import PreferencesPage from './pages/PreferencesPage.jsx'
import ResearchPage from './pages/ResearchPage.jsx'
import WatchlistPage from './pages/WatchlistPage.jsx'

export default function App() {
  const { user, loading } = useAuth()
  if (loading) {
    return <div className="grid min-h-screen place-items-center"><div className="h-7 w-7 animate-spin rounded-full border-2 border-cobalt border-t-transparent" /></div>
  }
  return (
    <Routes>
      <Route path="/" element={<Home />} />
      <Route path="/login" element={user ? <Navigate to="/dashboard" replace /> : <AuthPage mode="login" />} />
      <Route path="/register" element={user ? <Navigate to="/dashboard" replace /> : <AuthPage mode="register" />} />
      <Route path="/dashboard" element={user ? <DashboardLayout /> : <Navigate to="/login" replace />}>
        <Route index element={<Overview />} />
        <Route path="watchlist" element={<WatchlistPage />} />
        <Route path="market-data" element={<MarketDataPage />} />
        <Route path="market-data/:id" element={<CollectionDetail />} />
        <Route path="fundamental" element={<FundamentalPage />} />
        <Route path="fundamental/:id" element={<AnalysisDetail />} />
        <Route path="technical" element={<TechnicalPage />} />
        <Route path="technical/:id" element={<TechnicalDetail />} />
        <Route path="news" element={<NewsPage />} />
        <Route path="news/:id" element={<NewsDetail />} />
        <Route path="risk" element={<RiskPage />} />
        <Route path="risk/:id" element={<RiskDetail />} />
        <Route path="research-run" element={<SupervisorPage />} />
        <Route path="research-run/:id" element={<SupervisorDetail />} />
        <Route path="stock" element={<StockDashboard />} />
        <Route path="stock/:market/:ticker" element={<StockDashboard />} />
        <Route path="research" element={<ResearchPage />} />
        <Route path="preferences" element={<PreferencesPage />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
