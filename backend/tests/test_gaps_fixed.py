from sqlalchemy import create_engine, inspect

from app.database import Base, ensure_schema_columns
from app.models import AgentResult, ResearchReport, ResearchTask, SourceDocument
from app.services.llm_supervisor import (
    SUPERVISOR_TOOLS,
    llm_plan_research,
    llm_synthesize_report,
)


def test_aligned_database_columns_present():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    ensure_schema_columns(engine)
    inspector = inspect(engine)

    task_cols = {c["name"] for c in inspector.get_columns(ResearchTask.__tablename__)}
    report_cols = {c["name"] for c in inspector.get_columns(ResearchReport.__tablename__)}
    agent_cols = {c["name"] for c in inspector.get_columns(AgentResult.__tablename__)}
    source_cols = {c["name"] for c in inspector.get_columns(SourceDocument.__tablename__)}

    assert "completed_at" in task_cols
    assert {"summary", "limitations"}.issubset(report_cols)
    assert "error_message" in agent_cols
    assert {"source_type", "published_at", "retrieved_at", "content_hash"}.issubset(source_cols)


def test_llm_supervisor_tools_and_fallback():
    tool_names = {t.name for t in SUPERVISOR_TOOLS}
    assert {
        "lookup_company_fundamentals",
        "lookup_technical_indicators",
        "lookup_news_sentiment",
        "lookup_risk_assessment",
    }.issubset(tool_names)

    plan = llm_plan_research("AAPL", 2024, "1 Year", "NASDAQ")
    assert plan["steps"][0] == "Fundamental Analysis"
    assert plan["steps"][-1] == "Report synthesis"
    assert plan["rationale"]

    synthesis = llm_synthesize_report({
        "company": {"ticker": "AAPL", "company_name": "Apple Inc.", "market": "NASDAQ", "currency": "USD"},
        "year": 2024,
        "report_brief": {"facts": ["Annual revenue: 391,035.00 million USD"], "calculated_metrics": [], "interpretations": [], "conflicts": [], "limitations": []},
    })
    assert "synthesis_mode" in synthesis
    assert len(synthesis["available_tools"]) == 4
