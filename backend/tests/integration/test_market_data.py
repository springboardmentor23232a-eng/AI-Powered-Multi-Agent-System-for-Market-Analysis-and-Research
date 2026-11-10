from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.models import ResearchTask, SourceDocument, User
from app.schemas.claims import ClaimDraft, ClaimType, FactEvidence
from app.services import market_data as md
from app.services.market_data import ProviderError
from app.services.verifier import verify_claims
from tests.fakes import FakeProvider

NOW = datetime(2026, 11, 2, 12, tzinfo=timezone.utc)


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
    assert price_doc.source_url == "https://finance.yahoo.com/quote/TCS.NS"
    assert fin_doc.source_url == "https://finance.yahoo.com/quote/TCS.NS/financials"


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
        source_url=old_url, content_hash=source_hash, content_excerpt="FY2025 revenue=100.0")
    db.add(old_doc); db.commit()
    source_id = old_doc.source_id

    result = md.get_financials(db, provider, "TCS", task_id=task.task_id, now=NOW)

    db.refresh(old_doc)
    assert old_doc.source_id == source_id
    assert old_doc.task_id == task.task_id
    assert old_doc.content_hash == source_hash
    assert old_doc.source_url == result.url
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


def test_unfinished_daily_bar_dropped_before_1600_ist(db):
    from tests.fakes import make_ohlcv
    # 2026-11-02 is a Monday (trading day)
    # 08:00 UTC = 13:30 IST (before 16:00 IST cutoff)
    before_cutoff = datetime(2026, 11, 2, 8, 0, tzinfo=timezone.utc)
    # 11:00 UTC = 16:30 IST (after 16:00 IST cutoff)
    after_cutoff = datetime(2026, 11, 2, 11, 0, tzinfo=timezone.utc)

    df_with_today = make_ohlcv(n=120, end="2026-11-02")

    # 1. Before 16:00 IST: latest bar (2026-11-02) is intraday and must be dropped
    res_before = md.get_prices(db, FakeProvider(df=df_with_today.copy()), "TCS_INTRADAY", now=before_cutoff)
    assert res_before.rows[-1]["date"] == "2026-10-30"  # Previous trading day (Friday)
    issues_before = {i.code for i in res_before.validation.issues}
    assert "unfinished_daily_bar" in issues_before

    # 2. After 16:00 IST: settled close bar (2026-11-02) is preserved
    res_after = md.get_prices(db, FakeProvider(df=df_with_today.copy()), "INFY_SETTLED", now=after_cutoff)
    assert res_after.rows[-1]["date"] == "2026-11-02"
    issues_after = {i.code for i in res_after.validation.issues}
    assert "unfinished_daily_bar" not in issues_after
