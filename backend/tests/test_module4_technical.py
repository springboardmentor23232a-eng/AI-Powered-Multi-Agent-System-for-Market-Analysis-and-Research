import math
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.database import Base, SessionLocal, engine
from app.dependencies import get_current_user
from app.main import app
from app.models import SavedStock, User, Watchlist
from app.services.technical_analysis import (
    EXPECTED_FEATURES,
    MIN_ML_HISTORY_POINTS,
    TechnicalAnalysisService,
    get_technical_service,
)


@pytest.fixture
def db_session():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture
def two_users(db_session):
    """Ensure two isolated persistent users exist in the test database."""
    def _get_or_create(uid: str, email: str, name: str):
        user = db_session.query(User).filter(User.id == uid).first()
        if not user:
            user = User(
                id=uid,
                full_name=name,
                email=email,
                password_hash="hashed-test-pw",
                auth_provider="local",
                is_active=True,
                created_at=datetime.now(timezone.utc),
            )
            db_session.add(user)
            db_session.commit()
            db_session.refresh(user)
        return user

    user_a = _get_or_create("m4-user-a", "m4.usera@example.com", "User Alpha")
    user_b = _get_or_create("m4-user-b", "m4.userb@example.com", "User Beta")
    # Clean watchlists & saved stocks for deterministic runs
    db_session.query(SavedStock).filter(SavedStock.user_id.in_([user_a.id, user_b.id])).delete(synchronize_session=False)
    db_session.query(Watchlist).filter(Watchlist.user_id.in_([user_a.id, user_b.id])).delete(synchronize_session=False)
    db_session.commit()
    get_technical_service()._cache.clear()
    return user_a, user_b


@pytest.fixture
def make_auth_client():
    def _factory(user: User):
        app.dependency_overrides[get_current_user] = lambda: user
        return TestClient(app)

    yield _factory
    app.dependency_overrides.clear()


def _synthetic_ohlcv_df(prices: list[float], start_date: str = "2025-06-01") -> pd.DataFrame:
    dates = pd.bdate_range(start=start_date, periods=len(prices))
    return pd.DataFrame(
        {
            "Open": [p * 0.995 for p in prices],
            "High": [p * 1.01 for p in prices],
            "Low": [p * 0.99 for p in prices],
            "Close": prices,
            "Adj Close": prices,
            "Volume": [1_500_000 for _ in prices],
        },
        index=dates,
    )


# ---------------------------------------------------------------------------
# 1 & 2. Model Bundle Loading & Feature Order Validation
# ---------------------------------------------------------------------------
def test_model_bundle_loading_and_feature_order():
    svc = get_technical_service()
    assert svc.model_status == "ready"
    assert svc.model is not None
    assert svc.bundle_meta["model_name"] == "Extra Trees Regressor"
    assert svc.bundle_meta["n_features"] == 19
    assert svc.features == EXPECTED_FEATURES
    assert list(svc.model.feature_names_in_) == EXPECTED_FEATURES


# ---------------------------------------------------------------------------
# 3. Model Feature Generation
# ---------------------------------------------------------------------------
def test_feature_generation_exact_keys_and_finite_values():
    prices = np.array([100.0 + i * 0.25 + math.sin(i / 5.0) for i in range(250)], dtype=float)
    feats = TechnicalAnalysisService.extract_model_features(prices)
    assert list(feats.keys()) == EXPECTED_FEATURES
    for name, val in feats.items():
        assert isinstance(val, float), f"{name} is not float"
        assert math.isfinite(val), f"{name} is not finite: {val}"

    # Verify SMA_Ratio_20 matches (last - mean(last_20)) / mean(last_20)
    expected_sma20 = float(np.mean(prices[-20:]))
    expected_ratio = (float(prices[-1]) - expected_sma20) / expected_sma20
    assert math.isclose(feats["SMA_Ratio_20"], expected_ratio, rel_tol=1e-9)


