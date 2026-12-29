@echo off
title Multi-Agent Stock Research Analyst - Local Launcher
color 0A

echo ================================================================
echo   QUANTAGENT - Multi-Agent Stock Research Analyst
echo   Starting Backend (FastAPI) and Frontend (React + Vite)
echo ================================================================
echo.

set "ROOT=%~dp0"

REM Start FastAPI Backend on port 8000
echo [1/3] Starting FastAPI Backend on http://127.0.0.1:8000 ...
start "QuantAgent Backend (Port 8000)" cmd /k "cd /d "%ROOT%backend" && python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload"

REM Wait briefly so backend starts initializing
timeout /t 3 /nobreak >nul

REM Start Vite Frontend on port 5174
echo [2/3] Starting React + Vite Frontend on http://localhost:5174 ...
start "QuantAgent Frontend (Port 5174)" cmd /k "cd /d "%ROOT%frontend" && npm run dev -- --port 5174 --strictPort"

REM Wait for Vite to bind before opening browser
echo [3/3] Opening browser at http://localhost:5174 ...
timeout /t 4 /nobreak >nul
start "" "http://localhost:5174/"

echo.
echo ================================================================
echo   Both servers launched!
echo   - Frontend : http://localhost:5174/
echo   - Backend  : http://127.0.0.1:8000
echo   - API Docs : http://127.0.0.1:8000/docs
echo.
echo   Demo Login : demo@quantagent.com / DemoAnalyst@2026
echo   User Login : sasvanthu.g.2006@gmail.com / 12345678
echo   Close the opened terminal windows to stop the servers.
echo ================================================================
pause

