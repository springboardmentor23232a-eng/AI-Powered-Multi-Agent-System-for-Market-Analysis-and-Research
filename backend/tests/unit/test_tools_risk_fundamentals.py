import math

import numpy as np
import pytest

from app.tools import (book_value_per_share, cagr, cash_conversion, current_ratio, debt_to_assets,
                       debt_to_equity, eps, growth_rate, historical_volatility, interest_coverage,
                       margin, max_drawdown, net_debt, pb_ratio, peer_median, peer_rank, pe_ratio,
                       ps_ratio, roa, roe, run_tool, total_return)
from app.evaluation.reference import reference_value

TOL = 1e-9


def test_max_drawdown_hand_value():
    # peak 120 -> trough 80 = -33.33%; later 130 is a new high
    assert max_drawdown([100, 120, 90, 110, 80, 130]) == pytest.approx(-1 / 3, abs=TOL)
    assert max_drawdown([1, 2, 3, 4]) == 0.0
    assert max_drawdown([5]) is None and max_drawdown([1, 0, 2]) is None


def test_volatility_reference():
    rng = np.random.default_rng(7)
    p = list(100 * np.exp(np.cumsum(rng.normal(0, 0.01, 300))))
    # independent pure-python reference
    r = [math.log(p[i] / p[i - 1]) for i in range(1, len(p))]
    mean = sum(r) / len(r)
    var = sum((x - mean) ** 2 for x in r) / (len(r) - 1)
    assert historical_volatility(p) == pytest.approx(math.sqrt(var) * math.sqrt(252), abs=1e-12)
    assert historical_volatility([100.0] * 50) == pytest.approx(0.0, abs=1e-12)
    assert historical_volatility([1, 2]) is None


def test_total_return():
    assert total_return([100, 150]) == pytest.approx(0.5)
    assert total_return([0, 10]) is None


def test_growth_and_cagr():
    assert growth_rate(110, 100) == pytest.approx(0.10)
    assert growth_rate(90, 100) == pytest.approx(-0.10)
    assert growth_rate(10, 0) is None and growth_rate(10, -5) is None and growth_rate(None, 5) is None
    assert cagr(100, 121, 2) == pytest.approx(0.10)
    assert cagr(100, 50, 0) is None and cagr(-1, 5, 2) is None


def test_margins_and_leverage():
    assert margin(20, 100) == pytest.approx(0.20)
    assert margin(20, 0) is None
    assert debt_to_equity(30, 80) == pytest.approx(0.375)
    assert debt_to_equity(30, 0) is None and debt_to_equity(30, -10) is None


def test_roe_end_and_average_equity():
    assert roe(15, 80) == pytest.approx(15 / 80)
    assert roe(15, 80, 70) == pytest.approx(15 / 75)
    assert roe(15, -80) is None and roe(None, 80) is None


def test_valuation_ratios():
    e = eps(15e9, 5e9)
    b = book_value_per_share(80e9, 5e9)
    assert e == pytest.approx(3.0) and b == pytest.approx(16.0)
    assert pe_ratio(60, e) == pytest.approx(20.0)
    assert pb_ratio(60, b) == pytest.approx(3.75)
    assert pe_ratio(60, -2.0) is None      # negative earnings: P/E is not meaningful
    assert pb_ratio(60, -1.0) is None
    assert eps(10, 0) is None and pe_ratio(float("nan"), 3) is None


def test_registry_for_ratio_claims():
    assert run_tool("roe", {"net_income": 15, "equity_end": 80}) == pytest.approx(0.1875)
    assert run_tool("max_drawdown", {"values": [100, 50, 75]}) == pytest.approx(-0.5)
    assert run_tool("pe_ratio", {"price": 60, "earnings_per_share": -1}) is None


def test_peer_median_derives_ratios_from_raw_inputs_and_requires_two_peers():
    peers = [
        {"net_income": 10, "revenue": 100, "total_debt": 20, "total_equity": 50,
         "equity_begin": 40, "fiscal_year": 2025, "equity_begin_fiscal_year": 2024,
         "roe_basis": "average_equity"},
        {"net_income": 30, "revenue": 100, "total_debt": 15, "total_equity": 75,
         "equity_begin": 65, "fiscal_year": 2025, "equity_begin_fiscal_year": 2024,
         "roe_basis": "average_equity"},
        {"net_income": None, "revenue": 0, "total_debt": 5, "total_equity": 0,
         "equity_begin": None, "fiscal_year": 2025, "equity_begin_fiscal_year": None,
         "roe_basis": "closing_equity_fallback"},
    ]

    for metric, expected in (("net_margin", 0.2), ("roe", (10 / 45 + 30 / 70) / 2),
                             ("debt_to_equity", 0.3)):
        inputs = {"metric": metric, "fiscal_year": 2025, "peers": peers}
        assert peer_median(**inputs) == pytest.approx(expected)
        assert run_tool("peer_median", inputs) == pytest.approx(expected)
        assert reference_value("peer_median", inputs) == pytest.approx(expected)
    assert peer_median("net_margin", peers[:1], 2025) is None
    assert peer_median("net_margin", peers[2:], 2025) is None