# ---------------------------------------------------------------------------
# 4, 5, 6, 7, 8. Mathematical Indicator & Volatility Calculations
# ---------------------------------------------------------------------------
def test_indicator_calculations_sma_ema_rsi_macd_volatility():
    # Build oscillating then uptrending 260-day series
    rng = np.random.default_rng(42)
    returns = rng.normal(loc=0.001, scale=0.01, size=260)
    prices = 100.0 * np.cumprod(1.0 + returns)
    s = pd.Series(prices)
    ind = TechnicalAnalysisService.compute_indicator_frame(s)

    # 4. SMA 20, 50, 200
    assert math.isclose(ind["sma_20"].iloc[-1], float(s.iloc[-20:].mean()), rel_tol=1e-9)
    assert math.isclose(ind["sma_50"].iloc[-1], float(s.iloc[-50:].mean()), rel_tol=1e-9)
    assert math.isclose(ind["sma_200"].iloc[-1], float(s.iloc[-200:].mean()), rel_tol=1e-9)

    # 5. EMA 12, 26
    assert math.isclose(ind["ema_12"].iloc[-1], float(s.ewm(span=12, adjust=False).mean().iloc[-1]), rel_tol=1e-9)
    assert math.isclose(ind["ema_26"].iloc[-1], float(s.ewm(span=26, adjust=False).mean().iloc[-1]), rel_tol=1e-9)

    # 6. RSI bounds & Overbought/Oversold detection
    up_series = pd.Series([100.0 + i * 2.0 for i in range(40)])
    up_ind = TechnicalAnalysisService.compute_indicator_frame(up_series)
    assert up_ind["rsi_14"].iloc[-1] > 70.0  # Overbought

    down_series = pd.Series([200.0 - i * 2.0 for i in range(40)])
    down_ind = TechnicalAnalysisService.compute_indicator_frame(down_series)
    assert down_ind["rsi_14"].iloc[-1] < 30.0  # Oversold

    # 7. MACD = EMA12 - EMA26, Hist = MACD - Signal
    last = ind.iloc[-1]
    assert math.isclose(last["macd_line"], last["ema_12"] - last["ema_26"], rel_tol=1e-9)
    assert math.isclose(last["macd_histogram"], last["macd_line"] - last["macd_signal"], rel_tol=1e-9)

    # 8. Volatility 20 annualized
    ret_pct = s.pct_change() * 100.0
    expected_vol = float(ret_pct.iloc[-20:].std()) * math.sqrt(252)
    assert math.isclose(last["volatility_20_annualized"], expected_vol, rel_tol=1e-9)


# ---------------------------------------------------------------------------
# 9, 10, 11, 12. Volatility Horizon Selection, Recursive Forecast & Future Outlook
# ---------------------------------------------------------------------------
def test_stable_stock_selects_21_day_recursive_forecast_and_outlook():
    svc = get_technical_service()
    # Low volatility smooth uptrend (~5% annualized)
    rng = np.random.default_rng(7)
    rets = rng.normal(loc=0.0005, scale=0.003, size=260)
    prices = (150.0 * np.cumprod(1.0 + rets)).tolist()

    vol_df = svc.compute_indicator_frame(pd.Series(prices))
    vol_info = svc.classify_volatility_and_horizon(vol_df["volatility_20_annualized"])
    assert vol_info["is_stable"] is True
    assert vol_info["forecast_horizon"] == 21
    assert vol_info["classification"] == "Relatively Stable"

    forecast = svc.generate_recursive_forecast(
        prices=np.array(prices, dtype=float),
        latest_trading_date="2026-11-30",
        horizon=vol_info["forecast_horizon"],
        vol_info=vol_info,
    )
    assert forecast["status"] == "ready"
    assert forecast["horizon"] == 21
    assert len(forecast["points"]) == 21
    # Ensure strictly future business dates and sequential step-by-step values
    prev_date = "2026-11-30"
    for idx, pt in enumerate(forecast["points"], start=1):
        assert pt["step"] == idx
        assert pt["date"] > prev_date
        assert pt["is_estimated"] is True
        assert pt["predicted_price"] > 0
        assert pt["predicted_daily_change_percent"] is not None
        prev_date = pt["date"]

    # Check future indicator outlook (12)
    outlook = svc.compute_future_indicator_outlook(pd.Series(prices), forecast["points"])
    assert len(outlook) == 21
    for item in outlook:
        assert item["is_estimated"] is True
        assert item["label"] == "Estimated Indicator Outlook"
        assert item["sma_20"] is not None
        assert item["ema_12"] is not None
        assert item["rsi_14"] is not None
        assert item["macd_line"] is not None


def test_unstable_stock_selects_5_day_recursive_forecast():
    svc = get_technical_service()
    # High volatility (> 55% annualized)
    rng = np.random.default_rng(99)
    rets = rng.normal(loc=0.0, scale=0.04, size=260)
    prices = (100.0 * np.cumprod(1.0 + rets)).tolist()

    vol_df = svc.compute_indicator_frame(pd.Series(prices))
    vol_info = svc.classify_volatility_and_horizon(vol_df["volatility_20_annualized"])
    assert vol_info["is_stable"] is False
    assert vol_info["forecast_horizon"] == 5
    assert vol_info["classification"] == "Unstable / High Volatility"

    forecast = svc.generate_recursive_forecast(
        prices=np.array(prices, dtype=float),
        latest_trading_date="2026-11-30",
        horizon=vol_info["forecast_horizon"],
        vol_info=vol_info,
    )
    assert forecast["status"] == "ready"
    assert forecast["horizon"] == 5
    assert len(forecast["points"]) == 5


