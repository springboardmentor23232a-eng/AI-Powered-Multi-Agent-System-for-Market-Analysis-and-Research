import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app
from app.models import AgentResult, ResearchReport
from app.services import fundamentals


@compiles(JSONB, "sqlite")
def compile_jsonb(element, compiler, **kwargs):
    return "JSON"


@pytest.fixture
def database(monkeypatch):
    from app.services import news_sentiment, risk, technical

    monkeypatch.setattr(risk, "fundamental_report", lambda *args: None)
    monkeypatch.setattr(risk, "_public_profile", lambda *args: {})

    monkeypatch.setattr(news_sentiment, 'fetch_news', lambda symbol: [])

    def unavailable(*args):
        raise OSError("Offline market-data fixture")

    monkeypatch.setattr(technical, "recent_prices", unavailable)
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)

    def sessions():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_db] = sessions
    try:
        yield engine
    finally:
        app.dependency_overrides.pop(get_db)
        engine.dispose()


def login(client, address):
    password = "Local-test-password-123!"
    assert client.post("/api/auth/register", json={
        "full_name": "Dataset Analyst", "email": address,
        "password": password, "confirm_password": password,
    }).status_code == 201
    assert client.post("/api/auth/login", json={"email": address, "password": password}).status_code == 200


def test_cross_origin_csrf_recovery(database):
    from app.config import settings

    client = TestClient(app)
    login(client, "csrf-recovery@example.com")
    origin = {"Origin": settings.frontend_origin}
    profile = client.get("/api/auth/me", headers=origin)
    assert profile.status_code == 200
    assert profile.headers["access-control-allow-origin"] == settings.frontend_origin
    assert "x-csrf-token" in profile.headers["access-control-expose-headers"].lower()
    assert profile.headers["x-csrf-token"] == client.cookies["csrf_token"]
    assert profile.headers["cache-control"] == "no-store"

    preferences = {"market": "NASDAQ", "analysis_period": "1 Year"}
    assert client.put("/api/preferences", json=preferences, headers=origin).status_code == 403
    client.cookies.delete("csrf_token")
    repaired = client.get("/api/auth/me", headers=origin)
    token = repaired.headers["x-csrf-token"]
    assert token == client.cookies["csrf_token"]
    assert client.put("/api/preferences", json=preferences,
                      headers={**origin, "X-CSRF-Token": token}).status_code == 200
    assert client.put("/api/preferences", json=preferences,
                      headers={**origin, "X-CSRF-Token": "wrong"}).status_code == 403
    foreign = client.get("/api/auth/me", headers={"Origin": "https://untrusted.invalid"})
    assert "access-control-allow-origin" not in foreign.headers


def test_dataset_dashboard_and_history(database, monkeypatch):
    raw = dict.fromkeys(fundamentals.FORECAST_TOTALS.values(), 10_000_000)
    raw.update({
        "Basic EPS": 2, "Current Assets": 20, "Current Liabilities": 10,
        "Total Assets": 50_000_000, "Total Debt": 2_000_000,
    })
    monkeypatch.setattr(fundamentals, "forecast_statements", lambda *args: {
        "data_source": "Yahoo Finance via yfinance",
        "source_url": "https://finance.yahoo.com/quote/AAPL/financials/",
        "retrieval_timestamp": "2026-12-04T00:00:00+00:00",
        "financial_currency": "USD",
        "raw_statements": {"2026-09-26": raw, "2025-09-27": {}},
    })
    client = TestClient(app)
    assert client.get("/api/market/catalog").status_code == 401
    login(client, "user@example.com")

    companies = client.get("/api/market/catalog").json()
    assert len(companies) == 12
    assert client.get("/api/stocks/search?q=Apple").json()[0]["ticker"] == "AAPL"
    assert client.get("/api/market/fundamentals/AAPL?year=2000").status_code == 404

    data = client.get("/api/market/fundamentals/AAPL?year=2021").json()
    latest = data["history"][0]
    assert latest["year"] == 2021
    assert latest["pe"] == pytest.approx(latest["market_cap"] * 1000 / latest["net_income"])
    assert latest["pb"] == pytest.approx(latest["market_cap"] * 1000 / latest["equity"])
    assert latest["investing_cash_flow"] < 0
    assert {"MSFT", "GOOG"} <= {peer["ticker"] for peer in data["peers"]}
    prediction = data["prediction"]
    assert prediction["input_year"] == 2026 and prediction["target_year"] == 2027
    assert prediction["class_id"] in (0, 1) and prediction["actual_class"] is None
    assert prediction["inputs"]["Revenue"] == 10
    assert prediction["source"]["period"] == "2026-09-26"
    assert len(prediction["inputs"]) == 20
    assert sum(item["score"] for item in prediction["votes"]) == pytest.approx(1)
    assert prediction["tree_checks"]

    # Enforce the constraints from the deployed PostgreSQL workspace in this SQLite test.
    with database.begin() as connection:
        for action in ("INSERT", "UPDATE"):
            connection.exec_driver_sql(f"""CREATE TRIGGER test_period_{action.lower()}
                BEFORE {action} ON research_tasks
                WHEN NEW.analysis_period NOT IN ('1 Month','3 Months','6 Months','1 Year','5 Years')
                  OR NEW.market NOT IN ('NSE','BSE','NASDAQ','NYSE')
                BEGIN SELECT RAISE(ABORT,'research task check constraint'); END""")
            connection.exec_driver_sql(f"""CREATE TRIGGER test_agent_{action.lower()}
                BEFORE {action} ON agent_results
                WHEN NEW.status NOT IN ('Pending','Processing','Completed','Failed')
                BEGIN SELECT RAISE(ABORT,'agent status check constraint'); END""")

    payload = {"ticker": "AAPL", "company_name": "Apple Inc.", "fiscal_year": 2021}
    assert client.post("/api/research-tasks", json=payload).status_code == 403
    response = client.post("/api/research-tasks", json=payload, headers={
        "X-CSRF-Token": client.cookies["csrf_token"],
    })
    assert response.status_code == 201, response.text
    task = response.json()
    assert task["status"] == "Completed"
    assert task["analysis_period"] == "1 Year"
    assert task["market"] == "NASDAQ"
    path = f"/api/research-tasks/{task['task_id']}/report"
    report = client.get(path).json()
    saved = json.loads(report["report_content"])
    assert saved["year"] == 2021
    assert "technical" in saved
    with Session(database) as session:
        result = session.scalar(select(AgentResult).where(AgentResult.agent_name == "Fundamental Analysis"))
        assert result.status == "Completed" and result.result == saved
        assert session.scalar(select(ResearchReport)).report_content == report["report_content"]

    other = TestClient(app)
    login(other, "other@example.com")
    assert other.get(path).status_code == 404


