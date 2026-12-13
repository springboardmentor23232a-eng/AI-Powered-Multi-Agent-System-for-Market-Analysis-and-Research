"""Shows every table of backend/app.db with its columns, row count and the last 3 rows.
Read-only, so it is safe while the backend is running. The users table is listed but its rows are hidden
(emails and password hashes).   Run from the project folder:  python database\\show_db.py"""
import sqlite3
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT = HERE.parent / "backend" / "app.db"
HIDE_ROWS = {"users"}

db = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT
if not db.exists():
    sys.exit(f"Database file not found: {db}")
c = sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True)

tables = [r[0] for r in c.execute("select name from sqlite_master where type='table' and name not like 'sqlite_%' order by name")]
print(f"Database: {db.name}   Tables: {len(tables)}")
for name in tables:
    cols = [r[1] for r in c.execute(f"pragma table_info({name})")]
    n = c.execute(f"select count(*) from {name}").fetchone()[0]
    print(f"\n{name}  ({n} rows)\n  columns: {', '.join(cols)}")
    if name in HIDE_ROWS:
        print("  (rows hidden: personal data)")
        continue
    for row in c.execute(f"select * from {name} order by 1 desc limit 3"):
        print("   ", tuple(str(v)[:40] for v in row))
