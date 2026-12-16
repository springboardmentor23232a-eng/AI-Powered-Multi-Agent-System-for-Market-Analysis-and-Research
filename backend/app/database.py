import uuid
from datetime import datetime, timezone
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from app.core.config import settings

connect_args = {"check_same_thread": False} if settings.database_url.startswith("sqlite") else {}
engine = create_engine(settings.database_url, pool_pre_ping=True, connect_args=connect_args)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

class Base(DeclarativeBase):
    pass

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def ensure_multi_watchlist_schema(target_engine=None):
    """Idempotently migrate existing saved_stocks records and constraints to support multiple watchlists."""
    eng = target_engine or engine
    insp = inspect(eng)
    if "saved_stocks" not in insp.get_table_names() or "watchlists" not in insp.get_table_names():
        return

    cols = {c["name"] for c in insp.get_columns("saved_stocks")}
    constraints = {c["name"] for c in insp.get_unique_constraints("saved_stocks") if c.get("name")}
    dialect = eng.dialect.name

    with eng.begin() as conn:
        if "watchlist_id" not in cols:
            conn.execute(text("ALTER TABLE saved_stocks ADD COLUMN watchlist_id VARCHAR(36)"))
            if dialect == "postgresql":
                conn.execute(text(
                    "ALTER TABLE saved_stocks ADD CONSTRAINT fk_saved_stocks_watchlist_id "
                    "FOREIGN KEY (watchlist_id) REFERENCES watchlists(id) ON DELETE CASCADE"
                ))

        if dialect == "postgresql":
            if "uq_user_ticker_market" in constraints:
                conn.execute(text("ALTER TABLE saved_stocks DROP CONSTRAINT IF EXISTS uq_user_ticker_market"))
            if "uq_watchlist_ticker_market" not in constraints:
                conn.execute(text(
                    "ALTER TABLE saved_stocks ADD CONSTRAINT uq_watchlist_ticker_market "
                    "UNIQUE (watchlist_id, ticker, market)"
                ))
        elif dialect == "sqlite" and "uq_user_ticker_market" in constraints:
            # SQLite cannot drop named unique constraints via ALTER TABLE; safely rebuild table preserving rows
            conn.execute(text("PRAGMA foreign_keys=OFF"))
            conn.execute(text("ALTER TABLE saved_stocks RENAME TO saved_stocks_legacy"))
            conn.execute(text(
                "CREATE TABLE saved_stocks ("
                "id VARCHAR(36) NOT NULL PRIMARY KEY, "
                "user_id VARCHAR(36) NOT NULL REFERENCES users(id) ON DELETE CASCADE, "
                "watchlist_id VARCHAR(36) REFERENCES watchlists(id) ON DELETE CASCADE, "
                "company_name VARCHAR(200) NOT NULL, "
                "ticker VARCHAR(32) NOT NULL, "
                "market VARCHAR(16) NOT NULL, "
                "created_at DATETIME NOT NULL, "
                "CONSTRAINT uq_watchlist_ticker_market UNIQUE (watchlist_id, ticker, market))"
            ))
            conn.execute(text(
                "INSERT INTO saved_stocks (id, user_id, watchlist_id, company_name, ticker, market, created_at) "
                "SELECT id, user_id, watchlist_id, company_name, ticker, market, created_at FROM saved_stocks_legacy"
            ))
            conn.execute(text("DROP TABLE saved_stocks_legacy"))
            conn.execute(text("CREATE INDEX IF NOT EXISTS ix_saved_stocks_user_id ON saved_stocks (user_id)"))
            conn.execute(text("CREATE INDEX IF NOT EXISTS ix_saved_stocks_watchlist_id ON saved_stocks (watchlist_id)"))
            conn.execute(text("PRAGMA foreign_keys=ON"))

        # Backfill orphaned saved_stocks records without a watchlist_id into a Default Watchlist per user
        orphan_users = conn.execute(
            text("SELECT DISTINCT user_id FROM saved_stocks WHERE watchlist_id IS NULL")
        ).fetchall()
        now_utc = datetime.now(timezone.utc)
        for (uid,) in orphan_users:
            existing_wl = conn.execute(
                text("SELECT id FROM watchlists WHERE user_id = :uid AND is_default = true LIMIT 1"),
                {"uid": uid},
            ).fetchone()
            if not existing_wl:
                existing_wl = conn.execute(
                    text("SELECT id FROM watchlists WHERE user_id = :uid ORDER BY created_at ASC LIMIT 1"),
                    {"uid": uid},
                ).fetchone()
            if existing_wl:
                wl_id = existing_wl[0]
            else:
                wl_id = str(uuid.uuid4())
                conn.execute(
                    text(
                        "INSERT INTO watchlists (id, user_id, name, is_default, created_at, updated_at) "
                        "VALUES (:id, :uid, :name, :is_default, :created_at, :updated_at)"
                    ),
                    {
                        "id": wl_id,
                        "uid": uid,
                        "name": "Default Watchlist",
                        "is_default": True,
                        "created_at": now_utc,
                        "updated_at": now_utc,
                    },
                )
            conn.execute(
                text("UPDATE saved_stocks SET watchlist_id = :wl_id WHERE user_id = :uid AND watchlist_id IS NULL"),
                {"wl_id": wl_id, "uid": uid},
            )