def test_headline_dataset_is_optional_and_filters_ticker_and_year(tmp_path, monkeypatch):
    monkeypatch.setattr(fundamentals, "DATA_DIR", tmp_path)
    assert fundamentals.news_summary("AAPL", 2022)["status"] == "missing"
    (tmp_path / "news.csv").write_text(
        "ticker,date,headline\n"
        "AAPL,2022-10-10,Apple beats earnings expectations\n"
        "AAPL,2022-10-01,Apple faces investigation\n"
        "AAPL,2023-01-02,Future headline\n"
        "MSFT,2022-10-02,Another company\n"
        "AAPL,invalid,Invalid\n",
        encoding="utf8",
    )
    assert [item["sentiment"] for item in fundamentals.news_summary("AAPL", 2022)["items"]] == [
        "Positive", "Negative"
    ]


def test_missing_fy26_does_not_use_an_older_statement(monkeypatch):
    monkeypatch.setattr(fundamentals, "forecast_statements", lambda *args: {
        "data_source": "Yahoo Finance via yfinance",
        "source_url": "https://finance.yahoo.com/quote/AAPL/financials/",
        "retrieval_timestamp": "2026-12-04T00:00:00+00:00",
        "financial_currency": "USD",
        "raw_statements": {"2025-09-27": {"Total Revenue": 10_000_000}},
    })
    prediction = fundamentals.csv_report("AAPL")["prediction"]
    assert prediction["target_year"] == 2027
    assert prediction["class_id"] is None
    assert "FY2026" in prediction["reason"]


