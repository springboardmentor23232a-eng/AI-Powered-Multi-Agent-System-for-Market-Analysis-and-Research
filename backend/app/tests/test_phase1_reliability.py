"""Focused Phase 1 reliability tests: script keys, LLM telemetry, evaluation metrics,
zero-value financials, Bollinger Bands, watchlist quote transparency, and SEC EDGAR filings."""

import importlib.util
import json
import math
from pathlib import Path
import statistics

import pandas as pd

from app.agents import llm_client
from app.agents.fundamental_agent import run_fundamental_analysis
from app.agents.technical_agent import _TechnicalLLMOutput
from app.config import Settings
from app.routers import watchlist as watchlist_router
from app.services import financial_service, news_service
from app.services.evaluation_service import compute_evaluation_metrics
from app.services.stock_service import MarketDataError
from app.tests.conftest import make_synthetic_ohlcv_df
from app.tests.test_agents_and_langgraph import _synthetic_financials, _synthetic_quote
from app.utils.indicators import compute_technical_indicators

_SCRIPT_PATH = Path(__file__).resolve().parents[2] / "test_openai_connection.py"


def _load_connection_script():
    spec = importlib.util.spec_from_file_location("stock_analyst_connection_script", _SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class _ScriptSettings:
    llm_base_url = ""
    llm_model = "gpt-4o-mini"
    is_placeholder_llm_key = False
    has_llm_key = True

    @staticmethod
    def cache_clear():
        return None


def _script_settings_provider():
    return _ScriptSettings()


_script_settings_provider.cache_clear = lambda: None


def test_connection_script_maps_real_result_dict_keys(monkeypatch, capsys):
    script = _load_connection_script()
    monkeypatch.setattr(script, "get_settings", _script_settings_provider)
    monkeypatch.setattr(
        script,
        "check_llm_connectivity",
        lambda: {
            "configured": True,
            "reachable": False,
            "model": "gpt-4o-mini",
            "duration_ms": 123.4,
            "error_category": "connection_error",
            "error": "Simulated network failure",
        },
    )

    assert script.main() == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "API_CONNECTION_FAILED"
    assert payload["reachable"] is False
    assert payload["latency_ms"] == 123.4
    assert payload["error_category"] == "connection_error"
    assert payload["error_message"] == "Simulated network failure"
    assert payload["provider"] == "openai"


def test_connection_script_success_payload(monkeypatch, capsys):
    script = _load_connection_script()
    monkeypatch.setattr(script, "get_settings", _script_settings_provider)
    monkeypatch.setattr(
        script,
        "check_llm_connectivity",
        lambda: {
            "configured": True,
            "reachable": True,
            "model": "gpt-4o-mini",
            "duration_ms": 42.0,
            "error_category": None,
            "error": None,
        },
    )

    assert script.main() == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "SUCCESS"
    assert payload["reachable"] is True
    assert payload["latency_ms"] == 42.0
    assert payload["error_category"] is None
    assert payload["error_message"].startswith("Successfully connected")


def test_preflight_failure_reports_not_run_schema_status(monkeypatch):
    class AuthenticationError(Exception):
        pass

    class _BadAuthLLM:
        def invoke(self, _messages):
            raise AuthenticationError("Error code: 401 - Incorrect API key provided")

    monkeypatch.setattr(
        llm_client,
        "get_settings",
        lambda: Settings(
            _env_file=None,
            openai_api_key="sk-invalid-key",
            llm_model="gpt-4o-mini",
            llm_verify_connectivity=True,
        ),
    )
    monkeypatch.setattr(llm_client, "get_chat_llm", lambda **_kwargs: _BadAuthLLM())

    preflight = llm_client.check_llm_connectivity()
    assert preflight["reachable"] is False
    assert preflight["error_category"] == "authentication_error"

    out = run_fundamental_analysis(
        "AAPL",
        _synthetic_quote("AAPL").model_dump(),
        _synthetic_financials("AAPL").model_dump(),
        preflight_status=preflight,
    )
    assert out.execution_mode == "DETERMINISTIC_FALLBACK"
    # Structured output never ran, so it must not be reported as VALIDATED.
    assert out.schema_validation_status == "NOT_RUN"


def test_persistent_validation_failure_reports_validation_failed(monkeypatch):
    class _AlwaysInvalidStructured:
        def invoke(self, _messages):
            return {"unexpected_field": True}

    class _FakeLLM:
        def with_structured_output(self, _schema):
            return _AlwaysInvalidStructured()

    monkeypatch.setattr(
        llm_client,
        "get_settings",
        lambda: Settings(
            _env_file=None,
            openai_api_key="sk-valid-shape",
            llm_model="gpt-4o-mini",
            llm_max_retries=1,
            llm_verify_connectivity=False,
        ),
    )
    monkeypatch.setattr(llm_client, "get_chat_llm", lambda **_kwargs: _FakeLLM())

    res = llm_client.invoke_structured_llm(_TechnicalLLMOutput, "System prompt", {"ticker": "AAPL"})
    assert res.mode == "DETERMINISTIC_FALLBACK"
    assert res.validation_status == "VALIDATION_FAILED"
    assert res.error_category == "validation_error"
    assert res.retries_used == 1


def test_evaluation_metrics_tolerance_rounding_drift_and_nan_handling():
    agent_outputs = {
        "fundamental": {
            "status": "completed",
            "financial_metrics": {
                "revenue": 1_000_000.0,
                "net_income": 250_000.0,
                # 4-dp rounding drift relative to the exact 0.25 ratio
                "profit_margin": 0.2499,
            },
        },
        "technical": {
            "status": "completed",
            "indicator_values": {
                "macd": 1.2345,
                "macd_signal": 0.9876,
                # Exact difference is 0.2469; stored histogram carries 4-dp rounding drift
                "macd_histogram": 0.2470,
            },
        },
        "risk": {
            "status": "completed",
            "risk_score": 62,
            "risk_factors": [
                {"score_contribution": 30.0},
                {"score_contribution": 25.0},
                {"score_contribution": 7.0},
                {"score_contribution": float("nan")},
            ],
        },
        "news": {"status": "completed"},
    }
    metrics = compute_evaluation_metrics(
        agent_outputs=agent_outputs,
        report_content={"generation_mode": "deterministic_fallback", "agent_execution_modes": {}},
        sources=[],
        retry_counts={},
        workflow_warnings=[],
        response_time_seconds=1.5,
    )
    assert metrics["calculation_accuracy_pct"] == 100.0
    assert metrics["calculation_checks"] == "3/3 verified"


def test_evaluation_metrics_skip_nan_inputs_instead_of_failing_checks():
    agent_outputs = {
        "fundamental": {
            "status": "completed",
            "financial_metrics": {
                "revenue": float("nan"),
                "net_income": 250_000.0,
                "profit_margin": 0.25,
            },
        },
        "technical": {"status": "completed", "indicator_values": {}},
        "risk": {
            "status": "completed",
            "risk_score": 55,
            "risk_factors": [{"score_contribution": float("nan")}],
        },
        "news": {"status": "completed"},
    }
    metrics = compute_evaluation_metrics(
        agent_outputs=agent_outputs,
        report_content={},
        sources=[],
        retry_counts={},
        workflow_warnings=[],
        response_time_seconds=0.5,
    )
    # NaN inputs make the checks unverifiable, not failed.
    assert metrics["calculation_accuracy_pct"] == 100.0
    assert metrics["calculation_checks"] == "N/A"


def test_evaluation_metrics_flags_genuinely_wrong_margin():
    agent_outputs = {
        "fundamental": {
            "status": "completed",
            "financial_metrics": {
                "revenue": 1_000_000.0,
                "net_income": 250_000.0,
                "profit_margin": 0.5,
            },
        },
        "technical": {"status": "completed", "indicator_values": {}},
        "risk": {"status": "completed", "risk_factors": []},
        "news": {"status": "completed"},
    }
    metrics = compute_evaluation_metrics(
        agent_outputs=agent_outputs,
        report_content={},
        sources=[],
        retry_counts={},
        workflow_warnings=[],
        response_time_seconds=0.2,
    )
    assert metrics["calculation_accuracy_pct"] == 0.0
    assert metrics["calculation_checks"] == "0/1 verified"


class _ZeroValueTicker:
    """yfinance stub returning provider values where legitimate 0.0 must survive."""

    def __init__(self):
        self._info = {
            "longName": "Zero Margin Corp",
            "currency": "USD",
            "financialCurrency": "USD",
            "marketCap": 1_000_000_000.0,
            "currentPrice": 10.0,
            "trailingEps": 2.5,
            "bookValue": 4.0,
            "profitMargins": 0.0,
            "returnOnEquity": 0.0,
            "returnOnAssets": 0.0,
            "priceToBook": 0.0,
            "revenueGrowth": 0.0,
            "earningsGrowth": 0.0,
            "debtToEquity": 0.0,
            "operatingCashflow": 0.0,
            "freeCashflow": 0.0,
            "totalRevenue": 0.0,
            "netIncomeToCommon": 500_000_000.0,
            "totalDebt": 0.0,
        }
        self.financials = pd.DataFrame()
        self.balance_sheet = pd.DataFrame()
        self.cashflow = pd.DataFrame()

    @property
    def info(self):
        return self._info


def test_financial_service_preserves_legitimate_zero_values(monkeypatch):
    monkeypatch.setattr(financial_service.yf, "Ticker", lambda _symbol: _ZeroValueTicker())

    res = financial_service.get_stock_financials("AAPL", market="US", include_peers=False)

    # Provider zeros must not be discarded, recomputed into other values, or dropped to None.
    assert res.profit_margin == 0.0
    assert res.roe == 0.0
    assert res.roa == 0.0
    assert res.pb_ratio == 0.0
    assert res.revenue_growth_yoy == 0.0
    assert res.net_income_growth_yoy == 0.0
    assert res.revenue == 0.0
    assert res.operating_cash_flow == 0.0
    assert res.free_cash_flow == 0.0
    assert res.debt_to_equity == 0.0
    # P/E is absent from provider info (no trailingPE), so it is computed from price/EPS.
    assert res.pe_ratio == 4.0
    # None of the preserved zeros may be reported as missing data.
    for key in (
        "profit_margin",
        "roe",
        "roa",
        "pb_ratio",
        "revenue_growth_yoy",
        "net_income_growth_yoy",
        "revenue",
        "operating_cash_flow",
        "free_cash_flow",
        "debt_to_equity",
    ):
        assert key not in res.missing_data


def test_bollinger_bands_use_sample_std_of_last_twenty_closes():
    df = make_synthetic_ohlcv_df(days=220)
    latest = compute_technical_indicators(df)["latest"]

    window = df["close"].astype(float).tail(20)
    ref_middle = float(window.mean())
    ref_std = statistics.stdev(window)  # sample std (n-1), matching ddof=1

    assert latest["bb_middle"] is not None
    assert math.isclose(latest["bb_middle"], round(ref_middle, 4), abs_tol=1e-3)
    assert math.isclose(
        latest["bb_upper"], round(ref_middle + 2.0 * ref_std, 4), abs_tol=1e-3
    )
    assert math.isclose(
        latest["bb_lower"], round(ref_middle - 2.0 * ref_std, 4), abs_tol=1e-3
    )
    # Symmetry around the middle band.
    assert math.isclose(
        (latest["bb_upper"] - latest["bb_middle"]),
        (latest["bb_middle"] - latest["bb_lower"]),
        abs_tol=1e-3,
    )


def test_watchlist_quote_failures_are_reported_not_swallowed(client, auth_headers, monkeypatch):
    def _failing_quote(_ticker, market=None):
        raise MarketDataError("Simulated market data outage")

    monkeypatch.setattr(watchlist_router, "get_stock_quote", _failing_quote)

    added = client.post(
        "/api/watchlist", json={"ticker": "AAPL"}, headers=auth_headers
    )
    assert added.status_code == 201
    body = added.json()
    assert body["quote_status"] == "unavailable"
    assert "Simulated market data outage" in (body["quote_error"] or "")
    assert body["latest_price"] is None

    listed = client.get("/api/watchlist", headers=auth_headers)
    assert listed.status_code == 200
    item = listed.json()["items"][0]
    assert item["quote_status"] == "unavailable"
    assert "Simulated market data outage" in (item["quote_error"] or "")
    assert item["latest_price"] is None

    skipped = client.get("/api/watchlist?include_quotes=false", headers=auth_headers)
    assert skipped.status_code == 200
    quiet = skipped.json()["items"][0]
    assert quiet["quote_status"] == "skipped"
    assert quiet["quote_error"] is None


def test_watchlist_quote_success_reports_ok(client, auth_headers, monkeypatch):
    quote = _synthetic_quote("AAPL")
    monkeypatch.setattr(watchlist_router, "get_stock_quote", lambda _t, market=None: quote)

    added = client.post(
        "/api/watchlist", json={"ticker": "AAPL"}, headers=auth_headers
    )
    assert added.status_code == 201
    body = added.json()
    assert body["quote_status"] == "ok"
    assert body["quote_error"] is None
    assert body["latest_price"] == 195.0
    assert body["currency"] == "USD"


class _EdgarResponse:
    text = ""

    def raise_for_status(self):
        return None

    @staticmethod
    def json():
        return {
            "filings": {
                "recent": {
                    "form": ["10-K", "8-K", "10-Q"],
                    "filingDate": ["2026-12-01", "2026-11-15", "2026-10-30"],
                    "accessionNumber": [
                        "0000320193-26-000001",
                        "0000320193-26-000002",
                        "0000320193-26-000003",
                    ],
                    "primaryDocument": ["a10k.htm", "a8k.htm", "a10q.htm"],
                }
            }
        }


class _EdgarClient:
    def __init__(self, *args, **kwargs):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def get(self, *_args, **_kwargs):
        return _EdgarResponse()


class _CikTicker:
    def __init__(self, cik):
        self._cik = cik

    @property
    def info(self):
        return {"cik": self._cik}

    news = []


def test_sec_filings_fetched_from_edgar_submissions(monkeypatch):
    monkeypatch.setattr(news_service.yf, "Ticker", lambda _s: _CikTicker("0000320193"))
    monkeypatch.setattr(news_service.httpx, "Client", _EdgarClient)

    filings, limitations = news_service._fetch_sec_filings("AAPL", limit=6)
    assert limitations == []
    assert len(filings) == 3
    newest = filings[0]
    assert newest["filing_type"] == "10-K"
    assert newest["published_at"] == "2026-12-01T00:00:00+00:00"
    assert newest["source"] == "SEC EDGAR"
    assert newest["is_official_announcement"] is True
    assert newest["url"] == (
        "https://www.sec.gov/Archives/edgar/data/320193/000032019326000001/a10k.htm"
    )
    # Newest-first ordering across returned filings.
    assert filings[0]["published_at"] >= filings[1]["published_at"] >= filings[2]["published_at"]


def test_sec_filings_missing_cik_reports_limitation(monkeypatch):
    monkeypatch.setattr(news_service.yf, "Ticker", lambda _s: _CikTicker(None))
    monkeypatch.setattr(news_service.httpx, "Client", _EdgarClient)

    filings, limitations = news_service._fetch_sec_filings("AAPL")
    assert filings == []
    assert len(limitations) == 1
    assert "CIK" in limitations[0]


def test_sec_filings_skipped_for_indian_symbols_without_network(monkeypatch):
    class _ExplodingClient:
        def __init__(self, *_args, **_kwargs):
            raise AssertionError("EDGAR client must not be created for NSE/BSE tickers")

    monkeypatch.setattr(news_service.httpx, "Client", _ExplodingClient)

    filings, limitations = news_service._fetch_sec_filings("RELIANCE.NS")
    assert filings == []
    assert limitations == []


def test_fetch_company_news_surfaces_edgar_announcements_and_limitations(monkeypatch):
    monkeypatch.setattr(news_service.yf, "Ticker", lambda _s: _CikTicker("0000320193"))
    monkeypatch.setattr(news_service.httpx, "Client", _EdgarClient)

    bundle = news_service.fetch_company_news("AAPL", company_name="Apple Inc.", market="NASDAQ")
    assert bundle["ticker"] == "AAPL"
    assert bundle["articles"] == []  # RSS payloads are unavailable in this stubbed environment
    assert bundle["announcements"], "SEC EDGAR announcements must still be surfaced"
    assert all(a["source"] == "SEC EDGAR" for a in bundle["announcements"])
    assert not any("SEC filings unavailable" in item for item in bundle["limitations"])


def test_placeholder_or_missing_news_api_key_reports_clear_limitation_and_redacts(monkeypatch):
    placeholder_cfg = Settings(
        _env_file=None,
        news_api_key="your_news_api_key_here",
    )
    assert placeholder_cfg.is_placeholder_news_api_key is True
    assert placeholder_cfg.has_news_api_key is False

    monkeypatch.setattr(news_service, "get_settings", lambda: placeholder_cfg)
    monkeypatch.setattr(
        news_service,
        "_fetch_sec_filings",
        lambda _symbol, limit=6: ([], []),
    )
    monkeypatch.setattr(
        news_service,
        "_fetch_yahoo_rss_news",
        lambda _symbol, limit=12: [
            {
                "title": "Apple releases quarterly update",
                "source": "Yahoo Finance",
                "published_at": "2026-12-01T12:00:00+00:00",
                "url": "https://finance.yahoo.com/news/apple-update",
                "summary": "Quarterly update summary.",
                "is_official_announcement": False,
            }
        ],
    )

    class _MockEmptyTicker:
        news = []

    monkeypatch.setattr(news_service.yf, "Ticker", lambda _s: _MockEmptyTicker())

    bundle = news_service.fetch_company_news("AAPL", company_name="Apple Inc.", market="NASDAQ")
    assert len(bundle["articles"]) == 1
    assert any("NEWS_API_KEY" in item and "Yahoo Finance RSS" in item for item in bundle["limitations"])
    assert "your_news_api_key_here" not in " ".join(bundle["limitations"])


def test_sec_cik_fallback_from_official_company_tickers_and_caching(monkeypatch):
    ticker_lookup_calls = {"company_tickers": 0, "submissions": 0}
    seen_headers: dict[str, dict[str, str]] = {}

    class _OfficialSecClient:
        def __init__(self, *args, headers=None, **kwargs):
            self._headers = dict(headers or {})

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def get(self, url: str):
            class _Resp:
                def __init__(self, payload):
                    self._payload = payload

                def raise_for_status(self):
                    return None

                def json(self):
                    return self._payload

            if "company_tickers.json" in url:
                ticker_lookup_calls["company_tickers"] += 1
                seen_headers["company_tickers"] = self._headers
                return _Resp(
                    {
                        "0": {"cik_str": 320193, "ticker": "AAPL", "title": "Apple Inc."},
                        "1": {"cik_str": 1067983, "ticker": "BRK-B", "title": "BERKSHIRE HATHAWAY INC"},
                    }
                )
            if "submissions/CIK0000320193.json" in url:
                ticker_lookup_calls["submissions"] += 1
                seen_headers["submissions"] = self._headers
                return _Resp(
                    {
                        "filings": {
                            "recent": {
                                "form": ["8-K"],
                                "filingDate": ["2026-12-01"],
                                "accessionNumber": ["0000320193-26-000002"],
                                "primaryDocument": ["a8k.htm"],
                            }
                        }
                    }
                )
            raise AssertionError(f"Unexpected URL requested: {url}")

    monkeypatch.setattr(news_service.yf, "Ticker", lambda _s: _CikTicker(None))
    monkeypatch.setattr(news_service.httpx, "Client", _OfficialSecClient)

    filings_first, limitations_first = news_service._fetch_sec_filings("AAPL", limit=6)
    filings_second, limitations_second = news_service._fetch_sec_filings("AAPL", limit=6)

    assert limitations_first == []
    assert limitations_second == []
    assert len(filings_first) == 1
    assert filings_first[0]["filing_type"] == "8-K"
    assert filings_second[0]["filing_type"] == "8-K"
    assert ticker_lookup_calls["company_tickers"] == 1
    assert ticker_lookup_calls["submissions"] == 2
    assert "User-Agent" in seen_headers["company_tickers"]
    assert seen_headers["company_tickers"].get("Host") == "www.sec.gov"
    assert seen_headers["submissions"].get("Host") == "data.sec.gov"
    # Variant normalization (BRK.B -> BRK-B) reuses cached official mapping without extra HTTP call.
    assert news_service._resolve_sec_cik("BRK.B") == "1067983"
    assert ticker_lookup_calls["company_tickers"] == 1


def test_sec_cik_network_failure_never_fabricates_cik(monkeypatch):
    class _FailingSecClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def get(self, _url: str):
            raise RuntimeError("Network unreachable")

    monkeypatch.setattr(news_service.yf, "Ticker", lambda _s: _CikTicker(None))
    monkeypatch.setattr(news_service.httpx, "Client", _FailingSecClient)
    monkeypatch.setattr(news_service.time, "sleep", lambda _s: None)

    assert news_service._resolve_sec_cik("AAPL") is None
    filings, limitations = news_service._fetch_sec_filings("AAPL", limit=6)
    assert filings == []
    assert len(limitations) == 1
    assert "CIK could not be resolved" in limitations[0]
