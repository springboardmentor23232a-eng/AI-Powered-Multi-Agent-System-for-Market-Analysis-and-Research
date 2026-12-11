"""
Module 5 — Task 2: Official Company Announcement Providers

Retrieves official corporate announcements and regulatory filings from permitted sources:
1. NSE/BSE India corporate announcements (for .NS / .BO equities)
2. SEC EDGAR submissions API (for US equities)
"""

from abc import ABC, abstractmethod
from datetime import datetime, timedelta, timezone
from typing import List, Dict, Any, Optional
import logging
import os
import httpx

from app.core.cache import market_cache
from app.agents.news_sentiment.providers import NewsProviderError

logger = logging.getLogger("uvicorn.error")


class BaseAnnouncementProvider(ABC):
    name: str = "base_announcement"

    @abstractmethod
    def fetch_announcements(
        self,
        ticker: str,
        company_name: str,
        days: int = 30,
        limit: int = 20,
    ) -> List[Dict[str, Any]]:
        raise NotImplementedError


class NSEBSEAnnouncementProvider(BaseAnnouncementProvider):
    """
    Retrieves official corporate announcements from NSE India for .NS tickers.
    """
    name = "nse_india"
    NSE_HOME = "https://www.nseindia.com"
    NSE_ANN_URL = "https://www.nseindia.com/api/corporate-announcements"

    def __init__(self, timeout: float = 10.0):
        self.timeout = timeout

    def fetch_announcements(
        self,
        ticker: str,
        company_name: str,
        days: int = 30,
        limit: int = 20,
    ) -> List[Dict[str, Any]]:
        clean = ticker.strip().upper()
        symbol = clean.replace(".NS", "").replace(".BO", "")
        end_dt = datetime.now(timezone.utc).date()
        start_dt = end_dt - timedelta(days=days)

        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": "en-US,en;q=0.9",
            "Referer": "https://www.nseindia.com/companies-listing/corporate-filings-announcements",
        }

        try:
            with httpx.Client(timeout=self.timeout, headers=headers, follow_redirects=True) as client:
                # Warm up session cookies
                client.get(self.NSE_HOME)
                resp = client.get(
                    self.NSE_ANN_URL,
                    params={
                        "index": "equities",
                        "symbol": symbol,
                        "from_date": start_dt.strftime("%d-%m-%Y"),
                        "to_date": end_dt.strftime("%d-%m-%Y"),
                    },
                )
        except httpx.TimeoutException as exc:
            raise NewsProviderError(f"NSE announcements request timed out after {self.timeout}s.") from exc
        except httpx.RequestError as exc:
            raise NewsProviderError(f"NSE announcements network error: {exc}") from exc

        if resp.status_code != 200:
            raise NewsProviderError(f"NSE announcements API returned HTTP {resp.status_code}.")

        raw = resp.json()
        if not isinstance(raw, list):
            return []

        items: List[Dict[str, Any]] = []
        for row in raw:
            if not isinstance(row, dict):
                continue
            title = (row.get("desc") or row.get("subject") or "").strip()
            att_file = (row.get("attchmntFile") or "").strip()
            if not title:
                continue
            source_url = (
                f"https://www.nseindia.com{att_file}" if att_file.startswith("/") else att_file
            ) or "https://www.nseindia.com/companies-listing/corporate-filings-announcements"

            pub_raw = (row.get("an_dt") or row.get("exchdisstime") or "").strip()
            pub_iso = None
            for fmt in ("%d-%b-%Y %H:%M:%S", "%d-%m-%Y %H:%M:%S", "%d-%b-%Y"):
                try:
                    dt = datetime.strptime(pub_raw, fmt).replace(tzinfo=timezone.utc)
                    pub_iso = dt.isoformat().replace("+00:00", "Z")
                    break
                except Exception:
                    continue

            items.append({
                "title": title,
                "description": (row.get("attchmntText") or "").strip() or None,
                "publishing_organization": "National Stock Exchange of India (NSE)",
                "published_at": pub_iso or pub_raw or None,
                "source_url": source_url,
                "form_type": (row.get("desc") or "").strip(),
            })

        return items[: max(limit * 2, limit)]


