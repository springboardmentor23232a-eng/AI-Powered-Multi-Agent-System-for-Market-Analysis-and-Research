from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import select

from app.models import ResearchTask, SourceDocument, User
from app.schemas.claims import ClaimDraft, ClaimType, FactEvidence
from app.services import market_data as md
from app.services.market_data import ProviderError
from app.services.verifier import verify_claims
from tests.fakes import FakeProvider

NOW = datetime(2026, 11, 2, 12, tzinfo=timezone.utc)


def ist_datetime(year, month, day, hour, minute=0):
    return datetime(year, month, day, hour, minute, tzinfo=ZoneInfo("Asia/Kolkata")).astimezone(timezone.utc)


def test_ticker_normalization():
    assert md.normalize_ticker(" tcs.ns ") == "TCS"
    assert md.provider_symbol("tcs", "NSE") == "TCS.NS"


def test_cache_hit_avoids_second_provider_call(db):
    p = FakeProvider()
    a = md.get_prices(db, p, "TCS", now=NOW)
    b = md.get_prices(db, p, "TCS", now=NOW + timedelta(hours=1))
    assert p.calls == 1 and not a.source.from_cache and b.source.from_cache
    assert a.source.content_hash == b.source.content_hash and len(a.rows) == 120


def test_expired_cache_refetches(db):
    p = FakeProvider()
    md.get_prices(db, p, "TCS", now=NOW)
    md.get_prices(db, p, "TCS", now=NOW + timedelta(hours=13))
    assert p.calls == 2


def test_provider_failure_falls_back_to_stale_snapshot(db):
    md.get_prices(db, FakeProvider(), "TCS", now=NOW)
    res = md.get_prices(db, FakeProvider(fail=True), "TCS", now=NOW + timedelta(days=2))
    assert res.source.stale_cache
    assert "provider_unavailable" in {i.code for i in res.validation.issues}


def test_provider_failure_without_cache_raises(db):
    with pytest.raises(ProviderError):
        md.get_prices(db, FakeProvider(fail=True), "TCS", now=NOW)


def test_as_of_replay_excludes_future_rows(db):
    res = md.get_prices(db, FakeProvider(), "TCS", period="3mo", as_of=date(2026, 9, 15), now=NOW)
    assert res.rows and res.rows[-1]["date"] <= "2026-09-15"
    assert res.rows[0]["date"] >= "2026-06-15"


def test_source_document_logged_for_task(db):
    user = User(email="u@x.com", password_hash="x")
    db.add(user); db.commit()
    task = ResearchTask(user_id=user.user_id, ticker="TCS")
    db.add(task); db.commit()
    md.get_prices(db, FakeProvider(), "TCS", task_id=task.task_id, now=NOW)
    md.get_financials(db, FakeProvider(), "TCS", task_id=task.task_id, now=NOW)
    docs = db.scalars(select(SourceDocument)).all()
    assert {d.source_type for d in docs} == {"price", "financials"}
    assert all(len(d.content_hash) == 64 for d in docs)
    price_doc = next(d for d in docs if d.source_type == "price")
    fin_doc = next(d for d in docs if d.source_type == "financials")
    assert price_doc.source_url == "https://finance.yahoo.com/quote/TCS.NS/history/"
    assert fin_doc.source_url == "https://finance.yahoo.com/quote/TCS.NS/financials/"


@pytest.mark.parametrize("old_url", [None, "https://legacy.example/financials"])
def test_existing_financials_document_syncs_excerpt_and_url_and_fact_verifies(db, old_url):
    user = User(email="profile-excerpt@x.com", password_hash="x")
    db.add(user); db.commit()
    task = ResearchTask(user_id=user.user_id, ticker="TCS")
    db.add(task); db.commit()
    provider = FakeProvider()
    payload = provider.get_financials("TCS.NS")
    source_hash = md.content_hash(payload)
    old_doc = SourceDocument(
        task_id=task.task_id, source_type="financials", title="TCS.NS financials",
        source_url=old_url, content_hash=source_hash,
        content_excerpt="legacy quote retained\nFY2025 revenue=100.0")
    db.add(old_doc); db.commit()
    source_id = old_doc.source_id

    result = md.get_financials(db, provider, "TCS", task_id=task.task_id, now=NOW)

    db.refresh(old_doc)
    assert old_doc.source_id == source_id
    assert old_doc.task_id == task.task_id
    assert old_doc.content_hash == source_hash
    assert old_doc.source_url == result.url
    assert "legacy quote retained" in old_doc.content_excerpt
    assert "profile.longName=\"Test Co\"" in old_doc.content_excerpt
    quote = md.profile_line("longName", payload["profile"]["longName"])
    fact = ClaimDraft(
        claim_id="fundamental-overview-name", agent="fundamental", type=ClaimType.FACT,
        text="Company name: Test Co",
        evidence=FactEvidence(content_hash=result.source.content_hash,
                              source_document_id=result.source.source_document_id,
                              source_url=result.url, quote=quote),
    )
    verified = verify_claims(db, task.task_id, [fact])[0]
    assert verified.verified and verified.verification_note is None


def test_financials_report_missing_fields(db):
    res = md.get_financials(db, FakeProvider(), "TCS", now=NOW)
    assert "missing_total_debt" in {i.code for i in res.issues}


