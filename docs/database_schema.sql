-- Multi-Agent Stock Research Analyst: database structure (no data).
-- Written from the SQLAlchemy models in backend/app (database.py, fundamental_models.py, technical_models.py,
-- news_models.py, kaggle_fin_models.py). The application creates every table automatically on first start
-- (SQLite in Colab, PostgreSQL in Docker), so this file is documentation and is not needed to run the project.
-- SQLAlchemy creates missing tables but does not alter existing ones: if you start from an older app.db, delete it.
-- Types are shown in portable SQL. JSON columns are JSON in PostgreSQL and JSON text in SQLite.

-- ---------------------------------------------------------------- Accounts
CREATE TABLE users (
    user_id        INTEGER PRIMARY KEY,
    email          VARCHAR NOT NULL UNIQUE,
    full_name      VARCHAR NOT NULL,
    password_hash  VARCHAR NOT NULL,              -- bcrypt hash, never the password
    created_at     TIMESTAMP
);

CREATE TABLE user_preferences (
    pref_id           INTEGER PRIMARY KEY,
    user_id           INTEGER NOT NULL UNIQUE REFERENCES users(user_id),
    preferred_market  VARCHAR NOT NULL DEFAULT 'NSE',
    analysis_period   VARCHAR NOT NULL DEFAULT '1y',
    updated_at        TIMESTAMP
);

CREATE TABLE saved_stocks (                       -- watchlist
    saved_stock_id  INTEGER PRIMARY KEY,
    user_id         INTEGER NOT NULL REFERENCES users(user_id),
    ticker          VARCHAR NOT NULL,
    company_name    VARCHAR,
    market          VARCHAR NOT NULL,
    created_at      TIMESTAMP,
    CONSTRAINT uq_saved_user_ticker UNIQUE (user_id, ticker)
);
CREATE INDEX ix_saved_stocks_user_id ON saved_stocks (user_id);

-- ---------------------------------------------------------------- Research tasks, agent results, sources and reports (Modules 1, 7, 8)
CREATE TABLE research_tasks (
    task_id         INTEGER PRIMARY KEY,
    user_id         INTEGER NOT NULL REFERENCES users(user_id),
    ticker          VARCHAR NOT NULL,
    company_name    VARCHAR,
    market          VARCHAR NOT NULL,
    requested_period VARCHAR NOT NULL,
    status          VARCHAR,                      -- pending | processing | completed | failed
    error_message   TEXT,
    created_at      TIMESTAMP,
    completed_at    TIMESTAMP
);
CREATE INDEX ix_research_tasks_user_id ON research_tasks (user_id);

CREATE TABLE agent_results (                      -- one row per agent per task: supervisor, fundamental, technical, news, risk, report
    result_id      INTEGER PRIMARY KEY,
    task_id        INTEGER NOT NULL REFERENCES research_tasks(task_id),
    agent_name     VARCHAR NOT NULL,
    status         VARCHAR NOT NULL,              -- running | retrying | completed | unavailable
    output_json    JSON,                          -- {"output": ..., "meta": {attempts, duration_s, ...}}
    error_message  TEXT,                          -- why an agent is unavailable
    created_at     TIMESTAMP
);

CREATE TABLE source_documents (                   -- every source cited in a report
    source_id     INTEGER PRIMARY KEY,
    task_id       INTEGER NOT NULL REFERENCES research_tasks(task_id),
    source_type   VARCHAR NOT NULL,               -- market_data | financial_statements | news | official_filing
    title         VARCHAR NOT NULL,
    source_url    VARCHAR,
    published_at  TIMESTAMP,
    retrieved_at  TIMESTAMP,
    content_hash  VARCHAR
);

CREATE TABLE research_reports (                   -- Markdown copy of the report, summary and limitations
    report_id       INTEGER PRIMARY KEY,
    task_id         INTEGER NOT NULL REFERENCES research_tasks(task_id),
    report_content  TEXT NOT NULL,
    summary         TEXT,
    limitations     TEXT,
    created_at      TIMESTAMP
);
CREATE INDEX ix_research_reports_task_id ON research_reports (task_id);

