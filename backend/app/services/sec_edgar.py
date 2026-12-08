"""Modular SEC EDGAR official US regulatory filings provider (free public API)."""
import os
from datetime import datetime, timezone

import httpx

from app.services.market_data import ProviderError
from app.services.news import Article

_TICKER_MAP_CACHE: dict[str, str] | None = None
MATERIAL_FORMS = {"10-K", "10-Q", "8-K"}


class SecEdgarProvider:
    name = "sec-edgar"

    def __init__(self, user_agent: str | None = None, timeout: float = 15.0):
        self.user_agent = user_agent or os.environ.get(
            "SEC_EDGAR_USER_AGENT",
            "VeritasEquityResearch/1.0 (research@veritas.local)",
        )
        self.timeout = timeout

    def _headers(self) -> dict[str, str]:
        return {"User-Agent": self.user_agent, "Accept": "application/json"}

    def _get_cik(self, ticker: str) -> str | None:
        global _TICKER_MAP_CACHE
        t = ticker.strip().upper()
        if _TICKER_MAP_CACHE is None:
            try:
                r = httpx.get(
                    "https://www.sec.gov/files/company_tickers.json",
                    headers=self._headers(),
                    timeout=self.timeout,
                )
                r.raise_for_status()
                data = r.json()
                _TICKER_MAP_CACHE = {
                    str(v["ticker"]).upper(): f"{int(v['cik_str']):010d}"
                    for v in data.values()
                    if isinstance(v, dict) and v.get("ticker") and v.get("cik_str") is not None
                }
            except (httpx.HTTPError, ValueError, KeyError) as exc:
                raise ProviderError(f"SEC EDGAR ticker lookup failed: {exc}") from exc
        return _TICKER_MAP_CACHE.get(t)

    def fetch_filings(self, ticker: str, limit: int = 8) -> list[Article]:
        cik = self._get_cik(ticker)
        if not cik:
            return []
        url = f"https://data.sec.gov/submissions/CIK{cik}.json"
        try:
            r = httpx.get(url, headers=self._headers(), timeout=self.timeout)
            r.raise_for_status()
            payload = r.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise ProviderError(f"SEC EDGAR submissions fetch failed: {exc}") from exc

        recent = ((payload.get("filings") or {}).get("recent")) or {}
        forms = recent.get("form") or []
        dates = recent.get("filingDate") or []
        accs = recent.get("accessionNumber") or []
        docs = recent.get("primaryDocument") or []
        descs = recent.get("primaryDocDescription") or []

        out: list[Article] = []
        cik_int = int(cik)
        for form, fdate, acc, doc, desc in zip(forms, dates, accs, docs, descs):
            if str(form).upper() not in MATERIAL_FORMS:
                continue
            acc_clean = str(acc).replace("-", "")
            filing_url = (
                f"https://www.sec.gov/Archives/edgar/data/{cik_int}/{acc_clean}/{doc}"
                if acc_clean and doc
                else f"https://www.sec.gov/edgar/browse/?CIK={cik}"
            )
            pub = None
            if fdate:
                try:
                    pub = datetime.strptime(str(fdate)[:10], "%Y-%m-%d").replace(tzinfo=timezone.utc)
                except ValueError:
                    pub = None
            label_desc = (desc or form).strip()
            title = f"SEC {form} Filing: {label_desc} ({ticker.upper()})"
            snippet = f"Official SEC {form} filing submitted on {fdate}."
            out.append(
                Article(
                    title=title,
                    url=filing_url,
                    published_at=pub,
                    snippet=snippet,
                    publisher="SEC EDGAR",
                )
            )
            if len(out) >= limit:
                break
        return out

