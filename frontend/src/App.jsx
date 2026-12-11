/**
 * App.jsx
 * Root application component with declarative client-side routing.
 */

import React, { Suspense, lazy } from 'react';
import { BrowserRouter, Routes, Route, Navigate, useLocation } from 'react-router-dom';
import RegisterPage from './pages/RegisterPage';
import LoginPage from './pages/LoginPage';
import DashboardPage from './pages/DashboardPage';
import CursorEffect from './components/ui/CursorEffect';

const LandingPage = lazy(() => import('./pages/LandingPage'));

function RouteAwareCursor() {
  const { pathname } = useLocation();
  if (pathname === '/') return null;
  return <CursorEffect />;
}

export default function App() {
  return (
    <BrowserRouter>
      <RouteAwareCursor />
      <Routes>
        <Route
          path="/"
          element={
            <Suspense fallback={<div className="min-h-screen bg-[#05070C]" />}>
              <LandingPage />
            </Suspense>
          }
        />
        <Route path="/register" element={<RegisterPage />} />
        <Route path="/login" element={<LoginPage />} />
        <Route path="/dashboard" element={<DashboardPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  );
}
