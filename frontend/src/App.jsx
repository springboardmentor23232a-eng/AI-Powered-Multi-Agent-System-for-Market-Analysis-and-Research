import { Navigate, Route, Routes } from 'react-router-dom';
import ProtectedRoute from './components/ProtectedRoute';
import Layout from './components/Layout';
import { Login, Register } from './pages/AuthPages';
import Dashboard from './pages/Dashboard';
import StockSearch from './pages/StockSearch';
import StockDetail from './pages/StockDetail';
import TechnicalAnalysis from './pages/TechnicalAnalysis';
import History from './pages/History';
import Watchlist from './pages/Watchlist';
import Preferences from './pages/Preferences';
import FundamentalReportPage from './pages/FundamentalReportPage';
import TechnicalReportPage from './pages/TechnicalReportPage';
import NewsReportPage from './pages/NewsReportPage';
import RiskReportPage from './pages/RiskReportPage';
import ResearchSessionPage from './pages/ResearchSessionPage';
export default function App(){return <Routes><Route path="/login" element={<Login/>}/><Route path="/register" element={<Register/>}/><Route element={<ProtectedRoute/>}><Route element={<Layout/>}><Route path="/" element={<Dashboard/>}/><Route path="/search" element={<StockSearch/>}/><Route path="/stocks/:market/:ticker" element={<StockDetail/>}/><Route path="/technical-analysis" element={<TechnicalAnalysis/>}/><Route path="/history" element={<History/>}/><Route path="/research/:taskId" element={<ResearchSessionPage/>}/><Route path="/research/:taskId/fundamental" element={<FundamentalReportPage/>}/><Route path="/research/:taskId/technical" element={<TechnicalReportPage/>}/><Route path="/research/:taskId/news" element={<NewsReportPage/>}/><Route path="/research/:taskId/risk" element={<RiskReportPage/>}/><Route path="/watchlist" element={<Watchlist/>}/><Route path="/preferences" element={<Preferences/>}/></Route></Route><Route path="*" element={<Navigate to="/" replace/>}/></Routes>}

