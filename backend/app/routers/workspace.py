import hashlib
import json
import logging
from datetime import datetime, timezone
from uuid import UUID, uuid4
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..dependencies import get_current_user, require_csrf_for_cookie_auth
from ..models import (
    AgentResult,
    ResearchReport,
    ResearchTask,
    SavedStock,
    SourceDocument,
    User,
    UserPreference,
)
from ..services.fundamentals import SOURCE, FundamentalsUnavailable, catalog, fundamental_findings
from ..services.prices import PRICE_SOURCE, WINDOWS
from ..services.research import report_pdf, run_research
from ..services.reporting import report_brief, report_markdown, selected_report
from ..services.yahoo_finance import yahoo_finance_service

from ..schemas import (
    PreferenceResponse,
    PreferenceUpdate,
    ResearchReportResponse,
    ResearchTaskCreate,
    ResearchTaskResponse,
    SavedStockResponse,
    StockCreate,
)

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/api",
    tags=["research workspace"],
    dependencies=[Depends(require_csrf_for_cookie_auth)],
)

def get_or_create_preferences(db: Session, user_id: UUID) -> UserPreference:
    preferences = db.scalar(
        select(UserPreference).where(UserPreference.user_id == user_id)
    )
    if preferences is None:
        preferences = UserPreference(user_id=user_id)
        db.add(preferences)
        db.commit()
        db.refresh(preferences)
    return preferences


@router.get("/stocks/search")
def search_stocks(
    q: str = Query(min_length=1, max_length=80),
    market: str = Query(default="ALL"),
    current_user: User = Depends(get_current_user),
):
    return catalog(q, market.strip().upper())[:12]