def ensure_multi_agent_research_schema(target_engine=None):
    """Idempotently ensure research_agent_executions exists and backfill legacy Fundamental-only research tasks."""
    import json
    eng = target_engine or engine
    insp = inspect(eng)
    tables = set(insp.get_table_names())
    if "research_tasks" not in tables or "research_agent_executions" not in tables:
        return

    dialect = eng.dialect.name
    cols = {c["name"]: c for c in insp.get_columns("research_tasks")}
    if dialect == "postgresql":
        # Widen research_tasks.status from VARCHAR(20) to VARCHAR(24) if needed for 'partially_completed'
        st_col = cols.get("status")
        if st_col is not None and getattr(st_col.get("type"), "length", 24) < 24:
            with eng.begin() as conn:
                conn.execute(text("ALTER TABLE research_tasks ALTER COLUMN status TYPE VARCHAR(24)"))

    with eng.begin() as conn:
        if "forecast_horizon" not in cols:
            conn.execute(text("ALTER TABLE research_tasks ADD COLUMN forecast_horizon INTEGER"))
        if "news_lookback_days" not in cols:
            conn.execute(text("ALTER TABLE research_tasks ADD COLUMN news_lookback_days INTEGER NOT NULL DEFAULT 30"))
        if "reporting_basis" not in cols:
            conn.execute(text("ALTER TABLE research_tasks ADD COLUMN reporting_basis VARCHAR(16) NOT NULL DEFAULT 'annual'"))
        if "supervisor_status" not in cols:
            conn.execute(text("ALTER TABLE research_tasks ADD COLUMN supervisor_status VARCHAR(24)"))
        if "supervisor_report" not in cols:
            conn.execute(text("ALTER TABLE research_tasks ADD COLUMN supervisor_report JSON"))
        if "supervisor_metadata" not in cols:
            conn.execute(text("ALTER TABLE research_tasks ADD COLUMN supervisor_metadata JSON"))

    exec_cols = {c["name"] for c in insp.get_columns("research_agent_executions")}
    with eng.begin() as conn:
        if "retry_count" not in exec_cols:
            conn.execute(text("ALTER TABLE research_agent_executions ADD COLUMN retry_count INTEGER NOT NULL DEFAULT 0"))

    with eng.begin() as conn:
        # Find legacy tasks with zero execution rows
        legacy_tasks = conn.execute(
            text(
                "SELECT t.id, t.user_id, t.status, t.created_at, t.completed_at "
                "FROM research_tasks t "
                "LEFT JOIN research_agent_executions e ON t.id = e.task_id "
                "WHERE e.id IS NULL"
            )
        ).fetchall()

        now_utc = datetime.now(timezone.utc)
        for task_id, user_id, task_status, created_at, completed_at in legacy_tasks:
            rep = conn.execute(
                text("SELECT summary, report_content FROM research_reports WHERE task_id = :tid LIMIT 1"),
                {"tid": task_id},
            ).fetchone()

            exec_status = task_status if task_status in ("completed", "failed", "in_progress", "pending") else "pending"
            summary_val = ""
            report_json = None
            err_msg = None

            if rep is not None:
                summary_val = rep[0] or ""
                raw_content = rep[1]
                if isinstance(raw_content, str):
                    try:
                        parsed = json.loads(raw_content)
                    except Exception:
                        parsed = None
                else:
                    parsed = raw_content
                if exec_status == "failed" and isinstance(parsed, dict) and parsed.get("error"):
                    err_msg = str(parsed["error"])
                elif exec_status == "completed" or (parsed and not (isinstance(parsed, dict) and parsed.get("status") == "failed")):
                    report_json = parsed
                    exec_status = "completed"

            # Convert dict back to JSON string for raw SQL parameter binding
            report_param = json.dumps(report_json) if report_json is not None else None

            conn.execute(
                text(
                    "INSERT INTO research_agent_executions "
                    "(id, task_id, user_id, agent_type, status, started_at, completed_at, summary, report_content, error_message, created_at, updated_at) "
                    "VALUES (:id, :tid, :uid, :atype, :st, :sat, :cat, :sum, :rc, :err, :crt, :upt)"
                ),
                {
                    "id": str(uuid.uuid4()),
                    "tid": task_id,
                    "uid": user_id,
                    "atype": "fundamental",
                    "st": exec_status,
                    "sat": created_at,
                    "cat": completed_at,
                    "sum": summary_val,
                    "rc": report_param,
                    "err": err_msg,
                    "crt": created_at or now_utc,
                    "upt": completed_at or created_at or now_utc,
                },
            )