def test_price_analysis_paper_trading_and_pdf(database, tmp_path, monkeypatch):
    from datetime import date, timedelta
    from app.services import prices

    monkeypatch.setattr(prices, "DATA_DIR", tmp_path)
    monkeypatch.setattr(fundamentals, "forecast_statements", lambda *args: {
        "data_source": "Yahoo Finance via yfinance",
        "source_url": "https://finance.yahoo.com/quote/AAPL/financials/",
        "retrieval_timestamp": "2026-12-04T00:00:00+00:00",
        "financial_currency": "USD",
        "raw_statements": {},
    })
    client = TestClient(app)
    login(client, "analyst@example.com")
    assert client.get("/api/market/prices/AAPL").json()["status"] == "missing"
    header = {"X-CSRF-Token": client.cookies["csrf_token"]}
    order = {"ticker": "AAPL", "side": "BUY", "quantity": 4}
    assert client.post("/api/paper/orders", json=order, headers=header).status_code == 422
    rows = ["ticker,date,open,high,low,close,volume"]
    for index in range(60):
        day = date(2022, 1, 1) + timedelta(days=index)
        close = 100 + index
        rows.append(f"AAPL,{day},{close - 1},{close + 1},{close - 2},{close},500")
    rows.extend([rows[-1], "AAPL,2022-03-15,120,80,100,110,500"])
    (tmp_path / "prices.csv").write_text("\n".join(rows), encoding="utf8")
    data = client.get("/api/market/prices/AAPL?period=3%20Months").json()
    assert len(data["bars"]) == 60 and data["discarded"] == 2
    assert data["metrics"]["sma50"] == 134.5
    assert data["metrics"]["rsi14"] == 100
    assert data["metrics"]["target_5d"] == pytest.approx(164)

    placed = client.post("/api/paper/orders", json=order, headers=header)
    assert placed.status_code == 201, placed.text
    assert float(placed.json()["price"]) == 159
    sell = {**order, "side": "SELL", "quantity": 5}
    assert client.post("/api/paper/orders", json=sell, headers=header).status_code == 409
    sell["quantity"] = 1
    assert client.post("/api/paper/orders", json=sell, headers=header).status_code == 201
    portfolio = client.get("/api/paper").json()
    assert portfolio["holdings"][0]["quantity"] == 3
    assert len(portfolio["orders"]) == 2
    assert client.get("/api/market/model-metrics").json()["correct"] == 33

    task = client.post("/api/research-tasks", headers=header, json={
        "ticker": "AAPL", "company_name": "Apple", "fiscal_year": 2022,
        "analysis_period": "3 Months",
    }).json()
    endpoint = f"/api/research-tasks/{task['task_id']}"
    report = client.get(endpoint + "/report").json()
    saved = json.loads(report["report_content"])
    assert saved["technical"]["forecast"]["horizon_days"] == 30
    assert saved["technical"]["forecast"]["next_session"] == saved["technical"]["forecast"]["scenario"][0]
    pdf = client.get(endpoint + "/pdf")
    assert pdf.headers["content-type"] == "application/pdf" and pdf.content.startswith(b"%PDF")
    assert saved["report_brief"]["facts"]
    assert saved["report_brief"]["sources"]
    assert {item["key"] for item in saved["report_brief"]["checklist"]} == {
        "fundamental", "technical", "news", "risk", "supervisor", "charts", "sources", "limitations"
    }
    assert b"/Subtype /Image" in pdf.content

    markdown = client.get(endpoint + "/markdown")
    assert markdown.status_code == 200
    assert markdown.headers["content-type"].startswith("text/markdown")
    assert "Analysis readiness checklist" in markdown.text
    assert "Data limitations and uncertainty" in markdown.text
    assert "](data:image/png;base64,iVBORw0KGgo" in markdown.text

    for title in ("Company overview", "Calculated metrics", "News and sentiment", "Risk assessment",
                  "Conflicting findings", "Supporting sources and timestamps"):
        assert title in markdown.text

    import re
    import zlib

    only_technical = {"sections": "technical"}
    selected_md = client.get(endpoint + "/markdown", params=only_technical)
    assert selected_md.status_code == 200
    assert "## Technical analysis" in selected_md.text
    assert "## Fundamental analysis" not in selected_md.text
    assert "## News and sentiment" not in selected_md.text
    assert "## Risk assessment" not in selected_md.text
    assert "## Supervisor workflow" not in selected_md.text
    assert "Annual financial performance" not in selected_md.text
    assert "Financial Statements.csv" not in selected_md.text
    for title in ("Embedded agent charts", "Supporting sources and timestamps", "Data limitations and uncertainty"):
        assert title in selected_md.text
    selected_pdf = client.get(endpoint + "/pdf", params=only_technical)
    assert selected_pdf.status_code == 200
    streams = re.findall(rb"stream\r?\n(.*?)\r?\nendstream", selected_pdf.content, flags=re.S)
    pdf_text = b"".join(zlib.decompress(stream) for stream in streams).decode("latin-1", "ignore")
    assert "Module 4 - Technical Analysis" in pdf_text
    assert "Module 3 - Fundamental Analysis" not in pdf_text
    assert "Module 5 - News and Sentiment Analysis" not in pdf_text
    assert "Module 6 - Risk Analysis" not in pdf_text
    assert "Module 7 - Research workflow" not in pdf_text
    assert b"/Subtype /Image" in selected_pdf.content
    selected_json = client.get(endpoint + "/json", params=[("sections", "fundamental"), ("sections", "news")]).json()
    assert selected_json["export_sections"] == ["fundamental", "news"]
    assert "fundamental" in selected_json and "news_sentiment" in selected_json
    assert "technical" not in selected_json and "risk_analysis" not in selected_json and "supervisor" not in selected_json
    assert client.get(endpoint + "/pdf", params={"sections":"invalid"}).status_code == 422

    sources = client.get("/api/sources").json()
    assert {item["source"] for item in sources} == {"prices.csv", "Financial Statements.csv"}

    other = TestClient(app)
    login(other, "isolated@example.com")
    assert other.get("/api/sources").json() == []
    assert other.get("/api/paper").json()["holdings"] == []
    assert other.get(endpoint + "/pdf").status_code == 404
    assert other.get(endpoint + "/markdown").status_code == 404