@router.get("/watchlist", response_model=list[SavedStockResponse])
def get_watchlist(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return list(
        db.scalars(
            select(SavedStock)
            .where(SavedStock.user_id == current_user.user_id)
            .order_by(SavedStock.created_at.desc())
        ).all()
    )


@router.post(
    "/watchlist",
    response_model=SavedStockResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_to_watchlist(
    payload: StockCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ticker = payload.ticker.strip().upper()
    existing = db.scalar(
        select(SavedStock).where(
            SavedStock.user_id == current_user.user_id,
            SavedStock.ticker == ticker,
            SavedStock.market == payload.market,
        )
    )
    if existing:
        raise HTTPException(
            status_code=409, detail="This stock is already in your watchlist."
        )

    saved = SavedStock(
        user_id=current_user.user_id,
        ticker=ticker,
        company_name=payload.company_name.strip(),
        market=payload.market,
    )
    db.add(saved)
    db.commit()
    db.refresh(saved)
    return saved


@router.delete("/watchlist/{saved_stock_id}", response_model=dict)
def remove_from_watchlist(
    saved_stock_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    saved = db.scalar(
        select(SavedStock).where(
            SavedStock.saved_stock_id == saved_stock_id,
            SavedStock.user_id == current_user.user_id,
        )
    )
    if saved is None:
        raise HTTPException(status_code=404, detail="Saved stock not found.")
    db.delete(saved)
    db.commit()
    return {"message": "Stock removed from your watchlist."}


@router.get("/preferences", response_model=PreferenceResponse)
def get_preferences(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return get_or_create_preferences(db, current_user.user_id)


@router.put("/preferences", response_model=PreferenceResponse)
def update_preferences(
    payload: PreferenceUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    preferences = get_or_create_preferences(db, current_user.user_id)
    preferences.market = payload.market
    preferences.analysis_period = payload.analysis_period
    preferences.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(preferences)
    return preferences


@router.get("/research-tasks", response_model=list[ResearchTaskResponse])
def get_research_history(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return list(
        db.scalars(
            select(ResearchTask)
            .where(ResearchTask.user_id == current_user.user_id)
            .order_by(ResearchTask.created_at.desc())
        ).all()
    )


@router.post(
    "/research-tasks",
    response_model=ResearchTaskResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_research_task(
    payload: ResearchTaskCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    preferences = db.scalar(select(UserPreference).where(UserPreference.user_id == current_user.user_id))
    period = payload.analysis_period or (preferences.analysis_period if preferences else "1 Year")
    if period not in WINDOWS:
        raise HTTPException(status_code=422, detail="Unsupported analysis period.")
    market = resolve_research_market(payload.ticker, payload.market)
    task = ResearchTask(
        task_id=uuid4(),
        user_id=current_user.user_id,
        ticker=payload.ticker.strip().upper(),
        company_name=payload.company_name,
        market=market,
        analysis_period=period,
        status="Processing",
    )
    db.add(task)
    execute_research_task(db, task, payload.fiscal_year, period, market, payload.source)
    db.refresh(task)
    return task


def resolve_research_market(ticker, market):
    supported = {"NSE", "BSE", "NASDAQ", "NYSE"}
    market = (market or "ALL").strip().upper()
    if market in supported:
        return market
    symbol = ticker.strip().upper()
    if market == "ALL":
        if symbol.endswith(".NS"):
            return "NSE"
        if symbol.endswith(".BO"):
            return "BSE"
        matches = catalog(symbol)
        match = next((item for item in matches if item["ticker"] == symbol), None)
        if match and match["market"] in supported:
            return match["market"]
        for item in yahoo_finance_service.search(symbol, market="ALL"):
            if item["ticker"].upper() == symbol and item.get("market") in supported:
                return item["market"]
    raise HTTPException(status_code=422, detail="Choose a supported exchange for this company (NSE, BSE, NASDAQ or NYSE).")


def execute_research_task(db, task, year, period, market, source=None):
    request = {"ticker": task.ticker, "year": year, "period": period, "market": market, "source": source}
    supervisor = next((row for row in task.agent_results if row.agent_name == "Supervisor"), None)
    if supervisor is None:
        supervisor = AgentResult(result_id=uuid4(), agent_name="Supervisor")
        task.agent_results.append(supervisor)
    supervisor.status = "Processing"
    supervisor.created_at = datetime.now(timezone.utc)
    supervisor.result = {"request": request, "progress": [], "coverage": "in progress"}
    task.status = "Processing"
    task.analysis_period = period
    task.market = market
    db.commit()

    def record_progress(progress):
        supervisor.result = progress
        db.commit()

    try:
        analysis = run_research(task.ticker, year, period, market, source, on_progress=record_progress)
        if analysis is None:
            raise HTTPException(status_code=404, detail="No annual statements are available for this ticker and fiscal year.")
        company = analysis["company"]
        task.ticker = company["ticker"]
        task.company_name = company["company_name"]
        # The account database stores the requested time window; fiscal year belongs to the report.
        task.market = market
        task.analysis_period = period
        save_analysis(task, analysis)
        db.commit()
    except Exception as exc:
        db.rollback()
        logger.exception("Research task %s failed", task.task_id)
        task.status = "Failed"
        task.completed_at = datetime.now(timezone.utc)
        supervisor.status = "Failed"
        supervisor.error_message = str(exc)
        progress = supervisor.result or {}
        supervisor.result = {**progress, "coverage": "interrupted",
                             "progress": [{**item, "status": "interrupted"} if item["status"] == "running" else item
                                          for item in progress.get("progress", [])]}
        task.updated_at = datetime.now(timezone.utc)
        db.commit()
        if isinstance(exc, FundamentalsUnavailable):
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        raise


def _parse_iso_dt(value):
    if not value:
        return None
    if isinstance(value, datetime):
        return value
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None


def _source_hash(*parts):
    payload = "|".join("" if p is None else str(p) for p in parts)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def save_analysis(task, analysis):
    company = analysis["company"]
    contents = json.dumps(analysis, allow_nan=False)
    brief = analysis.get("report_brief") or {}
    summary_text = "\n".join(analysis.get("summary") or []) or None
    limitations_text = "\n".join(brief.get("limitations") or []) or None
    now_utc = datetime.now(timezone.utc)
    if task.report is None:
        task.report = ResearchReport(
            report_id=uuid4(),
            report_content=contents,
            summary=summary_text,
            limitations=limitations_text,
        )
    else:
        task.report.report_content = contents
        task.report.summary = summary_text
        task.report.limitations = limitations_text
    task.status = "Completed"
    task.updated_at = now_utc
    task.completed_at = now_utc
    task.agent_results.append(AgentResult(
        result_id=uuid4(), agent_name="Fundamental Analysis", result=analysis, status="Completed",
    ))
    tech_ok = analysis["technical"]["status"] == "ready"
    task.agent_results.append(AgentResult(
        result_id=uuid4(), agent_name="Technical Analysis",
        result=analysis["technical"],
        status="Completed" if tech_ok else "Failed",
        error_message=None if tech_ok else analysis["technical"].get("reason"),
    ))
    task.agent_results.append(AgentResult(
        result_id=uuid4(), agent_name="Risk Assessment", result=analysis["risk_analysis"], status="Completed",
    ))
    supervisor = next((row for row in task.agent_results if row.agent_name == "Supervisor"), None)
    if supervisor is None:
        supervisor = AgentResult(result_id=uuid4(), agent_name="Supervisor")
        task.agent_results.append(supervisor)
    supervisor.result = analysis["supervisor"]
    supervisor.status = "Completed"
    module5 = analysis["news_sentiment"]
    news_ok = module5["status"] in {"ready", "empty", "partial"}
    task.agent_results.append(AgentResult(
        result_id=uuid4(), agent_name="News and Sentiment Analysis", result=module5,
        status="Completed" if news_ok else "Failed",
        error_message=None if news_ok else module5.get("reason"),
    ))
    for item in module5.get("official_announcements", {}).get("items", []):
        pub_dt = _parse_iso_dt(item.get("published_at"))
        ret_dt = _parse_iso_dt(module5.get("official_announcements", {}).get("retrieved_at")) or now_utc
        task.source_documents.append(SourceDocument(
            document_id=uuid4(),
            source_name=item["publisher"],
            source_type="Official announcement (Module 5)",
            source_url=item["url"],
            published_at=pub_dt,
            retrieved_at=ret_dt,
            content_hash=_source_hash(item["publisher"], item["url"], item.get("published_at")),
            document_metadata={"data_type": "Official announcement (Module 5)", "published_at": item["published_at"]},
        ))
    for item in module5["items"]:
        pub_dt = _parse_iso_dt(item.get("published_at"))
        ret_dt = _parse_iso_dt(module5.get("retrieved_at")) or now_utc
        src_name = item["publisher"] or module5["source"]
        task.source_documents.append(SourceDocument(
            document_id=uuid4(),
            source_name=src_name,
            source_type="News headline (Module 5)",
            source_url=item["url"],
            published_at=pub_dt,
            retrieved_at=ret_dt,
            content_hash=_source_hash(src_name, item["url"], item.get("title"), item.get("published_at")),
            document_metadata={
                "data_type": "News headline (Module 5)",
                "published_at": item["published_at"],
                "retrieval_timestamp": module5["retrieved_at"],
            },
        ))
    sources = [(company.get("data_source", SOURCE), "Annual statements")]
    if analysis["prices"]["bars"]:
        sources.append((PRICE_SOURCE, "Daily OHLCV"))
    technical = analysis.get("technical") or {}
    if technical.get("status") == "ready" and technical.get("source") and technical.get("source") != PRICE_SOURCE:
        sources.append((technical["source"], "Daily OHLCV (Module 4)"))
    if analysis["news"]["items"]:
        sources.append(("news.csv", "Headlines"))
    for source, data_type in sources:
        meta = {"data_type": data_type, "year": analysis["year"]}
        url = None
        ret_dt = now_utc
        if data_type == "Annual statements":
            url = company.get("source_url")
            if company.get("retrieved_at"):
                meta["retrieval_timestamp"] = company["retrieved_at"]
                ret_dt = _parse_iso_dt(company["retrieved_at"]) or now_utc
        elif data_type == "Daily OHLCV (Module 4)":
            url = technical.get("source_url")
            if technical.get("retrieved_at"):
                meta["retrieval_timestamp"] = technical["retrieved_at"]
                ret_dt = _parse_iso_dt(technical["retrieved_at"]) or now_utc
            if technical.get("as_of"):
                meta["as_of"] = technical["as_of"]
        task.source_documents.append(SourceDocument(
            document_id=uuid4(),
            source_name=source,
            source_type=data_type,
            source_url=url,
            retrieved_at=ret_dt,
            content_hash=_source_hash(source, data_type, url, analysis["year"]),
            document_metadata=meta,
        ))
    forecast_source = analysis["prediction"].get("source")
    if forecast_source and forecast_source.get("period"):
        ret_dt = _parse_iso_dt(forecast_source.get("retrieved_at")) or now_utc
        task.source_documents.append(SourceDocument(
            document_id=uuid4(),
            source_name=forecast_source["name"],
            source_type="FY2026 forecast inputs",
            source_url=forecast_source["url"],
            retrieved_at=ret_dt,
            content_hash=_source_hash(forecast_source["name"], forecast_source["url"], forecast_source["period"]),
            document_metadata={
                "data_type": "FY2026 forecast inputs",
                "year": analysis["prediction"]["input_year"],
                "retrieval_timestamp": forecast_source["retrieved_at"],
                "period": forecast_source["period"],
            },
        ))



def owned_research_task(db, user_id, task_id, *, lock=False):
    query = select(ResearchTask).where(
        ResearchTask.task_id == task_id,
        ResearchTask.user_id == user_id,
    )
    task = db.scalar(query.with_for_update() if lock else query)
    if task is None:
        raise HTTPException(status_code=404, detail="Research task not found.")
    return task


def workflow_payload(task, supervisor):
    return {
        "task_id": task.task_id, "status": task.status, "ticker": task.ticker,
        "company_name": task.company_name, "market": task.market, "period": task.analysis_period,
        "created_at": task.created_at, "workflow": supervisor.result if supervisor else None,
    }


@router.get("/research-workflows/latest")
def latest_research_workflow(
    current_user: User = Depends(get_current_user), db: Session = Depends(get_db),
):
    row = db.execute(
        select(ResearchTask, AgentResult)
        .join(AgentResult, AgentResult.task_id == ResearchTask.task_id)
        .where(ResearchTask.user_id == current_user.user_id, AgentResult.agent_name == "Supervisor")
        .order_by(AgentResult.created_at.desc(), AgentResult.result_id.desc())
        .limit(1)
    ).first()
    return workflow_payload(*row) if row else None


@router.get("/research-tasks/{task_id}/workflow")
def get_research_workflow(
    task_id: UUID, current_user: User = Depends(get_current_user), db: Session = Depends(get_db),
):
    task = owned_research_task(db, current_user.user_id, task_id)
    supervisor = next((row for row in task.agent_results if row.agent_name == "Supervisor"), None)
    return workflow_payload(task, supervisor)


@router.get("/research-tasks/{task_id}/report", response_model=ResearchReportResponse)
def get_research_report(
    task_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    task = owned_research_task(db, current_user.user_id, task_id)
    if task.report is None or not task.report.report_content:
        raise HTTPException(status_code=404, detail="This task needs a research result. Select Generate report.")
    response = ResearchReportResponse.model_validate(task.report)
    try:
        analysis = json.loads(response.report_content)
    except ValueError:
        return response
    if isinstance(analysis, dict) and analysis.get("company") and analysis.get("history"):
        if "fundamental" not in analysis:
            analysis["fundamental"] = fundamental_findings(analysis)
        analysis["report_brief"] = report_brief(analysis)
        return response.model_copy(update={"report_content": json.dumps(analysis, allow_nan=False)})
    return response


@router.post("/research-tasks/{task_id}/report", response_model=ResearchReportResponse)
def generate_research_report(
    task_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    task = owned_research_task(db, current_user.user_id, task_id, lock=True)
    if task.report and task.report.report_content:
        if task.status != "Completed":
            task.status = "Completed"
            db.commit()
        return task.report

    if task.status == "Processing":
        raise HTTPException(status_code=409, detail="This research task is still running.")
    supervisor = next((row for row in task.agent_results if row.agent_name == "Supervisor"), None)
    request = (supervisor.result or {}).get("request", {}) if supervisor else {}
    period = request.get("period") or (task.analysis_period if task.analysis_period in WINDOWS else "1 Year")
    fiscal = task.analysis_period.removeprefix("FY")
    year = request.get("year", int(fiscal) if fiscal != task.analysis_period and fiscal.isdecimal() else None)
    market = resolve_research_market(task.ticker, request.get("market") or task.market)
    execute_research_task(db, task, year, period, market, request.get("source"))
    return task.report


@router.get("/sources")
def list_sources(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    records = db.execute(
        select(SourceDocument, ResearchTask.ticker)
        .join(ResearchTask, SourceDocument.task_id == ResearchTask.task_id)
        .where(ResearchTask.user_id == current_user.user_id)
        .order_by(SourceDocument.created_at.desc(), SourceDocument.document_id)
        .limit(100)
    )
    return [{"document_id": source.document_id, "task_id": source.task_id, "ticker": ticker,
             "source": source.source_name, "timestamp": source.created_at,
             "metadata": source.document_metadata} for source, ticker in records]


ExportAnalysis = Literal["fundamental", "technical", "news", "risk", "supervisor"]


def export_report_content(task_id, current_user, db):
    report = get_research_report(task_id, current_user, db)
    try:
        content = json.loads(report.report_content or "null")
    except ValueError:
        content = report.report_content
    return report, content


@router.get("/research-tasks/{task_id}/pdf")
def download_pdf(task_id: UUID, sections: list[ExportAnalysis] | None = Query(default=None),
                 current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    report, content = export_report_content(task_id, current_user, db)
    return Response(report_pdf(content, "Stock Research Report", report.created_at, sections), media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="research-{task_id}.pdf"'})


@router.get("/research-tasks/{task_id}/markdown")
def download_markdown(task_id: UUID, sections: list[ExportAnalysis] | None = Query(default=None),
                      current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    report, content = export_report_content(task_id, current_user, db)
    return Response(report_markdown(content, report.created_at, sections), media_type="text/markdown",
                    headers={"Content-Disposition": f'attachment; filename="research-{task_id}.md"'})


@router.get("/research-tasks/{task_id}/json")
def download_json(task_id: UUID, sections: list[ExportAnalysis] | None = Query(default=None),
                  current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    report, content = export_report_content(task_id, current_user, db)
    content = selected_report(content, sections)
    if isinstance(content, dict):
        content = {**content, "report_brief": report_brief(content), "report_saved_at": report.created_at.isoformat()}
    return Response(json.dumps(content, ensure_ascii=False, indent=2, allow_nan=False), media_type="application/json",
                    headers={"Content-Disposition": f'attachment; filename="research-{task_id}.json"'})
