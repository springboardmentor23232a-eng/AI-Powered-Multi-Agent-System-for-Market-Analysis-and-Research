import json
from datetime import datetime, timezone
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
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

from ..schemas import (
    PreferenceResponse,
    PreferenceUpdate,
    ResearchReportResponse,
    ResearchTaskCreate,
    ResearchTaskResponse,
    SavedStockResponse,
    StockCreate,
)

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
    task = ResearchTask(
        task_id=uuid4(),
        user_id=current_user.user_id,
        ticker=payload.ticker.strip().upper(),
        company_name=payload.company_name,
        market=payload.market or "ALL",
        analysis_period=f"FY{payload.fiscal_year}" if payload.fiscal_year is not None else period,
        status="Processing",
    )
    supervisor = AgentResult(result_id=uuid4(), agent_name="Supervisor", result={}, status="Processing")
    task.agent_results.append(supervisor)
    db.add(task)
    db.commit()

    def record_progress(progress):
        supervisor.result = progress
        db.commit()

    try:
        analysis = run_research(payload.ticker, payload.fiscal_year, period, payload.market, payload.source,
                                on_progress=record_progress)
        if analysis is None:
            raise HTTPException(status_code=404, detail="No annual statements are available for this ticker and fiscal year.")
        company = analysis["company"]
        task.ticker = company["ticker"]
        task.company_name = company["company_name"]
        task.market = company["market"]
        task.analysis_period = f"FY{analysis['year']}"
        save_analysis(task, analysis)
        db.commit()
    except Exception as exc:
        db.rollback()
        task.status = "Failed"
        supervisor.status = "Failed"
        progress = supervisor.result or {}
        supervisor.result = {**progress, "coverage": "interrupted",
                             "progress": [{**item, "status": "interrupted"} if item["status"] == "running" else item
                                          for item in progress.get("progress", [])]}
        task.updated_at = datetime.now(timezone.utc)
        db.commit()
        if isinstance(exc, FundamentalsUnavailable):
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        raise
    db.refresh(task)
    return task


def save_analysis(task, analysis):
    company = analysis["company"]
    contents = json.dumps(analysis, allow_nan=False)
    if task.report is None:
        task.report = ResearchReport(report_id=uuid4(), report_content=contents)
    else:
        task.report.report_content = contents
    task.status = "Completed"
    task.updated_at = datetime.now(timezone.utc)
    task.agent_results.append(AgentResult(
        result_id=uuid4(), agent_name="Fundamental Analysis", result=analysis, status="Completed",
    ))
    task.agent_results.append(AgentResult(
        result_id=uuid4(), agent_name="Technical Analysis",
        result=analysis["technical"],
        status="Completed" if analysis["technical"]["status"] == "ready" else "Unavailable",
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
    task.agent_results.append(AgentResult(
        result_id=uuid4(), agent_name="News and Sentiment Analysis", result=module5,
        status="Completed" if module5["status"] in {"ready", "empty"} else "Unavailable",
    ))
    for item in module5.get("official_announcements", {}).get("items", []):
        task.source_documents.append(SourceDocument(
            document_id=uuid4(), source_name=item["publisher"], source_url=item["url"],
            document_metadata={"data_type": "Official announcement (Module 5)", "published_at": item["published_at"]},
        ))
    for item in module5["items"]:
        task.source_documents.append(SourceDocument(
            document_id=uuid4(), source_name=item["publisher"] or module5["source"],
            source_url=item["url"], document_metadata={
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
        if data_type == "Annual statements":
            url = company.get("source_url")
            if company.get("retrieved_at"):
                meta["retrieval_timestamp"] = company["retrieved_at"]
        elif data_type == "Daily OHLCV (Module 4)":
            url = technical.get("source_url")
            if technical.get("retrieved_at"):
                meta["retrieval_timestamp"] = technical["retrieved_at"]
            if technical.get("as_of"):
                meta["as_of"] = technical["as_of"]
        task.source_documents.append(SourceDocument(
            document_id=uuid4(), source_name=source, source_url=url, document_metadata=meta,
        ))
    forecast_source = analysis["prediction"].get("source")
    if forecast_source and forecast_source.get("period"):
        task.source_documents.append(SourceDocument(
            document_id=uuid4(), source_name=forecast_source["name"],
            source_url=forecast_source["url"],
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
    if isinstance(analysis, dict) and analysis.get("company") and analysis.get("history") and "fundamental" not in analysis:
        analysis["fundamental"] = fundamental_findings(analysis)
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
    period = task.analysis_period if task.analysis_period in WINDOWS else "1 Year"
    fiscal = task.analysis_period.removeprefix("FY")
    year = int(fiscal) if fiscal != task.analysis_period and fiscal.isdecimal() else None
    try:
        analysis = run_research(task.ticker, year, period, task.market)
    except FundamentalsUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    if analysis is None:
        raise HTTPException(status_code=404, detail="No annual financial statements were found for this task.")
    save_analysis(task, analysis)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        task = owned_research_task(db, current_user.user_id, task_id)
        if not task.report or not task.report.report_content:
            raise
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


@router.get("/research-tasks/{task_id}/pdf")
def download_pdf(task_id: UUID, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    report = get_research_report(task_id, current_user, db)
    try:
        content = json.loads(report.report_content or "null")
    except ValueError:
        content = report.report_content
    return Response(report_pdf(content, "Stock Research Report"), media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="research-{task_id}.pdf"'})