def test_live_market_routes(database, monkeypatch):
    from app.services.yahoo_finance import yahoo_finance_service

    monkeypatch.setattr(yahoo_finance_service, "search", lambda query, market: [{
        "ticker": "INFY.NS", "company_name": "Infosys", "market": market,
        "exchange": "NSE", "retrieved_at": "2026-12-04T00:00:00+00:00",
    }])
    monkeypatch.setattr(yahoo_finance_service, "collect_full_market_data", lambda **kwargs: {
        "company_name": "Infosys", "data_source": "Yahoo Finance via yfinance",
        "retrieval_timestamp": "2026-12-04T00:00:00+00:00",
    })
    client = TestClient(app)
    assert client.get("/api/market/search?q=Infosys&market=NSE").status_code == 401
    login(client, "market@example.com")
    assert client.get("/api/market/search?q=Infosys&market=NSE").json()[0]["ticker"] == "INFY.NS"
    payload = {"ticker": "INFY.NS", "market": "NSE", "company_name": "Infosys"}
    assert client.post("/api/market/collect", json=payload).status_code == 403
    response = client.post("/api/market/collect", json=payload, headers={
        "X-CSRF-Token": client.cookies["csrf_token"],
    })
    assert response.status_code == 201, response.text
    record_id = response.json()["record_id"]
    assert client.get(f"/api/market/records/{record_id}").status_code == 200
    other = TestClient(app)
    login(other, "another-market@example.com")
    assert other.get(f"/api/market/records/{record_id}").status_code == 404


def test_live_fundamentals_and_report_for_symbol_outside_csv(database, monkeypatch):
    def statements(ticker, market, cache_hour):
        assert market == "NSE"
        return {
            "ticker": ticker, "company_name": "Infosys Limited", "financial_currency": "INR",
            "data_source": "Yahoo Finance via yfinance",
            "source_url": "https://finance.yahoo.com/quote/INFY.NS/financials/",
            "retrieval_timestamp": "2026-12-04T00:00:00+00:00",
            "raw_statements": {
                "2026-03-31": {"Total Revenue": 2_000_000, "Net Income": 500_000},
                "2025-03-31": {"Total Revenue": 1_000_000, "Net Income": 250_000},
            },
        }

    monkeypatch.setattr(fundamentals, "forecast_statements", statements)
    client = TestClient(app)
    login(client, "live-fundamentals@example.com")
    path = "/api/market/fundamentals/INFY.NS?market=NSE&source=live"
    response = client.get(path)
    assert response.status_code == 200, response.text
    report = response.json()
    assert report["company"]["currency"] == "INR"
    assert report["fiscal_years"] == [2026, 2025]
    assert report["history"][0]["revenue"] == 2
    assert report["history"][0]["revenue_growth_pct"] == 100
    assert report["prediction"]["target_year"] == 2027
    assert report["prediction"]["class_id"] is None
    assert client.get(path + "&year=2025").json()["history"][0]["year"] == 2025
    assert client.get(path + "&year=2000").status_code == 404

    response = client.post("/api/research-tasks", json={
        "ticker": "INFY.NS", "market": "NSE", "company_name": "Infosys Limited",
        "fiscal_year": 2026, "source": "live",
    }, headers={"X-CSRF-Token": client.cookies["csrf_token"]})
    assert response.status_code == 201, response.text
    task_path = f"/api/research-tasks/{response.json()['task_id']}"
    saved = json.loads(client.get(task_path + "/report").json()["report_content"])
    assert saved["history"] == report["history"]
    assert client.get(task_path + "/pdf").content.startswith(b"%PDF")


def test_research_history_recovers_existing_task(database, monkeypatch):
    from app.models import ResearchTask, User

    monkeypatch.setattr(fundamentals, "forecast_statements", lambda *args: {
        "data_source": "Yahoo Finance via yfinance", "source_url": "https://example.com/financials",
        "retrieval_timestamp": "2026-12-04T00:00:00+00:00", "raw_statements": {},
    })
    client = TestClient(app)
    login(client, "history-owner@example.com")
    with Session(database) as session:
        user = session.scalar(select(User).where(User.email == "history-owner@example.com"))
        task = ResearchTask(
            user_id=user.user_id, ticker="AAPL", company_name="Apple Inc.",
            market="NASDAQ", analysis_period="FY2022", status="Pending",
        )
        session.add(task)
        session.commit()
        task_id = str(task.task_id)

    path = f"/api/research-tasks/{task_id}/report"
    headers = {"X-CSRF-Token": client.cookies["csrf_token"]}
    assert client.get(path).status_code == 404
    report = client.post(path, headers=headers)
    assert report.status_code == 200, report.text
    saved = json.loads(report.json()["report_content"])
    assert saved["year"] == 2022
    assert saved["prediction"]["target_year"] == 2027
    assert any("Revenue was" in item for item in saved["fundamental"]["findings"])
    assert any("Debt-to-equity" in item for item in saved["fundamental"]["findings"])
    assert client.get(path).json() == report.json()
    assert client.post(path, headers=headers).json()["report_id"] == report.json()["report_id"]
    assert client.get("/api/research-tasks").json()[0]["status"] == "Completed"

    other = TestClient(app)
    login(other, "history-other@example.com")
    assert other.post(path, headers={"X-CSRF-Token": other.cookies["csrf_token"]}).status_code == 404


