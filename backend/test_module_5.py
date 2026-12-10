import sys
import os
sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))

from fastapi.testclient import TestClient
from app.main import app
from app.utils.news_agent import analyze_news_sentiment
from app.routes.dashboard_routes import generate_synthesis_report

client = TestClient(app)


def test_module_5():
    print("=" * 70)
    print("MODULE 5: NEWS & SENTIMENT ANALYSIS AGENT VERIFICATION SUITE")
    print("=" * 70)

    res_us = analyze_news_sentiment("AAPL")
    assert res_us["ticker"] == "AAPL"
    assert "Calibrated Linear SVC" in res_us["model_used"]
    assert res_us["overall_sentiment"] in ("Positive", "Negative", "Neutral", "Neutral / Mixed")
    assert "conflict_audit" in res_us
    assert "articles" in res_us and len(res_us["articles"]) > 0
    first_art = res_us["articles"][0]
    assert first_art["link"].startswith("http")
    assert first_art["published_at"]
    print(f"[PASS 1] AAPL News: {res_us['overall_sentiment']} ({res_us['sentiment_score']}/100) | Articles={res_us['total_articles']} | Model={res_us['model_used']}")

    resp = client.get("/api/stocks/INFY.NS/news")
    assert resp.status_code == 200, f"Unexpected status: {resp.status_code} {resp.text}"
    data = resp.json()
    assert data["ticker"] == "INFY.NS"
    assert "sentiment_breakdown" in data
    print(f"[PASS 2] GET /api/stocks/INFY.NS/news -> HTTP 200 OK | Articles={data['total_articles']}")

    company, summary, content, limitations, f_res, f_err, t_res, t_err, n_res, n_err = generate_synthesis_report("AAPL", "NASDAQ", "6 Months")
    assert "### 4. News and Sentiment Summary\n" in content
    assert "### 4. News and Sentiment Summary [COMING SOON]" not in content
    assert "Overall News Sentiment" in content
    assert n_res is not None and n_err is None
    print("[PASS 3] Synthesis report includes live '### 4. News and Sentiment Summary' & DB payload")

    print("\nALL MODULE 5 TESTS PASSED!")


if __name__ == "__main__":
    test_module_5()
