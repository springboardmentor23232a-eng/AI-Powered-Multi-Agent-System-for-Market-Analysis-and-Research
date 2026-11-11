# Module 1 Traceability Matrix: Steps 1 to 53

**System:** Veritas Equity Research Platform  
**Specification:** `docs/MODULE1_GUIDE.md` (Student Implementation Guide) & Master Prompt Phase M1 (M1-1 to M1-11)  
**Execution Environment:** Linux, Python 3.14, FastAPI, React 19, PostgreSQL 18.6  
**Test Suite:** `backend/tests/integration/test_module1_flow.py`, `backend/tests/integration/test_periods.py`, `backend/tests/integration/test_auth.py`, `backend/tests/integration/test_research_api.py`

---

## Guide Steps Traceability Table (Steps 1–53)

| Step # | Guide Requirement | Implementation Target(s) | Verification Test / Evidence | Status |
|:---:|---|---|---|:---:|
| **1** | Build registration form using React.js | `frontend/src/pages/LoginPage.tsx` | Vitest / component build: Full Name, Email, Password, Confirm Password inputs | **PASS** |
| **2** | Send registration details to FastAPI backend | `frontend/src/api/client.ts::register`<br>`backend/app/api/auth.py::register` | `test_module1_flow.py::test_full_module1_registration_to_history_flow` | **PASS** |
| **3** | Validate email/password, reject duplicate email | `backend/app/schemas/research.py`<br>`backend/app/api/auth.py` | `test_module1_flow.py` (asserts 422 for bad email/password mismatch; 409 for duplicate) | **PASS** |
| **4** | Hash password using secure algorithm (Argon2id) | `backend/app/core/security.py::hash_password` | `test_auth.py::test_password_hashing_argon2id` (verifies `$argon2id$v=19$m=65536...`) | **PASS** |
| **5** | Store user details in PostgreSQL Users table | `backend/app/models/entities.py::User`<br>`alembic/versions/0004_user_full_name.py` | `test_module1_flow.py` verifies user insertion and `full_name` persistence | **PASS** |
| **6** | Display successful registration message | `frontend/src/pages/LoginPage.tsx` | Component renders `"Registration successful. Please sign in."` banner without auto-login | **PASS** |
| **7** | User enters email address and password | `frontend/src/pages/LoginPage.tsx` | Form controls with validation (`type="email"`, `minLength={8}`) | **PASS** |
| **8** | React sends credentials to FastAPI backend | `frontend/src/api/client.ts::login`<br>`backend/app/api/auth.py::login` | `test_module1_flow.py` verifies `POST /auth/login` payload submission | **PASS** |
| **9** | FastAPI checks email exists in Users table | `backend/app/api/auth.py::login` | `test_auth.py::test_bad_credentials_and_missing_token` (nonexistent email returns 401) | **PASS** |
| **10** | Backend verifies entered password against hash | `backend/app/core/security.py::verify_password` | `test_module1_flow.py` (invalid password returns uniform 401) | **PASS** |
| **11** | Create authentication token on valid credentials | `backend/app/core/security.py::create_access_token` | `test_module1_flow.py` receives valid signed JWT access token | **PASS** |
| **12** | Access dashboard or produce clear error message | `frontend/src/pages/LoginPage.tsx`<br>`frontend/src/auth/AuthContext.tsx` | Invalid credentials display alert; successful login routes to `/` | **PASS** |
| **13** | JWT contains user ID and expiry; no sensitive data | `backend/app/core/security.py` | `test_auth.py::test_jwt_payload_cleanliness` (payload has only `sub` and `exp`) | **PASS** |
| **14** | Send token to React frontend | `backend/app/schemas/research.py::TokenResponse` | Response `{"access_token": "...", "token_type": "bearer"}` delivered | **PASS** |
| **15** | Store and transmit token securely | `frontend/src/api/client.ts::tokenStore` | Token storage in memory/storage; CSRF/cookie option documented in M1 decision | **PASS** |
| **16** | Protected requests send Authorization header | `frontend/src/api/client.ts::request` | Transmitted via `Authorization: Bearer <token>` | **PASS** |
| **17** | FastAPI verifies token signature and expiry | `backend/app/api/deps.py::current_user` | `test_module1_flow.py` verifies authenticated access to `/auth/me` | **PASS** |
| **18** | Missing, invalid, or expired token denies access | `backend/app/api/deps.py::current_user` | `test_module1_flow.py` asserts 401 on tampered and missing tokens | **PASS** |
| **19** | Create research task when stock research starts | `backend/app/api/research.py::create_research` | `test_module1_flow.py` verifies `POST /research` returns 202 with `task_id` | **PASS** |
| **20** | Store task in Research Tasks table with user ID | `backend/app/models/entities.py::ResearchTask` | Database foreign key `user_id` enforced in PostgreSQL | **PASS** |
| **21** | Update task status as analysis workflow runs | `backend/app/services/research.py::execute_task` | Step progress logged across `plan`, `fundamental`, `technical`, `news`, `risk`, `verify`, `report` | **PASS** |
| **22** | Save report and mark task completed on finish | `backend/app/services/research.py::execute_task` | `test_module1_flow.py` asserts `detail["status"] == "completed"` and report generated | **PASS** |
| **23** | Endpoint returns only logged-in user research tasks | `backend/app/api/research.py::list_tasks` | `test_module1_flow.py` verifies user 1 sees task; user 2 sees empty `[]` | **PASS** |
| **24** | Display history in dashboard; open completed report | `frontend/src/pages/HomePage.tsx`<br>`frontend/src/pages/HistoryPage.tsx` | Table displays company, ticker, market, period, date, status, link to `/research/:id` | **PASS** |
| **25** | Create stock search field in React | `frontend/src/pages/HomePage.tsx` | Real-time debounced search input with loading indicator | **PASS** |
| **26** | Use validated ticker list (20 NSE large-caps) | `backend/app/data/universe.py::UNIVERSE`<br>`backend/app/api/stocks.py::search` | `test_stocks_api.py::test_search_requires_auth_and_finds_by_name_or_ticker` | **PASS** |
| **27** | Provide Add to Watchlist action | `frontend/src/pages/HomePage.tsx` | "Add to Watchlist" button triggers `POST /watchlist` | **PASS** |
| **28** | Send ticker to FastAPI, obtain user ID from session | `backend/app/api/workspace.py::post_watchlist` | User ID resolved via `current_user` dependency from JWT | **PASS** |
| **29** | Store in Saved Stocks table; prevent duplicates | `backend/app/models/entities.py::SavedStock` | `uq_saved_user_ticker` constraint returns 409 on duplicate | **PASS** |
| **30** | Retrieve and display logged-in user saved stocks | `backend/app/api/workspace.py::get_watchlist` | Sidebar displays user's watchlist with latest price and remove action | **PASS** |
| **31** | Provide Remove action and launch research | `frontend/src/pages/HomePage.tsx` | Inline trash icon calls `DELETE /watchlist/:ticker`; clicking row initiates research | **PASS** |
| **32** | Create controls for market and analysis period | `frontend/src/pages/PreferencesPage.tsx` | Dropdown controls for exchange (`NSE`, `BSE`, `NASDAQ`, `NYSE`) and period (`1mo`, `3mo`, `6mo`, `1y`, `5y`) | **PASS** |
| **33** | Load existing preferences when dashboard opens | `backend/app/api/workspace.py::get_preferences` | `test_module1_flow.py` verifies `GET /preferences` returns `{"market": "NSE", "analysis_period": "2y"}` | **PASS** |
| **34** | Allow user to change and save selections | `frontend/src/pages/PreferencesPage.tsx` | Form submission triggers `PUT /preferences` with toast feedback | **PASS** |
| **35** | Store preferences in PostgreSQL | `backend/app/models/entities.py::User` | Persisted in PostgreSQL `users.preferences` JSON column | **PASS** |
| **36** | Pass selected market and period to workflow | `backend/app/api/research.py::create_research` | `test_research_api.py::test_watchlist_and_preferences` verifies task inherits user preference | **PASS** |
| **37** | Validate data provider supports market and period | `backend/app/api/workspace.py`<br>`backend/app/api/research.py` | `test_module1_flow.py` confirms `BSE`, `NASDAQ`, `NYSE` rejected with 422 | **PASS** |
| **38** | User fills in form or clicks action in React | `frontend/src/pages/` | All user interactions mapped to typed client methods | **PASS** |
| **39** | React sends HTTP request to FastAPI endpoint | `frontend/src/api/client.ts` | Fetch wrapper routes to `/auth`, `/watchlist`, `/preferences`, `/research`, `/stocks` | **PASS** |
| **40** | FastAPI validates request and verifies auth | `backend/app/api/deps.py` | Pydantic schemas validate bodies; `current_user` dependency verifies JWT | **PASS** |
| **41** | FastAPI reads or updates PostgreSQL records | `backend/app/core/database.py` | SQLAlchemy 2.0 sessions manage transactions with commit/rollback | **PASS** |
| **42** | FastAPI returns response to React | `backend/app/schemas/research.py` | Pydantic response models guarantee typed schema contracts | **PASS** |
| **43** | React updates page to show result | `frontend/src/pages/` | React state hooks (`useState`, `useEffect`) update UI without full page reload | **PASS** |
| **44** | Set up React.js frontend and FastAPI backend | Root repository layout | `npm --prefix frontend run build` (157 kB bundle), Uvicorn server operational | **PASS** |
| **45** | Connect FastAPI to PostgreSQL | `backend/app/core/database.py` | Live PostgreSQL connection verified on socket `/tmp` | **PASS** |
| **46** | Create Users table and implement registration | `backend/alembic/versions/0004` | Table `public.users` active with UUID, email index, full name | **PASS** |
| **47** | Implement password hashing and login | `backend/app/core/security.py` | Argon2id verification with rate limiting (10 attempts/min) | **PASS** |
| **48** | Generate and verify JWT authentication tokens | `backend/app/core/security.py` | HMAC-SHA256 tokens verified across protected endpoints | **PASS** |
| **49** | Build protected user dashboard | `frontend/src/App.tsx`<br>`frontend/src/pages/HomePage.tsx` | Route guard `<Protected />` redirects unauthenticated visitors to `/login` | **PASS** |
| **50** | Create Research History and connect to Tasks | `backend/app/models/entities.py::ResearchTask` | History table populated directly from PostgreSQL tasks | **PASS** |
| **51** | Implement Saved Stocks and watchlist operations | `backend/app/models/entities.py::SavedStock` | CRUD operations verified with unique constraints and isolation | **PASS** |
| **52** | Add market and analysis-period preferences | `backend/app/api/workspace.py` | Market locked to NSE with validation; periods 1mo, 3mo, 6mo, 1y, 5y supported | **PASS** |
| **53** | Test complete registration-to-dashboard workflow | `test_module1_flow.py` | Automated end-to-end suite passing in 0.94s | **PASS** |

---

## Command Output Evidence

### End-to-End Module 1 Flow Test (`test_module1_flow.py`)
```
============================= test session starts ==============================
platform linux -- Python 3.14.8, pytest-9.2.0, pluggy-1.7.0
rootdir: /home/chandu/Projects/Work/infosys-springboard/backend
configfile: pytest.ini
collected 1 item

backend/tests/integration/test_module1_flow.py .                         [100%]
======================== 1 passed in 0.94s ========================
```

### Lookback Periods Test (`test_periods.py`)
```
============================= test session starts ==============================
platform linux -- Python 3.14.8, pytest-9.2.0, pluggy-1.7.0
rootdir: /home/chandu/Projects/Work/infosys-springboard/backend
configfile: pytest.ini
collected 5 items

backend/tests/integration/test_periods.py .....                          [100%]
======================== 5 passed in 1.75s ========================
```