@pytest.mark.parametrize(("amplitude", "days"), [(0.003, 30), (0.03, 7)])
def test_technical_model_horizon_and_next_session(amplitude, days):
    from datetime import date, timedelta
    import pandas as pd
    from app.services.technical import calculate_technical, indicators, load_technical_model

    bars = []
    for index in range(100):
        close = 100 + 0.05 * index + 100 * amplitude * (-1)**index
        bars.append({"date": (date(2026, 1, 1) + timedelta(days=index)).isoformat(),
                     "close": close, "high": close + 1, "low": close - 1})
    snapshot = calculate_technical(bars)
    result = snapshot["forecast"]
    bundle = load_technical_model()
    features = indicators(pd.DataFrame(bars))[bundle["feature_columns"]].tail(1)
    expected = bundle["estimator"].predict_proba(features)[0, 1]
    assert result["horizon_days"] == days
    assert result["next_session"]["score_above"] == pytest.approx(expected)
    assert result["next_session"] == result["scenario"][0]
    last = date.fromisoformat(snapshot["as_of"])
    assert all(0 < (date.fromisoformat(row["date"]) - last).days <= days for row in result["scenario"])
    assert result["model"] == "Decision tree"


def test_technical_25_percent_boundary_and_signal_summary():
    from datetime import date, timedelta
    from math import sqrt
    from app.services.technical import calculate_technical

    def build_bars(vol_target):
        # 59 flat closes + 1 final step d gives exact 20-session sample std = d * sqrt(0.05)
        d = vol_target / sqrt(12.6)
        bars = []
        for idx in range(60):
            close = 100.0 * (1 + d) if idx == 59 else 100.0
            bars.append({
                "date": (date(2026, 1, 1) + timedelta(days=idx)).isoformat(),
                "close": close, "high": close + 0.5, "low": close - 0.5,
            })
        return bars

    exact_25 = calculate_technical(build_bars(0.25 + 1e-12))
    assert exact_25["forecast"]["volatility_pct"] >= 25.0
    assert exact_25["forecast"]["horizon_days"] == 7
    assert exact_25["signal_summary"]["direction"] in {"upward", "downward", "mixed"}
    assert exact_25["conditions"]

    below_25 = calculate_technical(build_bars(0.2499))
    assert below_25["forecast"]["volatility_pct"] < 25.0
    assert below_25["forecast"]["horizon_days"] == 30


def test_missing_price_data_and_insufficient_history(database, tmp_path, monkeypatch):
    from datetime import date, timedelta
    from app.services import prices, technical

    monkeypatch.setattr(prices, "DATA_DIR", tmp_path)
    empty = calculate = technical.calculate_technical([])
    assert empty["status"] == "unavailable"
    assert "No complete daily price bars" in empty["reason"]

    short_bars = [
        {"date": (date(2026, 1, 1) + timedelta(days=i)).isoformat(), "close": 100 + i, "high": 101 + i, "low": 99 + i}
        for i in range(30)
    ]
    short = technical.calculate_technical(short_bars)
    assert short["status"] == "ready"
    assert short["forecast"] is None
    assert "50" in short["reason"]

    client = TestClient(app)
    login(client, "missing-prices@example.com")
    resp = client.get("/api/market/technical/MISSING?market=NASDAQ").json()
    assert resp["status"] == "unavailable"
    assert resp["fallback"] is True
    assert "prices.csv" in resp["reason"]