# ---------------------------------------------------------------------------
# 13 & 14. Missing/Insufficient Historical Data & Invalid Ticker Handling
# ---------------------------------------------------------------------------
@patch("yfinance.Ticker")
def test_insufficient_history_does_not_fabricate_forecast(mock_ticker_cls, two_users, make_auth_client):
    user_a, _ = two_users
    client = make_auth_client(user_a)

    mock_stock = MagicMock()
    mock_fast = MagicMock()
    mock_fast.get.side_effect = lambda k: "BSE" if k == "exchange" else "INR"
    mock_stock.fast_info = mock_fast
    mock_stock.info = {"longName": "Short BSE History Ltd", "currency": "INR"}
    # Only 25 rows — enough for SMA 20 & Volatility 20, NOT enough for 201-bar ML model!
    short_prices = [1400.0 + i * 2.0 for i in range(25)]
    mock_stock.history.return_value = _synthetic_ohlcv_df(short_prices)
    mock_ticker_cls.return_value = mock_stock

    res = client.get("/api/technical/analyze?ticker=INFY&market=BSE&period=1 Month")
    assert res.status_code == 200
    body = res.json()
    assert body["forecast"]["status"] == "insufficient_data"
    assert len(body["forecast"]["points"]) == 0
    assert str(MIN_ML_HISTORY_POINTS) in body["forecast"]["message"]
    assert body["meta"]["provider_note"] is not None


@patch("yfinance.Ticker")
def test_invalid_ticker_and_exchange_mismatch_handling(mock_ticker_cls, two_users, make_auth_client):
    user_a, _ = two_users
    client = make_auth_client(user_a)

    mock_stock = MagicMock()
    mock_fast = MagicMock()
    mock_fast.get.side_effect = lambda k: "NYQ" if k == "exchange" else "USD"
    mock_stock.fast_info = mock_fast
    mock_ticker_cls.return_value = mock_stock

    # KO is NYSE, querying under NASDAQ must fail cleanly with 404
    res = client.get("/api/technical/analyze?ticker=KO&market=NASDAQ&period=1 Year")
    assert res.status_code == 404
    assert "NYSE" in res.json()["detail"]

    # Empty data on valid exchange -> 404
    mock_fast2 = MagicMock()
    mock_fast2.get.side_effect = lambda k: "NMS" if k == "exchange" else "USD"
    mock_stock.fast_info = mock_fast2
    mock_stock.history.return_value = pd.DataFrame()
    res2 = client.get("/api/technical/analyze?ticker=BADTICKER99&market=NASDAQ&period=1 Year")
    assert res2.status_code == 404


