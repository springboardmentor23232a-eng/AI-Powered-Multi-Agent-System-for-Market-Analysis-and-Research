import { Navigate, Route, Routes } from "react-router-dom";
import Layout from "./components/Layout.jsx";
import ProtectedRoute from "./components/ProtectedRoute.jsx";
import Dashboard from "./pages/Dashboard.jsx";
import FundamentalAnalysis from "./pages/FundamentalAnalysis.jsx";
import Login from "./pages/Login.jsx";
import NewsSentiment from "./pages/NewsSentiment.jsx";
import RiskAnalysis from "./pages/RiskAnalysis.jsx";
import Evaluation from "./pages/Evaluation.jsx";
import ResearchWorkspace from "./pages/ResearchWorkspace.jsx";
import Reports from "./pages/Reports.jsx";
import MultiAgentResearch from "./pages/MultiAgentResearch.jsx";
import Preferences from "./pages/Preferences.jsx";
import Profile from "./pages/Profile.jsx";
import Register from "./pages/Register.jsx";
import ReportView from "./pages/ReportView.jsx";
import ResearchHistory from "./pages/ResearchHistory.jsx";
import StockDetail from "./pages/StockDetail.jsx";
import StockSearch from "./pages/StockSearch.jsx";
import TechnicalAnalysis from "./pages/TechnicalAnalysis.jsx";
import Watchlist from "./pages/Watchlist.jsx";

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route path="/register" element={<Register />} />
      <Route element={<ProtectedRoute />}>
        <Route element={<Layout />}>
          <Route path="/" element={<Dashboard />} />
          <Route path="/search" element={<StockSearch />} />
          <Route path="/fundamental" element={<FundamentalAnalysis />} />
          <Route path="/technical" element={<TechnicalAnalysis />} />
          <Route path="/news" element={<NewsSentiment />} />
          <Route path="/risk" element={<RiskAnalysis />} />
          <Route path="/multi-agent" element={<MultiAgentResearch />} />
          <Route path="/reports" element={<Reports />} />
          <Route path="/reports/:taskId" element={<Reports />} />
          <Route path="/workspace/:taskId" element={<ResearchWorkspace />} />
          <Route path="/evaluation" element={<Evaluation />} />
          <Route path="/stocks/:symbol" element={<StockDetail />} />
          <Route path="/watchlist" element={<Watchlist />} />
          <Route path="/history" element={<ResearchHistory />} />
          <Route path="/research/:taskId/report" element={<ReportView />} />
          <Route path="/preferences" element={<Preferences />} />
          <Route path="/profile" element={<Profile />} />
        </Route>
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