def test_technical_model_metrics_and_older_report_compatibility(database, monkeypatch):
    import re
    import zlib
    from uuid import uuid4
    from app.models import ResearchReport, ResearchTask, User

    client = TestClient(app)
    login(client, "eval-user@example.com")

    metrics = client.get("/api/market/technical-model-metrics").json()
    assert metrics["model_name"] == "Decision tree"
    assert metrics["target"] == "Next-session close above next-session SMA50"
    assert round(metrics["test_accuracy"] * 100, 2) == 93.51
    assert round(metrics["persistence_test_accuracy"] * 100, 2) == 93.51
    assert round(metrics["regime_change_accuracy"] * 100, 2) == 3.79
    assert len(metrics["candidate_models"]) == 4

    with Session(database) as session:
        user = session.scalar(select(User).where(User.email == "eval-user@example.com"))
        tid = uuid4()
        task = ResearchTask(
            task_id=tid,
            user_id=user.user_id, ticker="AAPL", company_name="Apple Inc.",
            market="NASDAQ", analysis_period="FY2022", status="Completed",
        )
        legacy_payload = {
            "company": {"ticker": "AAPL", "company_name": "Apple Inc.", "market": "NASDAQ", "category": "IT", "currency": "USD"},
            "year": 2022,
            "history": [{"year": 2022, "revenue": 394328, "net_income": 99803, "operating_cash_flow": 122151, "net_margin": 25.31}],
            "peers": [],
        }
        task.report = ResearchReport(report_id=uuid4(), report_content=json.dumps(legacy_payload))
        session.add(task)
        session.commit()
        task_id = str(tid)

    reopened = client.get(f"/api/research-tasks/{task_id}/report").json()
    parsed = json.loads(reopened["report_content"])
    assert "fundamental" in parsed
    assert "technical" not in parsed
    pdf = client.get(f"/api/research-tasks/{task_id}/pdf")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    streams = re.findall(rb"stream\r?\n(.*?)\r?\nendstream", pdf.content, flags=re.S)
    text = b"".join(zlib.decompress(s) for s in streams).decode("latin-1", "ignore")
    assert "Module 3 - Fundamental Analysis" in text
    assert "Module 4 - Technical Analysis" in text


def test_fundamental_inconsistencies_and_yoy_gaps():
    findings = fundamentals.fundamental_findings({
        "company": {"ticker": "TEST", "category": "IT", "currency": "USD"},
        "history": [
            {"year": 2023, "revenue": 100.0, "net_income": 20.0, "net_margin": 35.0, "gross_profit": 120.0, "equity": 50.0, "roe": 40.0, "debt_equity": 1.0},
            {"year": 2021, "revenue": 90.0, "net_income": -5.0},
        ],
        "peers": [],
    })
    joined = " ".join(findings["limitations"])
    assert "FY2022 is missing" in joined
    assert "reported net margin" in joined
    assert "gross profit exceeds revenue" in joined


def test_module5_news_and_saved_snapshot(database, monkeypatch):
    from datetime import datetime, timezone
    from app.models import SourceDocument
    from app.services import news_sentiment

    stamp = datetime.now(timezone.utc).isoformat()
    item = {"title": "Quarterly earnings rose in the second quarter",
            "canonicalUrl": {"url": "https://example.com/earnings"},
            "provider": {"displayName": "Fixture publisher"}, "pubDate": stamp}
    responses = [{"content": item}, {"content": item}, {"content": {**item, "title": "Malformed URL",
                  "canonicalUrl": {"url": "javascript:alert(1)"}}}]
    monkeypatch.setattr(news_sentiment, "fetch_news", lambda ticker: responses)
    monkeypatch.setattr(fundamentals, "forecast_statements", lambda *args: {
        "data_source": "Yahoo Finance via yfinance", "source_url": "https://example.com/financials",
        "retrieval_timestamp": stamp, "raw_statements": {},
    })
    client = TestClient(app)
    path = "/api/market/news/AAPL?market=NASDAQ"
    assert client.get(path).status_code == 401
    login(client, "module-five@example.com")
    live = client.get(path).json()
    assert live["status"] == "ready" and live["model"] == "Linear SVM"
    assert len(live["items"]) == 1
    assert live["events"][0]["categories"] == ["Earnings"]
    assert live["items"][0]["sentiment"] in {"positive", "negative", "neutral"}
    assert live["items"][0]["published_at"] == stamp

    created = client.post("/api/research-tasks", json={
        "ticker": "AAPL", "market": "NASDAQ", "company_name": "Apple Inc.",
    }, headers={"X-CSRF-Token": client.cookies["csrf_token"]})
    assert created.status_code == 201, created.text
    task_url = "/api/research-tasks/" + created.json()["task_id"]
    workflow = client.get(task_url + "/workflow")
    assert workflow.status_code == 200
    assert workflow.json()["workflow"]["progress"][-1]["agent"] == "Report synthesis"
    monkeypatch.setattr(news_sentiment, "fetch_news", lambda ticker: [])
    saved = json.loads(client.get(task_url + "/report").json()["report_content"])
    assert saved["news_sentiment"]["items"] == live["items"]
    assert client.get(task_url + "/pdf").content.startswith(b"%PDF")
    with Session(database) as session:
        source = session.scalar(select(SourceDocument).where(SourceDocument.source_url == item["canonicalUrl"]["url"]))
        assert source.document_metadata["published_at"] == stamp