def test_same_day_bar_retrieved_before_close_is_dropped(db):
    from tests.fakes import make_ohlcv
    before_close = ist_datetime(2026, 11, 2, 13, 50)
    df_with_today = make_ohlcv(n=120, end="2026-11-02")

    res = md.get_prices(db, FakeProvider(df=df_with_today), "TCS_INTRADAY", now=before_close)

    assert res.rows[-1]["date"] == "2026-10-30"
    assert "unfinished_session_dropped" in {i.code for i in res.validation.issues}
    assert "unfinished_daily_bar" not in {i.code for i in res.validation.issues}


def test_same_day_bar_retrieved_after_close_is_kept(db):
    from tests.fakes import make_ohlcv
    after_close = ist_datetime(2026, 11, 2, 17, 0)
    df_with_today = make_ohlcv(n=120, end="2026-11-02")

    res = md.get_prices(db, FakeProvider(df=df_with_today), "TCS_SETTLED", now=after_close)

    assert res.rows[-1]["date"] == "2026-11-02"
    assert "unfinished_session_dropped" not in {i.code for i in res.validation.issues}


def test_weekday_morning_snapshot_with_yesterdays_bar_is_kept(db):
    from tests.fakes import make_ohlcv
    retrieval = ist_datetime(2026, 11, 3, 8, 0)
    yesterday = make_ohlcv(n=120, end="2026-11-02")

    res = md.get_prices(db, FakeProvider(df=yesterday), "TCS_MORNING", now=retrieval)

    assert res.rows[-1]["date"] == "2026-11-02"
    assert "unfinished_session_dropped" not in {i.code for i in res.validation.issues}


@pytest.mark.parametrize("retrieval", [
    ist_datetime(2026, 11, 7, 8, 0),
    ist_datetime(2026, 11, 3, 8, 0),
])
def test_nontrading_day_snapshot_keeps_previous_available_bar(db, retrieval):
    from tests.fakes import make_ohlcv
    previous_session = make_ohlcv(n=120, end="2026-11-02")

    res = md.get_prices(db, FakeProvider(df=previous_session), f"TCS_{retrieval:%Y%m%d}", now=retrieval)

    assert res.rows[-1]["date"] == "2026-11-02"
    assert "unfinished_session_dropped" not in {i.code for i in res.validation.issues}


def test_preclose_snapshot_is_refetched_after_close_on_next_day(db):
    from tests.fakes import make_ohlcv
    provider = FakeProvider(df=make_ohlcv(n=120, end="2026-11-02"))
    before_close = ist_datetime(2026, 11, 2, 13, 50)
    next_morning = ist_datetime(2026, 11, 3, 8, 0)

    first = md.get_prices(db, provider, "TCS_REFRESH", now=before_close)
    second = md.get_prices(db, provider, "TCS_REFRESH", now=next_morning)

    assert first.rows[-1]["date"] == "2026-10-30"
    assert second.rows[-1]["date"] == "2026-11-02"
    assert provider.calls == 2
    assert not second.source.from_cache


def test_replay_does_not_apply_live_unfinished_bar_filter(db):
    from tests.fakes import make_ohlcv
    retrieval = ist_datetime(2026, 11, 2, 13, 50)
    same_day = make_ohlcv(n=120, end="2026-11-02")

    res = md.get_prices(db, FakeProvider(df=same_day), "TCS_REPLAY",
                        as_of=date(2026, 11, 2), now=retrieval)

    assert res.rows[-1]["date"] == "2026-11-02"
    assert "unfinished_session_dropped" not in {i.code for i in res.validation.issues}


def test_m2_4_extended_statements_excerpt_and_m2_5_local_timestamp(db):
    ext_fin = {
        "profile": {"longName": "Test Co", "exchange": "NSI", "currency": "INR"},
        "annual": [{
            "year": 2025, "revenue": 100.0, "gross_profit": 45.0, "operating_income": 20.0,
            "net_income": 15.0, "total_assets": 200.0, "total_liabilities": 120.0,
            "total_debt": 30.0, "total_equity": 80.0, "cash": 25.0,
            "operating_cash_flow": 22.0, "capital_expenditure": -5.0, "free_cash_flow": 17.0,
        }],
    }
    p = FakeProvider(financials=ext_fin)
    prices = md.get_prices(db, p, "TCS", market="NSE", now=NOW)
    fin = md.get_financials(db, p, "TCS", market="NSE", now=NOW)
    assert prices.source.timezone == "Asia/Kolkata"
    assert prices.source.retrieved_at_local and "IST" in prices.source.retrieved_at_local
    assert fin.source.timezone == "Asia/Kolkata"
    assert fin.source.retrieved_at_local and "IST" in fin.source.retrieved_at_local
    assert fin.as_of == date(2026, 11, 2)
    excerpt = md.financials_excerpt(ext_fin["annual"], ext_fin["profile"])
    assert 'profile.exchange="NSI"' in excerpt
    assert "FY2025 gross_profit=45.0" in excerpt
    assert "FY2025 free_cash_flow=17.0" in excerpt


def test_m2_7_us_market_close_cutoff_america_new_york(db):
    from tests.fakes import make_ohlcv
    ny_tz = ZoneInfo("America/New_York")
    # 15:50 ET is before 16:30 ET close+buffer -> same-day bar dropped
    pre_close_ny = datetime(2026, 11, 2, 15, 50, tzinfo=ny_tz).astimezone(timezone.utc)
    same_day = make_ohlcv(n=120, end="2026-11-02")
    res = md.get_prices(db, FakeProvider(df=same_day), "AAPL", market="NASDAQ", now=pre_close_ny)
    assert res.symbol == "AAPL"
    assert res.rows[-1]["date"] == "2026-10-30"
    assert "unfinished_session_dropped" in {i.code for i in res.validation.issues}
    assert res.source.timezone == "America/New_York"
