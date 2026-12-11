"""
Module 5 — Task 6: Source URL & Publication Date Validation Utilities

- Allows only valid HTTP and HTTPS URLs.
- Rejects unsafe (javascript:, data:, file:) or malformed URLs.
- Normalizes publication dates while preserving timezone information.
- Never invents missing URLs or dates.
"""

from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Optional
from urllib.parse import urlparse


def validate_source_url(url: Optional[str]) -> Optional[str]:
    """
    Validates that `url` is a well-formed HTTP or HTTPS URL with a valid host.
    Returns the stripped original URL if valid, else None.
    """
    if not url or not isinstance(url, str):
        return None
    cleaned = url.strip()
    if not cleaned:
        return None
    try:
        parsed = urlparse(cleaned)
        if parsed.scheme.lower() not in ("http", "https"):
            return None
        if not parsed.netloc or any(ch.isspace() for ch in cleaned):
            return None
        return cleaned
    except Exception:
        return None


def normalize_publication_date(raw_date: Optional[str]) -> Optional[str]:
    """
    Normalizes a publication date string to ISO 8601 while preserving timezone
    information when present. Returns None if missing or unparseable.
    """
    if not raw_date or not isinstance(raw_date, str):
        return None
    s = raw_date.strip()
    if not s:
        return None

    # 1. Try ISO 8601
    try:
        iso_candidate = s[:-1] + "+00:00" if s.endswith("Z") else s
        dt = datetime.fromisoformat(iso_candidate)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        out = dt.isoformat()
        return out.replace("+00:00", "Z") if out.endswith("+00:00") else out
    except Exception:
        pass

    # 2. Try RFC 2822 (common in RSS/news feeds)
    try:
        dt = parsedate_to_datetime(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        out = dt.isoformat()
        return out.replace("+00:00", "Z") if out.endswith("+00:00") else out
    except Exception:
        return None