-- ---------------------------------------------------------------- Market data (Module 1)
CREATE TABLE price_bars (                         -- daily OHLCV from Yahoo Finance ('yahoo') or the Kaggle dataset ('kaggle')
    bar_id        INTEGER PRIMARY KEY,
    symbol        VARCHAR NOT NULL,
    market        VARCHAR NOT NULL,
    trade_date    DATE NOT NULL,
    open          FLOAT NOT NULL,
    high          FLOAT NOT NULL,
    low           FLOAT NOT NULL,
    close         FLOAT NOT NULL,
    volume        BIGINT NOT NULL,
    source        VARCHAR NOT NULL,
    retrieved_at  TIMESTAMP,
    CONSTRAINT uq_bar_symbol_date_source UNIQUE (symbol, trade_date, source)
);
CREATE INDEX ix_bar_symbol_date ON price_bars (symbol, trade_date);

CREATE TABLE market_data_audit (                  -- one row per retrieval: source, counts, warnings, content hash
    audit_id        INTEGER PRIMARY KEY,
    user_id         INTEGER REFERENCES users(user_id),
    symbol          VARCHAR NOT NULL,
    endpoint        VARCHAR NOT NULL,
    source          VARCHAR,
    status          VARCHAR NOT NULL,             -- live | stored | error
    rows_received   INTEGER,
    rows_returned   INTEGER,
    warnings        JSON,
    content_hash    VARCHAR,
    error_message   TEXT,
    retrieved_at    TIMESTAMP
);
CREATE INDEX ix_market_data_audit_user_id ON market_data_audit (user_id);

-- ---------------------------------------------------------------- Module 3: Fundamental analysis
CREATE TABLE fundamental_snapshots (
    snapshot_id   INTEGER PRIMARY KEY,
    user_id       INTEGER NOT NULL REFERENCES users(user_id),
    symbol        VARCHAR NOT NULL,
    market        VARCHAR NOT NULL,
    company_name  VARCHAR,
    source        VARCHAR NOT NULL,
    content_hash  VARCHAR,
    raw_json      JSON NOT NULL,                  -- statements exactly as retrieved
    report_json   JSON NOT NULL,                  -- analysis produced from raw_json
    retrieved_at  TIMESTAMP
);
CREATE INDEX ix_fundamental_snapshots_user_id ON fundamental_snapshots (user_id);
CREATE INDEX ix_fundamental_snapshots_symbol ON fundamental_snapshots (symbol);

CREATE TABLE kaggle_financials (                  -- Kaggle financial-statements dataset (fallback source)
    id          INTEGER PRIMARY KEY,
    company     VARCHAR NOT NULL,
    company_key VARCHAR NOT NULL,                 -- normalised name used for lookups
    category    VARCHAR,
    year        INTEGER NOT NULL,
    data        JSON NOT NULL,                    -- mapped standard fields
    raw         JSON NOT NULL,                    -- the original CSV row, unchanged
    dataset     VARCHAR NOT NULL,                 -- Kaggle slug
    multiplier  FLOAT NOT NULL DEFAULT 1.0,
    loaded_at   TIMESTAMP,
    CONSTRAINT uq_kaggle_company_year UNIQUE (company_key, year)
);
CREATE INDEX ix_kaggle_financials_company_key ON kaggle_financials (company_key);

-- ---------------------------------------------------------------- Module 4: Technical analysis
CREATE TABLE technical_analyses (
    analysis_id   INTEGER PRIMARY KEY,
    user_id       INTEGER NOT NULL REFERENCES users(user_id),
    symbol        VARCHAR NOT NULL,
    market        VARCHAR NOT NULL,
    period        VARCHAR NOT NULL,
    as_of         VARCHAR NOT NULL,               -- date of the latest price used
    verdict       VARCHAR NOT NULL,
    source        VARCHAR NOT NULL,
    content_hash  VARCHAR,
    summary_json  JSON NOT NULL,
    created_at    TIMESTAMP
);
CREATE INDEX ix_technical_analyses_user_id ON technical_analyses (user_id);
CREATE INDEX ix_technical_analyses_symbol ON technical_analyses (symbol);

-- ---------------------------------------------------------------- Module 5: News and sentiment
CREATE TABLE news_analyses (
    analysis_id    INTEGER PRIMARY KEY,
    user_id        INTEGER NOT NULL REFERENCES users(user_id),
    symbol         VARCHAR NOT NULL,
    market         VARCHAR NOT NULL,
    company        VARCHAR,
    window_days    INTEGER NOT NULL,
    overall_label  VARCHAR NOT NULL,
    score          INTEGER,
    total_items    INTEGER NOT NULL DEFAULT 0,
    content_hash   VARCHAR,
    report_json    JSON NOT NULL,                 -- items, links, dates, labels
    created_at     TIMESTAMP
);
CREATE INDEX ix_news_analyses_user_id ON news_analyses (user_id);
CREATE INDEX ix_news_analyses_symbol ON news_analyses (symbol);
