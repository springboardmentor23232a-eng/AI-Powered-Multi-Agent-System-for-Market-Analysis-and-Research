"""Vercel entrypoint: one Python Function serves the whole FastAPI app (ASGI).

vercel.json rewrites /api/(.*) here; the app sees the original /api/... path, so its routes are the same as locally.
Only /tmp is writable on Vercel, so every cache a library keeps on disk is pointed there before anything imports it.
"""

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))  # `app` is the package backend/app

_TMP = Path(tempfile.gettempdir())  # /tmp on Vercel
YFINANCE_CACHE = _TMP / "py-yfinance"


def _point_caches_to_tmp() -> None:
    """Every on-disk cache goes under the temp folder: matplotlib's font cache, platformdirs/XDG caches, joblib, and a
    read-only home directory is replaced by the temp folder (libraries that write under ~ then write there)."""
    for var, sub in (("MPLCONFIGDIR", "matplotlib"), ("XDG_CACHE_HOME", ".cache"), ("XDG_CONFIG_HOME", ".config"),
                     ("JOBLIB_TEMP_FOLDER", "joblib")):
        os.environ.setdefault(var, str(_TMP / sub))
        Path(os.environ[var]).mkdir(parents=True, exist_ok=True)
    home = os.environ.get("HOME")
    if not home or not os.access(home, os.W_OK):
        os.environ["HOME"] = str(_TMP)
    YFINANCE_CACHE.mkdir(parents=True, exist_ok=True)


_point_caches_to_tmp()

# yfinance keeps three small SQLite caches (timezones, cookies, ISINs; peewee) under platformdirs' user cache folder.
# set_tz_cache_location moves all three (it calls yfinance.cache.set_cache_location); it must run before the first
# ticker is fetched, so before the app is imported.
import yfinance  # noqa: E402

yfinance.set_tz_cache_location(str(YFINANCE_CACHE))

from app.config import get_settings  # noqa: E402

get_settings().check_production_safety()  # fail at start-up, with a clear message, if production settings are unsafe

from app.main import app  # noqa: E402

__all__ = ["app"]