def test_peer_median_excludes_zero_negative_and_missing_denominators():
    peers = [
        {"net_income": 10, "revenue": 100, "total_debt": 20, "total_equity": 50,
         "equity_begin": 40, "fiscal_year": 2025, "equity_begin_fiscal_year": 2024,
         "roe_basis": "average_equity"},
        {"net_income": 20, "revenue": 200, "total_debt": 10, "total_equity": 100,
         "equity_begin": None, "fiscal_year": 2025, "equity_begin_fiscal_year": None,
         "roe_basis": "closing_equity_fallback"},
        {"net_income": 30, "revenue": 0, "total_debt": 5, "total_equity": 0,
         "equity_begin": None, "fiscal_year": 2025, "equity_begin_fiscal_year": None,
         "roe_basis": "closing_equity_fallback"},
        {"net_income": 40, "revenue": -10, "total_debt": 5, "total_equity": -10,
         "equity_begin": -20, "fiscal_year": 2025, "equity_begin_fiscal_year": 2024,
         "roe_basis": "average_equity"},
        {"net_income": 50, "revenue": None, "total_debt": 5, "total_equity": None,
         "equity_begin": None, "fiscal_year": 2025, "equity_begin_fiscal_year": None,
         "roe_basis": "closing_equity_fallback"},
    ]

    assert peer_median("net_margin", peers, 2025) == pytest.approx(0.1)
    assert peer_median("roe", peers, 2025) == pytest.approx((10 / 45 + 20 / 100) / 2)
    assert peer_median("debt_to_equity", peers, 2025) == pytest.approx((20 / 50 + 10 / 100) / 2)

    invalid_only = [
        {"net_income": 10, "revenue": 0, "total_debt": 5, "total_equity": 0},
        {"net_income": 10, "revenue": -1, "total_debt": 5, "total_equity": -1},
        {"net_income": None, "revenue": None, "total_debt": None, "total_equity": None},
    ]
    for peer in invalid_only:
        peer.update(fiscal_year=2025, equity_begin_fiscal_year=None, roe_basis="closing_equity_fallback")
    assert peer_median("net_margin", invalid_only, 2025) is None
    assert peer_median("roe", invalid_only, 2025) is None
    assert peer_median("debt_to_equity", invalid_only, 2025) is None


def test_m3_extended_ratios_match_registry_and_independent_reference():
    cases = [
        ("ps_ratio", ps_ratio, {"price": 100.0, "revenue": 500.0, "shares": 10.0}, 2.0),
        ("roa", roa, {"net_income": 30.0, "assets_end": 220.0, "assets_begin": 180.0}, 0.15),
        ("net_debt", net_debt, {"total_debt": 80.0, "cash": 25.0}, 55.0),
        ("debt_to_assets", debt_to_assets, {"total_debt": 80.0, "total_assets": 200.0}, 0.4),
        ("interest_coverage", interest_coverage, {"ebit": 60.0, "interest_expense": -15.0}, 4.0),
        ("current_ratio", current_ratio, {"current_assets": 150.0, "current_liabilities": 75.0}, 2.0),
        ("cash_conversion", cash_conversion, {"operating_cash_flow": 45.0, "net_income": 30.0}, 1.5),
    ]
    for name, fn, inputs, expected in cases:
        assert fn(**inputs) == pytest.approx(expected, abs=TOL)
        assert run_tool(name, inputs) == pytest.approx(expected, abs=TOL)
        assert reference_value(name, inputs) == pytest.approx(expected, abs=TOL)

    # Edge-case guards return None
    assert ps_ratio(100, 0, 10) is None
    assert roa(10, 0) is None
    assert debt_to_assets(10, 0) is None
    assert interest_coverage(50, 0) is None
    assert current_ratio(50, 0) is None
    assert cash_conversion(50, -10) is None


def test_m3_peer_rank_and_extended_peer_median():
    peers = [
        {"fiscal_year": 2025, "net_income": 10.0, "revenue": 100.0, "gross_profit": 40.0,
         "operating_income": 15.0, "total_assets": 200.0, "total_debt": 40.0, "total_equity": 100.0},
        {"fiscal_year": 2025, "net_income": 30.0, "revenue": 100.0, "gross_profit": 60.0,
         "operating_income": 35.0, "total_assets": 200.0, "total_debt": 20.0, "total_equity": 100.0},
    ]
    assert peer_median("gross_margin", peers, 2025) == pytest.approx(0.5)
    assert reference_value("peer_median", {"metric": "gross_margin", "peers": peers, "fiscal_year": 2025}) == pytest.approx(0.5)
    assert peer_median("roa", peers, 2025) == pytest.approx(0.10)
    # Higher is better for net_margin: target 0.25 ranks 2 of 3 (behind 0.30, ahead of 0.10)
    rank_nm = {"metric": "net_margin", "target_value": 0.25, "peers": peers, "fiscal_year": 2025}
    assert peer_rank(**rank_nm) == {"rank": 2, "total": 3}
    assert run_tool("peer_rank", rank_nm) == {"rank": 2, "total": 3}
    assert reference_value("peer_rank", rank_nm) == {"rank": 2, "total": 3}
    # Lower is better for debt_to_assets: target 0.05 ranks 1 of 3
    rank_da = {"metric": "debt_to_assets", "target_value": 0.05, "peers": peers, "fiscal_year": 2025}
    assert peer_rank(**rank_da) == {"rank": 1, "total": 3}
