from datetime import datetime

from sqlalchemy import Boolean, DateTime, JSON, String
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Mapped, mapped_column

from database import Base


class NewsArticle(Base):
    __tablename__ = "news_articles"

    ticker: Mapped[str] = mapped_column(String(30), primary_key=True)
    article_key: Mapped[str] = mapped_column(String(64), primary_key=True)
    official: Mapped[bool] = mapped_column(Boolean, primary_key=True)
    provider: Mapped[str] = mapped_column(String(60))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    analysis: Mapped[dict] = mapped_column(JSON)


def save_articles(db, ticker, articles, retrieved_at):
    if not articles:
        return
    statement = insert(NewsArticle).values([
        {
            "ticker": ticker, "article_key": article["id"], "official": article["official"],
            "provider": article["provider"], "analysis": article, "retrieved_at": retrieved_at,
            "published_at": datetime.fromisoformat(article["published_at"]) if article["published_at"] else None,
        }
        for article in sorted(articles, key=lambda item: (item["id"], item["official"]))
    ])
    statement = statement.on_conflict_do_update(
        index_elements=["ticker", "article_key", "official"],
        set_={key: statement.excluded[key] for key in ("provider", "analysis", "retrieved_at", "published_at")},
        where=NewsArticle.retrieved_at <= statement.excluded.retrieved_at,
    )
    db.execute(statement)