def test_official_disclosure_categories():
    from datetime import date
    from app.services.corporate_events import parse_disclosures

    recent = {
        "form": ["8-K", "8-K", "8-K", "10-K"],
        "filingDate": ["2026-12-09", "2026-12-08", "2026-12-07", "2026-12-06"],
        "items": ["2.02", "1.01,2.01", "3.01", "2.02"],
        "accessionNumber": ["0000000001-26-000001"] * 4,
        "primaryDocument": ["report.htm"] * 4,
    }
    result = parse_disclosures(recent, 1, date(2026, 12, 10))
    assert [row["categories"] for row in result] == [
        ["Earnings"], ["Material agreement", "Acquisition or disposition"],
        ["Regulatory or listing development"],
    ]
    assert all(row["verification"] == "official_filing" and row["url"].startswith("https://www.sec.gov/Archives/") for row in result)


def test_google_callback_can_open_news(database, monkeypatch):
    from types import SimpleNamespace
    from authlib.integrations.base_client.errors import OAuthError
    from app.routers import auth
    from app.services import news_sentiment

    async def verified_identity(request):
        return {"userinfo": {"sub": "verified-test-subject", "email": "oauth-news@example.com",
                             "email_verified": True, "name": "News Analyst"}}

    monkeypatch.setattr(auth, "oauth", SimpleNamespace(google=SimpleNamespace(
        authorize_access_token=verified_identity,
    )))
    monkeypatch.setattr(news_sentiment, "fetch_news", lambda ticker: [])
    client = TestClient(app, base_url="http://localhost:8000")
    url = "/api/auth/google/callback"
    assert client.get(url, follow_redirects=False).status_code == 303
    assert client.get("/api/auth/me").json()["email"] == "oauth-news@example.com"
    response = client.get("/api/market/news/NVDA?market=NASDAQ&include_official=false")
    assert response.status_code == 200
    assert response.json()["ticker"] == "NVDA"
    lookup = client.get("/api/market/search?q=NVDA&market=NASDAQ&prefer_catalog_exact=true").json()
    assert len(lookup) == 1 and lookup[0]["ticker"] == "NVDA"

    async def cancelled(request):
        raise OAuthError(error="access_denied")

    monkeypatch.setattr(auth.oauth.google, "authorize_access_token", cancelled)
    assert client.get(url, follow_redirects=False).headers["location"].endswith("auth_error=google_cancelled")


def test_supervisor_retries_and_reports_conflicting_risk(monkeypatch):
    from datetime import date
    from app.services import research

    today = date.today().isoformat()
    company = {"ticker": "AAPL", "market": "NASDAQ", "company_name": "Apple Inc.", "currency": "USD",
               "source_url": "https://finance.yahoo.com/quote/AAPL/financials/"}
    fundamental = {"company": company, "year": date.today().year, "history": [
        {"year": date.today().year, "net_income": -1, "net_margin": -5}
    ], "peers": [], "prediction": {"class_id": None}}
    fundamental_calls = []
    def fetch_fundamental(*args):
        fundamental_calls.append(args)
        return None if len(fundamental_calls) == 1 else fundamental
    monkeypatch.setattr(research, "fundamental_report", fetch_fundamental)
    monkeypatch.setattr(research, "fundamental_findings", lambda report: {"findings": [], "limitations": []})
    monkeypatch.setattr(research, "price_history", lambda *args: {"status": "empty", "bars": []})
    monkeypatch.setattr(research, "technical_analysis", lambda *args: {
        "status": "ready", "as_of": today, "currency": "USD",
        "source": "Yahoo Finance via yfinance", "source_url": "https://finance.yahoo.com/quote/AAPL/history/",
        "history": [{"close": 100}, {"close": 80}, {"close": 90}],
        "latest": {"volatility20": 0.30}, "forecast": {
            "next_session": {"above_sma50": True}, "horizon_days": 7}
    })
    calls = []
    def failing_news(*args):
        calls.append(args)
        raise OSError("Provider unavailable")

    monkeypatch.setattr(research, "analyze_news", failing_news)
    snapshots = []
    report = research.run_research("AAPL", None, "1 Year", on_progress=snapshots.append)
    assert snapshots[0]["progress"][0]["status"] == "running"
    assert snapshots[-1]["progress"][-1]["status"] == "running"
    assert len(calls) == 2
    assert len(fundamental_calls) == 2
    assert report["supervisor"]["progress"][0]["attempts"] == 2
    assert report["news_sentiment"]["status"] == "unavailable"
    assert report["supervisor"]["coverage"] == "partial"
    assert report["supervisor"]["progress"][2]["attempts"] == 2
    assert report["supervisor"]["duration_ms"] >= 0
    assert all(item["duration_ms"] >= 0 for item in report["supervisor"]["progress"])
    risk = report["risk_analysis"]
    assert risk["metrics"]["max_drawdown_pct"] == pytest.approx(-20)
    assert risk["metrics"]["volatility_pct"] == pytest.approx(30)
    assert risk["conflicts"] and len(risk["scenarios"]) == 3
    assert risk["input_policy"] == "published_sources" and len(risk["sources"]) == 2