class SECSubmissionsProvider(BaseAnnouncementProvider):
    """
    Retrieves official regulatory filings (8-K, 10-Q, 10-K, DEF 14A, Form 4)
    from the SEC EDGAR public submissions API for US equities.
    """
    name = "sec_edgar"
    TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
    SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik}.json"

    def __init__(self, timeout: float = 10.0):
        self.timeout = timeout
        self.user_agent = os.getenv("SEC_USER_AGENT", "SAI-ANALYSIS/1.0 (research@sai-analysis.local)")

    def fetch_announcements(
        self,
        ticker: str,
        company_name: str,
        days: int = 30,
        limit: int = 20,
    ) -> List[Dict[str, Any]]:
        clean = ticker.strip().upper()
        headers = {"User-Agent": self.user_agent, "Accept": "application/json"}

        try:
            def _fetch_tickers_map():
                with httpx.Client(timeout=self.timeout, headers=headers) as client:
                    t_resp = client.get(self.TICKERS_URL)
                    if t_resp.status_code != 200:
                        raise NewsProviderError(f"SEC company_tickers returned HTTP {t_resp.status_code}.")
                    raw_map = t_resp.json()
                    return {
                        str(entry.get("ticker", "")).upper(): str(entry["cik_str"]).zfill(10)
                        for entry in raw_map.values()
                        if isinstance(entry, dict) and entry.get("ticker") and entry.get("cik_str")
                    }

            ticker_to_cik = market_cache.get_or_compute("sec:ticker_to_cik", 3600.0, _fetch_tickers_map)
            cik_str = ticker_to_cik.get(clean)
            if not cik_str:
                return []

            def _fetch_submissions():
                with httpx.Client(timeout=self.timeout, headers=headers) as client:
                    s_resp = client.get(self.SUBMISSIONS_URL.format(cik=cik_str))
                    if s_resp.status_code != 200:
                        raise NewsProviderError(f"SEC submissions returned HTTP {s_resp.status_code}.")
                    return s_resp.json()

            sub_data = market_cache.get_or_compute(f"sec:sub:{cik_str}", 300.0, _fetch_submissions)
        except httpx.TimeoutException as exc:
            raise NewsProviderError(f"SEC EDGAR request timed out after {self.timeout}s.") from exc
        except httpx.RequestError as exc:
            raise NewsProviderError(f"SEC EDGAR network error: {exc}") from exc

        recent = (sub_data.get("filings") or {}).get("recent") or {}
        forms = recent.get("form") or []
        dates = recent.get("filingDate") or []
        acc_nums = recent.get("accessionNumber") or []
        prim_docs = recent.get("primaryDocument") or []
        descs = recent.get("primaryDocDescription") or []

        items: List[Dict[str, Any]] = []
        cik_int = str(int(cik_str))
        for i in range(min(len(forms), 100)):
            form = str(forms[i] or "").strip()
            f_date = str(dates[i] or "").strip()
            acc = str(acc_nums[i] or "").strip()
            doc = str(prim_docs[i] or "").strip() if i < len(prim_docs) else ""
            desc = str(descs[i] or "").strip() if i < len(descs) else ""

            if not form or not acc:
                continue

            acc_nodash = acc.replace("-", "")
            url = (
                f"https://www.sec.gov/Archives/edgar/data/{cik_int}/{acc_nodash}/{doc}"
                if doc
                else f"https://www.sec.gov/Archives/edgar/data/{cik_int}/{acc_nodash}"
            )
            pub_iso = f"{f_date}T00:00:00Z" if len(f_date) == 10 else f_date

            items.append({
                "title": f"SEC Form {form}: {desc or 'Official Regulatory Filing'}",
                "description": desc or f"Official {form} filing submitted to U.S. SEC EDGAR.",
                "publishing_organization": "U.S. Securities and Exchange Commission (SEC EDGAR)",
                "published_at": pub_iso,
                "source_url": url,
                "form_type": form,
            })

        return items[: max(limit * 2, limit)]


class AnnouncementProviderRegistry:
    """
    Routes Indian equities (.NS/.BO) to NSE/BSE provider and US equities to SEC EDGAR.
    """

    def __init__(
        self,
        indian_provider: Optional[BaseAnnouncementProvider] = None,
        us_provider: Optional[BaseAnnouncementProvider] = None,
    ):
        self.indian_provider = indian_provider or NSEBSEAnnouncementProvider()
        self.us_provider = us_provider or SECSubmissionsProvider()

    def retrieve(
        self,
        ticker: str,
        company_name: str,
        days: int = 30,
        limit: int = 20,
    ) -> tuple[List[Dict[str, Any]], str]:
        clean = ticker.strip().upper()
        if clean.endswith(".NS") or clean.endswith(".BO"):
            items = self.indian_provider.fetch_announcements(clean, company_name, days=days, limit=limit)
            return items, self.indian_provider.name
        items = self.us_provider.fetch_announcements(clean, company_name, days=days, limit=limit)
        return items, self.us_provider.name