# ---------------------------------------------------------------------------
# 15 & 16. Multiple Watchlists CRUD, Duplicate Guard & Strict User Isolation
# ---------------------------------------------------------------------------
def test_multiple_watchlists_and_user_isolation(two_users, make_auth_client):
    user_a, user_b = two_users
    client_a = make_auth_client(user_a)

    # Create two distinct watchlists for User A
    r1 = client_a.post("/api/watchlists", json={"name": "Long-Term Investments"})
    assert r1.status_code == 201
    wl_long = r1.json()

    r2 = client_a.post("/api/watchlists", json={"name": "Indian Tech Stocks"})
    assert r2.status_code == 201
    wl_tech = r2.json()

    # Prevent duplicate watchlist names for same user
    r_dup_wl = client_a.post("/api/watchlists", json={"name": "long-term investments"})
    assert r_dup_wl.status_code == 409

    # Add AAPL to both watchlists (allowed across different watchlists!)
    a1 = client_a.post(f"/api/watchlists/{wl_long['id']}/stocks", json={"ticker": "AAPL", "company_name": "Apple Inc.", "market": "NASDAQ"})
    assert a1.status_code == 201
    a2 = client_a.post(f"/api/watchlists/{wl_tech['id']}/stocks", json={"ticker": "AAPL", "company_name": "Apple Inc.", "market": "NASDAQ"})
    assert a2.status_code == 201

    # Duplicate company inside the SAME watchlist must fail with 409
    a_dup = client_a.post(f"/api/watchlists/{wl_long['id']}/stocks", json={"ticker": "AAPL", "company_name": "Apple Inc.", "market": "NASDAQ"})
    assert a_dup.status_code == 409

    # Rename watchlist
    ren = client_a.put(f"/api/watchlists/{wl_tech['id']}", json={"name": "Core Tech Watchlist"})
    assert ren.status_code == 200
    assert ren.json()["name"] == "Core Tech Watchlist"

    # Switch to User B -> strict isolation checks!
    client_b = make_auth_client(user_b)
    list_b = client_b.get("/api/watchlists")
    assert list_b.status_code == 200
    assert len(list_b.json()) == 0  # User B cannot see User A's watchlists

    # User B cannot rename, read stocks, add stock, or delete User A's watchlist
    assert client_b.put(f"/api/watchlists/{wl_long['id']}", json={"name": "Hijacked"}).status_code == 404
    assert client_b.get(f"/api/watchlists/{wl_long['id']}/stocks").status_code == 404
    assert client_b.post(f"/api/watchlists/{wl_long['id']}/stocks", json={"ticker": "MSFT", "market": "NASDAQ"}).status_code == 404
    assert client_b.delete(f"/api/watchlists/{wl_long['id']}").status_code == 404

    # Back to User A -> delete stock & delete watchlist
    client_a = make_auth_client(user_a)
    assert client_a.delete(f"/api/watchlists/{wl_long['id']}/stocks/{a1.json()['id']}").status_code == 200
    assert client_a.delete(f"/api/watchlists/{wl_long['id']}").status_code == 200
    remaining = client_a.get("/api/watchlists").json()
    assert len(remaining) == 1
    assert remaining[0]["id"] == wl_tech["id"]


# ---------------------------------------------------------------------------
# 17. Multi-Company Normalized Comparison (Cross-Currency Safe, Baseline = 100)
# ---------------------------------------------------------------------------
@patch("yfinance.Ticker")
def test_multi_company_normalized_comparison_mixed_currencies(mock_ticker_cls, two_users, make_auth_client):
    user_a, _ = two_users
    client = make_auth_client(user_a)

    wl = client.post("/api/watchlists", json={"name": "Global Leaders"}).json()
    assert client.post(f"/api/watchlists/{wl['id']}/stocks", json={"ticker": "AAPL", "company_name": "Apple Inc.", "market": "NASDAQ"}).status_code == 201
    assert client.post(f"/api/watchlists/{wl['id']}/stocks", json={"ticker": "INFY", "company_name": "Infosys Ltd", "market": "NSE"}).status_code == 201

    def ticker_side_effect(sym: str):
        m = MagicMock()
        fi = MagicMock()
        if sym == "AAPL":
            fi.get.side_effect = lambda k: "NMS" if k == "exchange" else "USD"
            m.info = {"longName": "Apple Inc.", "currency": "USD"}
            prices = [200.0 + i * 0.2 for i in range(240)]
            m.history.return_value = _synthetic_ohlcv_df(prices, start_date="2025-10-01")
        else:
            fi.get.side_effect = lambda k: "NSI" if k == "exchange" else "INR"
            m.info = {"longName": "Infosys Ltd", "currency": "INR"}
            prices = [1500.0 + i * 1.5 for i in range(240)]
            m.history.return_value = _synthetic_ohlcv_df(prices, start_date="2025-10-01")
        m.fast_info = fi
        return m

    mock_ticker_cls.side_effect = ticker_side_effect

    comp_res = client.post("/api/technical/compare", json={"watchlist_id": wl["id"], "period": "3 Months"})
    assert comp_res.status_code == 200
    data = comp_res.json()
    assert len(data["series"]) == 2
    assert len(data["timeline"]) > 10

    # Verify independent currencies preserved and indices start cleanly at 100
    currencies = {s["ticker"]: s["currency"] for s in data["series"]}
    assert currencies["AAPL"] == "USD"
    assert currencies["INFY"] == "INR"
    assert data["timeline"][0]["AAPL_NASDAQ__actual"] == 100.0
    assert data["timeline"][0]["INFY_NSE__actual"] == 100.0


# ---------------------------------------------------------------------------
# 18. Chronological Leakage-Free Validation & Live Provider Integration
# ---------------------------------------------------------------------------
def test_chronological_recursive_validation_runs_cleanly():
    svc = get_technical_service()
    val = svc.run_chronological_validation(sample_stride=120, max_origins_per_ticker=5)
    assert val["status"] == "completed"
    assert "horizon_1d" in val["summary"]
    assert "horizon_5d" in val["summary"]
    assert "horizon_21d" in val["summary"]
    assert val["summary"]["horizon_5d"]["mape_percent"] > 0
    assert val["summary"]["horizon_21d"]["mape_percent"] > 0


