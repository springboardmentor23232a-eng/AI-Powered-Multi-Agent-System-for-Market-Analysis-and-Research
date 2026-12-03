import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import './index.css'
import { AuthProvider, ProtectedRoute } from './auth'
import Layout from './components/Layout'
import { Login, Register } from './pages/AuthPages'
import ComparePage from './pages/ComparePage'
import Dashboard from './pages/Dashboard'
import ResearchPage from './pages/ResearchPage'
import StockPage from './pages/StockPage'

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <BrowserRouter>
      <AuthProvider>
        <Routes>
          <Route path="/login" element={<Login />} />
          <Route path="/register" element={<Register />} />
          <Route
            element={
              <ProtectedRoute>
                <Layout />
              </ProtectedRoute>
            }
          >
            <Route index element={<Dashboard />} />
            <Route path="/stock/:market/:ticker" element={<StockPage />} />
            <Route path="/research/:id" element={<ResearchPage />} />
            <Route path="/compare" element={<ComparePage />} />
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </AuthProvider>
    </BrowserRouter>
  </StrictMode>,
)