def test_news_highlights_disputed_acquisition_and_tentative_headline():
    from app.services.corporate_events import headline_conflicts, headline_events

    articles = [
        {"title": "Example acquisition approved", "publisher": "First outlet"},
        {"title": "Example acquisition blocked", "publisher": "Second outlet"},
        {"title": "Example acquisition may be delayed", "publisher": "Third outlet"},
    ]
    events = headline_events(articles)
    assert events[-1]["uncertain"] is True
    assert headline_conflicts(events)[0]["subject"] == "Example acquisition"


def test_module6_excludes_local_price_and_statement_inputs(monkeypatch):
    from app.services import risk

    monkeypatch.setattr(risk, "fundamental_report", lambda *args: None)
    result = risk.assess_public_risk({
        "company": {"ticker": "AAPL", "market": "NASDAQ"}, "year": 2022,
        "history": [{"year": 2022, "net_income": -500}], "peers": [],
        "technical": {"fallback": True, "history": [{"close": 100}, {"close": 50}]},
        "prices": {"bars": [{"close": 100}, {"close": 50}]},
        "prediction": {"class_id": 0}, "news_sentiment": {"status": "empty"},
    })
    assert result["metrics"]["max_drawdown_pct"] is None
    assert result["metrics"]["volatility_pct"] is None
    assert result["flags"] == [] and result["sources"] == []
    assert "Yahoo Finance annual statements for FY2022" in result["data_quality"]["missing"]
    assert "Yahoo Finance historical prices" in result["data_quality"]["missing"]


def test_direct_company_risk_does_not_create_report(database, monkeypatch):
    from app.services import risk

    monkeypatch.setattr(risk, "fundamental_report", lambda *args: None)
    monkeypatch.setattr(risk, "analyze_news", lambda *args, **kwargs: {"status": "empty"})
    monkeypatch.setattr(risk, "technical_analysis", lambda *args: {
        "ticker": "NVDA", "market": "NASDAQ", "company_name": "NVIDIA Corporation",
        "source": "Yahoo Finance via yfinance",
        "source_url": "https://finance.yahoo.com/quote/NVDA/history/",
        "as_of": "2026-12-18", "history": [{"date": "2026-12-17", "close": 100},
                                           {"date": "2026-12-18", "close": 80, "volatility20": 0.30}],
        "latest": {"volatility20": 0.30}, "currency": "USD",
    })
    client = TestClient(app)
    endpoint = "/api/market/risk/NVDA?market=NASDAQ"
    assert client.get(endpoint).status_code == 401
    login(client, "direct-risk@example.com")
    response = client.get(endpoint)
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["company"]["ticker"] == "NVDA"
    assert result["assessment"]["metrics"]["max_drawdown_pct"] == pytest.approx(-20)
    assert result["assessment"]["input_policy"] == "published_sources"
    assert result["assessment"]["history"][-1]["drawdown_pct"] == pytest.approx(-20)
    assert result["assessment"]["history"][-1]["volatility_pct"] == pytest.approx(30)
    assert result["assessment"]["data_quality"]["missing"]
    assert client.get("/api/research-tasks").json() == []


def test_latest_supervisor_workflow_is_account_scoped(database):
    from datetime import datetime, timedelta, timezone
    from uuid import uuid4
    from app.models import ResearchTask, User

    owner = TestClient(app)
    other = TestClient(app)
    login(owner, "latest-owner@example.com")
    login(other, "latest-other@example.com")
    path = "/api/research-workflows/latest"
    assert owner.get(path).json() is None

    now = datetime.now(timezone.utc)
    with Session(database) as session:
        user = session.scalar(select(User).where(User.email == "latest-owner@example.com"))
        stranger = session.scalar(select(User).where(User.email == "latest-other@example.com"))
        for ticker, who, stamp, has_workflow in (
            ("AAPL", user, now - timedelta(minutes=2), True),
            ("NVDA", user, now - timedelta(minutes=5), True),
            ("MSFT", user, now, False),
            ("GOOG", stranger, now, True),
        ):
            task = ResearchTask(user_id=who.user_id, ticker=ticker, company_name=ticker,
                                market="NASDAQ", analysis_period="1 Year", status="Completed", created_at=stamp)
            if has_workflow:
                task.agent_results.append(AgentResult(result_id=uuid4(), agent_name="Supervisor", status="Completed",
                                                      created_at=now if ticker == "NVDA" else stamp,
                                                      result={"request": {"ticker": ticker}, "progress": []}))
            session.add(task)
        session.commit()

    latest = owner.get(path)
    assert latest.status_code == 200
    assert latest.json()["ticker"] == "NVDA"
    assert latest.json()["workflow"]["request"]["ticker"] == "NVDA"
    assert other.get(path).json()["ticker"] == "GOOG"
    assert other.get(f"/api/research-tasks/{latest.json()['task_id']}/workflow").status_code == 404
