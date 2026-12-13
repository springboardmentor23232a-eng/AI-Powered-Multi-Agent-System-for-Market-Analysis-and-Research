"""Writes the real table definitions of backend/app.db to database/schema.sql.
Structure only: no rows, no personal data. Run from the project folder:  python database\\export_schema.py"""
import sqlite3
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DB = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE.parent / "backend" / "app.db"
if not DB.exists():
    sys.exit(f"Database file not found: {DB}")

con = sqlite3.connect(DB.resolve().as_uri() + "?mode=ro", uri=True)       # read-only
rows = con.execute(
    "select type, name, sql from sqlite_master where sql is not null and name not like 'sqlite_%' "
    "order by case type when 'table' then 0 else 1 end, name"
).fetchall()

lines = ["-- Table definitions exported from backend/app.db (structure only, no data).", ""]
for _kind, _name, sql in rows:
    lines += [sql.strip() + ";", ""]
(HERE / "schema.sql").write_text("\n".join(lines), encoding="utf-8")
print(f"Wrote {HERE / 'schema.sql'} with {len(rows)} definitions")
