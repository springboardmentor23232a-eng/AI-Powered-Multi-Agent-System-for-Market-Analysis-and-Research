# Module 1 Traceability Matrix: Steps 1 to 53

**System:** Veritas Equity Research Platform  
**Specification:** `docs/MODULE1_GUIDE.md` (Student Implementation Guide) & Master Prompt Phase M1 (M1-1 to M1-11)  
**Execution Environment:** Linux, Python 3.14, FastAPI, React 19, PostgreSQL 18.6  
**Primary Integration Tests:**
- `backend/tests/integration/test_module1_flow.py`
- `backend/tests/integration/test_periods.py`
- `backend/tests/integration/test_auth.py`
- `backend/tests/integration/test_token_storage.py`
- `backend/tests/integration/test_research_api.py`
- `backend/tests/integration/test_stocks_api.py`

---

## Guide Steps Traceability Table (Steps 1–53)

| Step # | Guide Requirement | Implementation Target(s) | Verification Test / Evidence | Status |
|:---:|---|---|---|:---:|
| **1** | Build registration form using React.js | `frontend/src/pages/LoginPage.tsx` | Form controls: Full Name, Email, Password, Confirm Password inputs | **PASS** |
| **2** | Send registration details to FastAPI backend | `frontend/src/api/client.ts`<br>`backend/app/api/auth.py` | `test_module1_flow.py::test_full_module1_registration_to_history_flow` | **PASS** |
| **3** | Validate email/password, reject duplicate email | `backend/app/schemas/research.py`<br>`backend/app/api/auth.py` | `test_module1_flow.py::test_full_module1_registration_to_history_flow` | **PASS** |
| **4** | Hash password using secure algorithm (Argon2id) | `backend/app/core/security.py` | `test_auth.py::test_password_hashing_argon2id` | **PASS** |
| **5** | Store user details in PostgreSQL Users table | `backend/app/models/entities.py`<br>`backend/alembic/versions/0004_user_full_name.py` | `test_module1_flow.py::test_full_module1_registration_to_history_flow` | **PASS** |
| **6** | Display successful registration message | `frontend/src/pages/LoginPage.tsx` | Component renders `"Registration successful. Please sign in."` banner without auto-login | **PASS** |
| **7** | User enters email address and password | `frontend/src/pages/LoginPage.tsx` | Form inputs with client validation (`type="email"`, `minLength={8}`) | **PASS** |
| **8** | React sends credentials to FastAPI over HTTPS | `frontend/src/api/client.ts`<br>`docker-compose.prod.yml` | **PENDING**: Local development uses HTTP (`http://localhost:8001`) and an unencrypted HTTP same-origin proxy simulator (`http://localhost:8080`); Caddy terminates TLS/HTTPS only in production deployment | **PENDING** |
| **9** | FastAPI checks email exists in Users table | `backend/app/api/auth.py` | `test_auth.py::test_bad_credentials_and_missing_token` | **PASS** |
| **10** | Backend verifies entered password against hash | `backend/app/core/security.py` | `test_module1_flow.py::test_full_module1_registration_to_history_flow` | **PASS** |
| **11** | Create authentication token on valid credentials | `backend/app/core/security.py` | `test_module1_flow.py::test_full_module1_registration_to_history_flow` | **PASS** |
| **12** | Access dashboard or produce clear error message | `frontend/src/pages/LoginPage.tsx`<br>`frontend/src/auth/AuthContext.tsx` | Invalid credentials display alert; successful login routes to `/` | **PASS** |
| **13** | JWT contains user ID and expiry; no sensitive data | `backend/app/core/security.py` | `test_auth.py::test_jwt_payload_cleanliness` | **PASS** |
| **14** | Send token to React frontend | `backend/app/schemas/research.py` | `TokenResponse` returns `access_token` and `csrf_token` | **PASS** |
| **15** | Store and transmit token securely | `backend/app/api/auth.py`<br>`backend/app/api/deps.py` | `test_token_storage.py::test_auth_cookie_flags_development`<br>`test_token_storage.py::test_auth_cookie_flags_secure_only_in_production`<br>`test_token_storage.py::test_csrf_rejection_and_success_on_cookie_authentication` | **IMPLEMENTED & TESTED** (Secure flag verified only after HTTPS deployment) |
| **16** | Protected requests send Authorization header / cookie | `frontend/src/api/client.ts`<br>`backend/app/api/deps.py` | `test_token_storage.py::test_bearer_fallback_works_without_cookies_or_csrf` | **PASS** |
| **17** | FastAPI verifies token signature and expiry | `backend/app/api/deps.py` | `test_module1_flow.py::test_full_module1_registration_to_history_flow` | **PASS** |
| **18** | Missing, invalid, or expired token denies access | `backend/app/api/deps.py` | `test_module1_flow.py::test_full_module1_registration_to_history_flow` | **PASS** |
| **19** | Create research task when stock research starts | `backend/app/api/research.py` | `test_module1_flow.py::test_full_module1_registration_to_history_flow` | **PASS** |
| **20** | Store task in Research Tasks table with user ID | `backend/app/models/entities.py` | Database foreign key `user_id` enforced in PostgreSQL | **PASS** |
| **21** | Update task status as analysis workflow runs | `backend/app/services/research.py` | Step progress logged across `plan`, `fundamental`, `technical`, `news`, `risk`, `verify`, `report` | **PASS** |
| **22** | Save report and mark task completed on finish | `backend/app/services/research.py` | `test_module1_flow.py::test_full_module1_registration_to_history_flow` | **PASS** |
| **23** | Endpoint returns only logged-in user research tasks | `backend/app/api/research.py` | `test_module1_flow.py::test_full_module1_registration_to_history_flow` | **PASS** |
| **24** | Display history in dashboard; open completed report | `frontend/src/pages/HomePage.tsx`<br>`frontend/src/pages/HistoryPage.tsx` | History table displays company, ticker, market, period, date, status, link to `/research/:id` | **PASS** |
| **25** | Create stock search field in React | `frontend/src/pages/HomePage.tsx` | Real-time debounced search input with scope guidance | **PASS** |
| **26** | Use validated ticker list (20 NSE large-caps) | `backend/app/data/universe.py`<br>`backend/app/api/stocks.py` | `test_stocks_api.py::test_search_requires_auth_and_finds_by_name_or_ticker` | **PASS** |
| **27** | Provide Add to Watchlist action | `frontend/src/pages/HomePage.tsx` | "Add to Watchlist" button triggers `POST /watchlist` | **PASS** |
| **28** | Send ticker to FastAPI, obtain user ID from session | `backend/app/api/workspace.py` | User ID resolved via `current_user` dependency from JWT / cookie | **PASS** |
| **29** | Store in Saved Stocks table; prevent duplicates | `backend/app/models/entities.py` | `uq_saved_user_ticker` constraint returns 409 on duplicate | **PASS** |
| **30** | Retrieve and display logged-in user saved stocks | `backend/app/api/workspace.py` | Sidebar displays user's watchlist with latest price and remove action | **PASS** |
| **31** | Provide Remove action and launch research | `frontend/src/pages/HomePage.tsx` | Inline trash icon calls `DELETE /watchlist/:ticker`; clicking row initiates research | **PASS** |
| **32** | Create controls for market and analysis period | `frontend/src/pages/PreferencesPage.tsx` | Dropdown controls for exchange (`NSE`, `BSE`, `NASDAQ`, `NYSE`) and period (`1mo`, `3mo`, `6mo`, `1y`, `5y`) | **PASS** |
| **33** | Load existing preferences when dashboard opens | `backend/app/api/workspace.py` | `test_module1_flow.py::test_full_module1_registration_to_history_flow` | **PASS** |
| **34** | Allow user to change and save selections | `frontend/src/pages/PreferencesPage.tsx` | Form submission triggers `PUT /preferences` with toast feedback | **PASS** |
| **35** | Store preferences in PostgreSQL | `backend/app/models/entities.py` | Persisted in PostgreSQL `users.preferences` JSON column | **PASS** |
| **36** | Pass selected market and period to workflow | `backend/app/api/research.py` | `test_research_api.py::test_watchlist_and_preferences` | **PASS** |
| **37** | Validate data provider supports market and period | `backend/app/api/workspace.py`<br>`backend/app/api/research.py` | `test_module1_flow.py::test_full_module1_registration_to_history_flow` | **PASS** |
| **38** | User fills in form or clicks action in React | `frontend/src/pages/` | All user interactions mapped to typed client methods | **PASS** |
| **39** | React sends HTTP request to FastAPI endpoint | `frontend/src/api/client.ts` | Fetch wrapper routes to `/auth`, `/watchlist`, `/preferences`, `/research`, `/stocks` | **PASS** |
| **40** | FastAPI validates request and verifies auth | `backend/app/api/deps.py` | Pydantic schemas validate bodies; `current_user` dependency verifies JWT / CSRF | **PASS** |
| **41** | FastAPI reads or updates PostgreSQL records | `backend/app/core/database.py` | SQLAlchemy 2.0 sessions manage transactions with commit/rollback | **PASS** |
| **42** | FastAPI returns response to React | `backend/app/schemas/research.py` | Pydantic response models guarantee typed schema contracts | **PASS** |
| **43** | React updates page to show result | `frontend/src/pages/` | React state hooks (`useState`, `useEffect`) update UI without full page reload | **PASS** |
| **44** | Set up React.js frontend and FastAPI backend | Root repository layout | `npm --prefix frontend run build` (157 kB bundle), Uvicorn server operational | **PASS** |
| **45** | Connect FastAPI to PostgreSQL | `backend/app/core/database.py` | Live PostgreSQL connection verified on socket `/tmp` | **PASS** |
| **46** | Create Users table and implement registration | `backend/alembic/versions/0004_user_full_name.py` | Table `public.users` active with UUID, email index, full name | **PASS** |
| **47** | Implement password hashing and login | `backend/app/core/security.py` | Argon2id verification with rate limiting (10 attempts/min) | **PASS** |
| **48** | Generate and verify JWT authentication tokens | `backend/app/core/security.py` | HMAC-SHA256 tokens verified across protected endpoints | **PASS** |
| **49** | Build protected user dashboard | `frontend/src/App.tsx`<br>`frontend/src/pages/HomePage.tsx` | Route guard `<Protected />` redirects unauthenticated visitors to `/login` | **PASS** |
| **50** | Create Research History and connect to Tasks | `backend/app/models/entities.py` | History table populated directly from PostgreSQL tasks | **PASS** |
| **51** | Implement Saved Stocks and watchlist operations | `backend/app/models/entities.py` | CRUD operations verified with unique constraints and isolation | **PASS** |
| **52** | Add market and analysis-period preferences | `backend/app/api/workspace.py` | Markets NSE and BSE enabled with validation; periods 1mo, 3mo, 6mo, 1y, 5y supported | **PASS** |
| **53** | Test complete registration-to-dashboard workflow | `backend/tests/integration/test_module1_flow.py` | `test_module1_flow.py::test_full_module1_registration_to_history_flow` | **PASS** |

---

## Automated Citation Verification

An automated verification test in [`backend/tests/unit/test_traceability_citations.py`](backend/tests/unit/test_traceability_citations.py) parses this file on every test run, confirming that:
1. Every cited source file and module path exists on disk.
2. Every cited pytest test identifier (e.g. `test_module1_flow.py::test_full_module1_registration_to_history_flow`) exists in the collected test suite.
