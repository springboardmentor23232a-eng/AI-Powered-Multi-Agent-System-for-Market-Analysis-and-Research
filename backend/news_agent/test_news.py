import unittest
from datetime import datetime, timezone
from unittest.mock import patch

import requests
from defusedxml.ElementTree import fromstring
from fastapi import FastAPI
from fastapi.testclient import TestClient

from news_agent.analysis import analyze, summarize
from news_agent.router import router
from news_agent.sources import APPLE, YAHOO, get_items


def article(title, url, source, official=False):
    return {
        "title": title, "url": url, "source": source, "official": official,
        "provider": source, "excerpt": "Pending further review. The statement was issued today.",
        "published_at": datetime.now(timezone.utc).isoformat(),
    }


class NewsTests(unittest.TestCase):
    def test_model_events_deduplication_and_conflict(self):
        articles = analyze([
            article("Regulator approves Apple acquisition of Example Corp", "https://example.com/1", "News A"),
            article("Regulator approves Apple acquisition of Example Corp", "https://example.com/1?utm_source=test", "News A"),
            article("Regulator blocks Apple acquisition of Example Corp", "https://example.org/2", "News B"),
            article("Apple announces quarterly results", "https://apple.com/3", APPLE, True),
        ])
        self.assertEqual(len(articles), 3)
        self.assertEqual([a["event"] for a in articles], ["Acquisitions", "Acquisitions", "Earnings"])
        self.assertEqual(articles[0]["conflicts"][0]["url"], articles[1]["url"])
        self.assertEqual(len(articles[2]["uncertainty"]), 1)
        self.assertEqual(sum(row["count"] for row in summarize(articles)["distribution"]), 3)

    def test_filters_and_preserves_publication_date(self):
        now = datetime.now(timezone.utc)
        feed = fromstring(f"""<rss><channel>
          <item><title>ITC announces earnings</title><link>https://example.org/itc</link>
          <pubDate>{now.isoformat()}</pubDate><source>Example</source></item>
          <item><title>Unrelated company results</title><link>https://example.org/other</link></item>
        </channel></rss>""")
        with patch("news_agent.sources.feed", return_value=feed.findall(".//item")):
            items = get_items({"name": "ITC", "ticker": "ITC.NS"}, YAHOO)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["published_at"], now.isoformat())
        self.assertEqual(items[0]["url"], "https://example.org/itc")

    def test_route_auth_and_provider_failure(self):
        from auth import get_current_user
        from database import get_db
        from types import SimpleNamespace
        from unittest.mock import MagicMock

        app = FastAPI()
        app.include_router(router)
        db = MagicMock()
        app.dependency_overrides[get_db] = lambda: db
        db.scalar.return_value = 12
        with TestClient(app) as client:
            self.assertEqual(client.get("/stocks/AAPL/news-analysis").status_code, 401)
            app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(user_id=1)
            with patch("news_agent.router.get_items", side_effect=requests.Timeout):
                response = client.get("/stocks/AAPL/news-analysis")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["official_availability"], "source_unavailable")
        self.assertEqual(data["articles"], [])
        self.assertEqual(data["research_task_id"], 12)
        self.assertEqual(data["sources"][APPLE]["status"], "failed")