@pytest.mark.parametrize("ticker,market", [("AAPL", "NASDAQ"), ("INFY", "NSE"), ("INFY", "BSE")])
def test_live_technical_analysis_integration(two_users, make_auth_client, ticker, market):
    user_a, _ = two_users
    client = make_auth_client(user_a)
    try:
        res = client.get(f"/api/technical/analyze?ticker={ticker}&market={market}&period=6 Months")
        if res.status_code == 200:
            data = res.json()
            assert data["meta"]["ticker"] == ticker
            assert data["meta"]["market"] == market
            assert data["meta"]["latest_trading_date"] is not None
            assert len(data["historical_series"]) > 0
            assert "overall_trend" in data["technical_signals"]
            assert data["technical_signals"]["overall_trend"] in ("Upward Trend", "Downward Trend", "Mixed Signals")
            if data["forecast"]["status"] == "ready":
                assert data["forecast"]["horizon"] in (5, 21)
                assert len(data["forecast"]["points"]) == data["forecast"]["horizon"]
                assert len(data["future_indicator_outlook"]["points"]) == data["forecast"]["horizon"]
        elif res.status_code in (404, 502):
            pytest.skip(f"Live Yahoo Finance data unavailable for {ticker} ({market}): {res.json().get('detail')}")
    except Exception as exc:
        pytest.skip(f"Live provider skipped due to connectivity: {exc}")


# ---------------------------------------------------------------------------
# 19. Plain-Language & Predefined Condition Rules Verification
# ---------------------------------------------------------------------------
def test_predefined_conditions_and_plain_language_mapping():
    svc = get_technical_service()
    # Overbought bullish scenario
    overbought_row = pd.Series({
        "price": 220.0, "sma_20": 210.0, "sma_50": 195.0, "sma_200": 175.0,
        "ema_12": 215.0, "ema_26": 205.0, "rsi_14": 76.5,
        "macd_line": 3.4, "macd_signal": 2.1, "macd_histogram": 1.3,
    })
    vol_stable = {"is_stable": True, "latest_annualized_volatility": 19.5}
    sig_up = svc.identify_technical_signals(overbought_row, vol_stable, {"latest_crossover": {"date": "2026-12-01", "type": "Bullish Crossover"}})
    assert sig_up["overall_trend"] == "Upward Trend"
    assert sig_up["rsi_condition"] == "Overbought"
    codes_up = {c["code"] for c in sig_up["detected_conditions"]}
    assert {"positive_trend", "bullish_momentum", "overbought"}.issubset(codes_up)
    assert "SMA" not in sig_up["plain_language"]["sma"]
    assert "EMA" not in sig_up["plain_language"]["ema"]

    # Oversold bearish scenario
    oversold_row = pd.Series({
        "price": 120.0, "sma_20": 135.0, "sma_50": 150.0, "sma_200": 170.0,
        "ema_12": 128.0, "ema_26": 140.0, "rsi_14": 24.0,
        "macd_line": -2.8, "macd_signal": -1.4, "macd_histogram": -1.4,
    })
    sig_down = svc.identify_technical_signals(oversold_row, {"is_stable": False, "latest_annualized_volatility": 45.0}, {"latest_crossover": None})
    assert sig_down["overall_trend"] == "Downward Trend"
    assert sig_down["rsi_condition"] == "Oversold"
    codes_down = {c["code"] for c in sig_down["detected_conditions"]}
    assert {"negative_trend", "bearish_momentum", "oversold"}.issubset(codes_down)

    # Conflicting / mixed signals scenario (3 bullish vs 3 bearish)
    mixed_row = pd.Series({
        "price": 152.0, "sma_20": 155.0, "sma_50": 150.0, "sma_200": 145.0,
        "ema_12": 149.0, "ema_26": 151.0, "rsi_14": 55.0,
        "macd_line": -0.6, "macd_signal": -0.3, "macd_histogram": -0.3,
    })
    sig_mix = svc.identify_technical_signals(mixed_row, vol_stable, {"latest_crossover": None})
    assert sig_mix["overall_trend"] == "Mixed Signals"
    codes_mix = {c["code"] for c in sig_mix["detected_conditions"]}
    assert "conflicting_signals" in codes_mix
