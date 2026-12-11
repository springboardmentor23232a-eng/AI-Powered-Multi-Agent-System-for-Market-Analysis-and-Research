# SAI ANALYSIS — Setup & Execution Guide

## 1. Prerequisites
- **Python**: 3.11+ (with `venv/` configured at repository root)
- **Node.js & npm**: Node 18+
- **Database**: PostgreSQL (recommended, configured via `DATABASE_URL`) or SQLite for local development/testing

---

## 2. Environment Configuration
Copy `backend/.env.example` to `backend/.env` and configure values without committing `.env` to Git:

| Variable | Required | Default / Notes |
| :--- | :--- | :--- |
| `APP_NAME` | No | `"Multi-Agent Stock Research Analyst"` |
| `APP_ENV` | No | `development` |
| `DEBUG` | No | `True` |
| `PORT` / `HOST` | No | `8000` / `127.0.0.1` |
| `DATABASE_URL` | Yes | PostgreSQL URI (`postgresql://user:pass@localhost:5432/stock_research_db`) or SQLite (`sqlite:///./market_research.db`) |
| `CORS_ORIGINS` | Yes | Comma-separated origins (`http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000`) |
| `JWT_SECRET_KEY` | Yes | Secure 32+ byte random secret |
| `JWT_ALGORITHM` | No | `HS256` |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | No | `60` |
| `COOKIE_SECURE` | No | `False` in local HTTP dev; `True` in HTTPS production |
| `COOKIE_SAMESITE` | No | `lax` |
| `FINNHUB_API_KEY` | No | Optional Finnhub key for Module 5 news; falls back to `yfinance` if omitted |
| `SEC_USER_AGENT` | No | Optional User-Agent for SEC EDGAR (`SAI-ANALYSIS/1.0 (research@sai-analysis.local)`) |

---

## 3. Database Initialization & Schema Management
- SQLAlchemy `init_db()` in `backend/app/core/database.py` runs `Base.metadata.create_all(bind=engine)` on application startup and safely verifies `research_reports` columns (`report_content`, `limitations`).
- Never reset or drop production tables; SQLAlchemy `pool_pre_ping=True` and PostgreSQL pooling (`pool_size=10`, `max_overflow=20`, `pool_recycle=1800`) are configured automatically.

---

## 4. Running Locally

### Backend
```powershell
.\venv\Scripts\activate
cd backend
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

### Frontend
```powershell
cd frontend
npm install
npm run dev
```

Open the application at `http://localhost:5173`.

---

## 5. Production Build & Quality Checks
```powershell
# Backend full test suite
.\venv\Scripts\pytest.exe backend\tests -q

# Frontend lint & production build
cd frontend
npm run lint
npm run build
```
