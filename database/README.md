# Database

EquityLens stores its data in a SQLite database.

- **File:** `backend/app.db`. The backend creates it automatically. It is not committed to Git (`*.db` is in `.gitignore`).
- **Definitions in code:** `backend/app/models.py`.
- **Exported structure:** `schema.sql` in this folder. It is generated from the running database with `export_schema.py` and contains no data.

## Tables

| Table | What it stores | Columns |
|---|---|---|
| `users` | Registered accounts. Passwords are stored as hashes. | user_id, full_name, email, password_hash, created_at |
| `user_preferences` | Default market and analysis period of each user. | user_id, market, analysis_period, updated_at |
| `saved_stocks` | The watchlist of each user. | saved_stock_id, user_id, ticker, company_name, market, created_at |
| `research_tasks` | One row for every research run: stock, market, period, status and times. | task_id, user_id, ticker, company_name, market, requested_period, status, created_at, completed_at |
| `agent_results` | The output of an agent for a task, with its status and any error. | result_id, task_id, agent_name, status, output_json, error_message, created_at |
| `research_reports` | The report of a task with its summary and limitations. | report_id, task_id, report_content, summary, limitations, created_at |
| `source_documents` | The data source used by a task: type, title, link, dates and a content hash. | source_id, task_id, source_type, title, source_url, published_at, retrieved_at, content_hash |

`agent_results`, `research_reports` and `source_documents` belong to a research task through `task_id`.

## How to look at the database

- **VS Code:** install the *SQLite Viewer* extension and click `backend/app.db`.
- **Terminal:** `python database\show_db.py` lists every table with its columns, row count and last rows. It is read-only and hides the rows of `users`.
- **Export the structure:** `python database\export_schema.py` writes `schema.sql`.
