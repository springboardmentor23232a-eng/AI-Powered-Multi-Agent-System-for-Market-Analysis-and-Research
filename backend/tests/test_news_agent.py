import pytest
from app.agents.news_agent import NewsSentimentAgent
from app.schemas import NewsSentimentOutput

def test_sentiment_lexicon_classification():
    """
    Validates classification of positive, negative, and neutral financial headlines.
    """
    agent = NewsSentimentAgent()
    
    pos_res = agent._classify_article("Company reports record quarterly profit surge and dividend expansion")
    assert pos_res["sentiment"] == "POSITIVE"
    assert pos_res["sentiment_score"] > 0
    assert pos_res["category"] == "Earnings & Financials"

    neg_res = agent._classify_article("SEBI orders investigation into penalty and default risk")
    assert neg_res["sentiment"] == "NEGATIVE"
    assert neg_res["sentiment_score"] < 0
    assert neg_res["category"] == "Regulatory & Governance"

    neu_res = agent._classify_article("Board scheduled to convene regular annual meeting")
    assert neu_res["sentiment"] == "NEUTRAL"
    assert neu_res["sentiment_score"] == 0.0

    # Acquisition + uncertainty check
    acq_res = agent._classify_article("Company may acquire rival firm in talks, sources say")
    assert acq_res["category"] == "Acquisitions & Mergers"
    assert acq_res["is_uncertain"] is True
    assert acq_res["why_it_matters"]


def test_news_agent_schema_conformance():
    """
    Validates NewsSentimentAgent schema conformance with Pydantic model.
    """
    agent = NewsSentimentAgent()
    result = agent.analyze(ticker="RELIANCE", market="NSE", period="1y")

    assert result["ticker"] == "RELIANCE"
    assert "overall_sentiment" in result
    assert "sentiment_distribution" in result
    assert "articles" in result
    assert "sentiment_summary" in result
    assert "conflicting_reports" in result
    assert "uncertain_information" in result
    assert "corporate_event_details" in result
    assert "data_source" in result

    # Validate with Pydantic
    pydantic_obj = NewsSentimentOutput(**result)
    assert pydantic_obj.ticker == "RELIANCE"
    for art in pydantic_obj.articles:
        assert art.source_url.startswith("http")
        assert bool(art.published_at)

