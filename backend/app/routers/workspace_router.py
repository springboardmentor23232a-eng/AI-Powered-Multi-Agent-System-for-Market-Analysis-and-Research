import json
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.database import get_db
from app.models import (
    PortfolioHolding,
    PortfolioOrder,
    ResearchTask,
    SavedStock,
    SourceDocument,
    User,
    UserPreference,
)
from app.schemas import (
    HoldingResponse,
    MarketType,
    PeriodType,
    PreferenceResponse,
    PreferenceUpdate,
    ResearchRequest,
    ResearchTaskResponse,
    SavedStockCreate,
    SavedStockResponse,
    TradeOrderRequest,
    TradeOrderResponse,
)
from app.services.market_data import (
    fetch_company_fundamentals,
    fetch_stock_history,
    search_companies,
)
from app.services.fundamental_agent import run_fundamental_analysis
from app.services.technical_agent import run_technical_analysis
from app.services.sentiment_agent import run_sentiment_analysis
from pydantic import BaseModel
from app.services.risk_agent import run_risk_analysis
from app.services.supervisor_agent import run_supervisor_orchestration
from app.services.report_generator import (
    generate_ai_research_report,
    render_report_markdown,
    render_report_pdf_bytes,
)
from app.services.research_graph import run_stock_research

router = APIRouter(prefix="/api/workspace", tags=["Research Workspace"])


def _serialize_task(task: ResearchTask) -> ResearchTaskResponse:
    report_data = json.loads(task.report_json) if task.report_json else None
    return ResearchTaskResponse(
        task_id=task.task_id,
        ticker=task.ticker,
        company_name=task.company_name,
        market=task.market,
        analysis_period=task.analysis_period,
        status=task.status,
        error_message=task.error_message,
        summary_markdown=task.summary_markdown,
        report_data=report_data,
        created_at=task.created_at,
        completed_at=task.completed_at,
    )


def _record_source(
    db: Session,
    user_id: int,
    ticker: str,
    market: str,
    source_name: str,
    source_url: str,
    data_type: str,
    task_id: int | None = None,
):
    doc = SourceDocument(
        user_id=user_id,
        task_id=task_id,
        ticker=ticker.upper(),
        market=market.upper(),
        source_name=source_name,
        source_url=source_url,
        data_type=data_type,
        retrieved_at=datetime.now(timezone.utc),
    )
    db.add(doc)
    db.commit()


@router.get("/preferences", response_model=PreferenceResponse)
def get_preferences(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    pref = db.query(UserPreference).filter(UserPreference.user_id == current_user.user_id).first()
    if not pref:
        pref = UserPreference(user_id=current_user.user_id, market="NSE", analysis_period="1Y")
        db.add(pref)
        db.commit()
        db.refresh(pref)
    return pref


@router.put("/preferences", response_model=PreferenceResponse)
def update_preferences(
    payload: PreferenceUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    pref = db.query(UserPreference).filter(UserPreference.user_id == current_user.user_id).first()
    if not pref:
        pref = UserPreference(
            user_id=current_user.user_id,
            market=payload.market,
            analysis_period=payload.analysis_period,
        )
        db.add(pref)
    else:
        pref.market = payload.market
        pref.analysis_period = payload.analysis_period
    db.commit()
    db.refresh(pref)
    return pref


@router.get("/stocks/search")
def search_stock(
    query: str = Query(..., min_length=1),
    market: MarketType = Query("NSE"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        result = search_companies(query=query, market=market)
        _record_source(
            db=db,
            user_id=current_user.user_id,
            ticker=query.upper()[:32],
            market=market,
            source_name=result["data_source"],
            source_url=result["source_url"],
            data_type="COMPANY_SEARCH",
        )
        return result
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))


@router.get("/stocks/ohlcv")
def get_stock_ohlcv(
    ticker: str = Query(..., min_length=1),
    market: MarketType = Query("NSE"),
    period: PeriodType = Query("1Y"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        data = fetch_stock_history(ticker=ticker, market=market, analysis_period=period)
        _record_source(
            db=db,
            user_id=current_user.user_id,
            ticker=ticker,
            market=market,
            source_name=data["data_source"],
            source_url=data["source_url"],
            data_type="HISTORICAL_OHLCV",
        )
        return data
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))


@router.get("/stocks/fundamentals")
def get_stock_fundamentals(
    ticker: str = Query(..., min_length=1),
    market: MarketType = Query("NSE"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        data = fetch_company_fundamentals(ticker=ticker, market=market)
        _record_source(
            db=db,
            user_id=current_user.user_id,
            ticker=ticker,
            market=market,
            source_name=data["data_source"],
            source_url=data["source_url"],
            data_type="PROFILE_AND_FINANCIALS",
        )
        return data
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))


@router.get("/watchlist", response_model=list[SavedStockResponse])
def list_watchlist(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return (
        db.query(SavedStock)
        .filter(SavedStock.user_id == current_user.user_id)
        .order_by(SavedStock.created_at.desc())
        .all()
    )


@router.post("/watchlist", response_model=SavedStockResponse, status_code=status.HTTP_201_CREATED)
def add_to_watchlist(
    payload: SavedStockCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    existing = (
        db.query(SavedStock)
        .filter(SavedStock.user_id == current_user.user_id, SavedStock.ticker == payload.ticker)
        .first()
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"{payload.ticker} is already in your watchlist.",
        )

    item = SavedStock(
        user_id=current_user.user_id,
        ticker=payload.ticker,
        company_name=payload.company_name or payload.ticker,
        market=payload.market,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


@router.delete("/watchlist/{saved_stock_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_from_watchlist(
    saved_stock_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    item = (
        db.query(SavedStock)
        .filter(
            SavedStock.saved_stock_id == saved_stock_id,
            SavedStock.user_id == current_user.user_id,
        )
        .first()
    )
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Saved stock not found.")
    db.delete(item)
    db.commit()


@router.get("/research", response_model=list[ResearchTaskResponse])
def list_research_history(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    tasks = (
        db.query(ResearchTask)
        .filter(ResearchTask.user_id == current_user.user_id)
        .order_by(ResearchTask.created_at.desc())
        .all()
    )
    return [_serialize_task(t) for t in tasks]


@router.post("/research", response_model=ResearchTaskResponse, status_code=status.HTTP_201_CREATED)
def start_research(
    payload: ResearchRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    pref = db.query(UserPreference).filter(UserPreference.user_id == current_user.user_id).first()
    market = payload.market or (pref.market if pref else "NSE")
    period = payload.analysis_period or (pref.analysis_period if pref else "1Y")

    task = ResearchTask(
        user_id=current_user.user_id,
        ticker=payload.ticker,
        market=market,
        analysis_period=period,
        status="Processing",
    )
    db.add(task)
    db.commit()
    db.refresh(task)

    try:
        output = run_stock_research(ticker=payload.ticker, market=market, analysis_period=period)
        market_data = output["market_data"]
        task.company_name = market_data["company_name"]
        task.report_json = json.dumps(market_data)
        task.summary_markdown = output["analyst_report_md"]
        task.status = "Completed"
        task.completed_at = datetime.now(timezone.utc)
        _record_source(
            db=db,
            user_id=current_user.user_id,
            task_id=task.task_id,
            ticker=payload.ticker,
            market=market,
            source_name=market_data.get("data_source", "Yahoo Finance (yfinance)"),
            source_url=market_data.get("source_url", f"https://finance.yahoo.com/quote/{payload.ticker}"),
            data_type="OHLCV_AND_FINANCIALS",
        )
    except Exception as exc:
        task.status = "Failed"
        task.error_message = str(exc)
        task.completed_at = datetime.now(timezone.utc)

    db.commit()
    db.refresh(task)
    return _serialize_task(task)


@router.get("/research/{task_id}", response_model=ResearchTaskResponse)
def get_research_task(
    task_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    task = (
        db.query(ResearchTask)
        .filter(ResearchTask.task_id == task_id, ResearchTask.user_id == current_user.user_id)
        .first()
    )
    if not task:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Research task not found.")
    return _serialize_task(task)


@router.get("/portfolio", response_model=list[HoldingResponse])
def list_portfolio(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return (
        db.query(PortfolioHolding)
        .filter(PortfolioHolding.user_id == current_user.user_id, PortfolioHolding.quantity > 0)
        .order_by(PortfolioHolding.updated_at.desc())
        .all()
    )


@router.get("/orders", response_model=list[TradeOrderResponse])
def list_orders(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return (
        db.query(PortfolioOrder)
        .filter(PortfolioOrder.user_id == current_user.user_id)
        .order_by(PortfolioOrder.created_at.desc())
        .all()
    )


@router.post("/orders", response_model=TradeOrderResponse, status_code=status.HTTP_201_CREATED)
def place_order(
    payload: TradeOrderRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        quote = fetch_stock_history(ticker=payload.ticker, market=payload.market, analysis_period="1M")
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))

    price = float(quote["metrics"]["latest_price"])
    currency = quote["currency"]
    company_name = quote["company_name"]
    total_amount = round(price * payload.quantity, 2)

    holding = (
        db.query(PortfolioHolding)
        .filter(
            PortfolioHolding.user_id == current_user.user_id,
            PortfolioHolding.ticker == payload.ticker,
            PortfolioHolding.market == payload.market,
        )
        .first()
    )

    if payload.side == "BUY":
        if holding:
            new_qty = holding.quantity + payload.quantity
            holding.average_price = round(
                ((holding.average_price * holding.quantity) + total_amount) / new_qty, 2
            )
            holding.quantity = new_qty
            holding.company_name = company_name
        else:
            holding = PortfolioHolding(
                user_id=current_user.user_id,
                ticker=payload.ticker,
                company_name=company_name,
                market=payload.market,
                quantity=payload.quantity,
                average_price=price,
                currency=currency,
            )
            db.add(holding)
    else:
        if not holding or holding.quantity < payload.quantity:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Insufficient shares of {payload.ticker} to sell.",
            )
        holding.quantity -= payload.quantity

    order = PortfolioOrder(
        user_id=current_user.user_id,
        ticker=payload.ticker,
        company_name=company_name,
        market=payload.market,
        side=payload.side,
        quantity=payload.quantity,
        price_per_share=price,
        total_amount=total_amount,
        currency=currency,
        status="Executed",
    )
    db.add(order)
    db.commit()
    db.refresh(order)
    return order



@router.post("/agents/fundamental")
def run_fundamental_agent_endpoint(
    payload: ResearchRequest,
    current_user: User = Depends(get_current_user),
):
    try:
        return run_fundamental_analysis(ticker=payload.ticker, market=payload.market or "NSE")
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))


@router.post("/agents/technical")
def run_technical_agent_endpoint(
    payload: ResearchRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        saved = db.query(SavedStock).filter(SavedStock.user_id == current_user.user_id).all()
        watchlist_items = [(w.ticker, w.market) for w in saved]
        return run_technical_analysis(
            ticker=payload.ticker,
            market=payload.market or "NSE",
            analysis_period=payload.analysis_period or "1Y",
            watchlist_items=watchlist_items,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))


@router.post("/agents/sentiment")
def run_sentiment_agent_endpoint(
    payload: ResearchRequest,
    current_user: User = Depends(get_current_user),
):
    try:
        return run_sentiment_analysis(
            ticker=payload.ticker,
            market=payload.market or "NSE",
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))


@router.post("/agents/risk")
def run_risk_agent_endpoint(
    payload: ResearchRequest,
    current_user: User = Depends(get_current_user),
):
    try:
        return run_risk_analysis(
            ticker=payload.ticker,
            market=payload.market or "NSE",
            analysis_period=payload.analysis_period or "1Y",
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))


class SupervisorRequest(BaseModel):
    ticker: str
    market: str = "NSE"
    analysis_period: str = "1Y"
    research_query: str = ""


@router.post("/agents/supervisor")
def run_supervisor_agent_endpoint(
    payload: SupervisorRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        saved = db.query(SavedStock).filter(SavedStock.user_id == current_user.user_id).all()
        watchlist_items = [(w.ticker, w.market) for w in saved]
        return run_supervisor_orchestration(
            ticker=payload.ticker,
            market=payload.market or "NSE",
            analysis_period=payload.analysis_period or "1Y",
            research_query=payload.research_query or "",
            watchlist_items=watchlist_items,
            max_retries=2,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))


class SupervisorPdfRequest(BaseModel):
    ticker: str
    market: str = "NSE"
    analysis_period: str = "1Y"
    research_query: str = ""
    final_report: str = ""
    conflicts: list[dict] = []


def _wrap_long_tokens(text: str, max_len: int = 65) -> str:
    parts = []
    for word in (text or "").split(" "):
        if len(word) > max_len:
            parts.extend(word[i : i + max_len] for i in range(0, len(word), max_len))
        else:
            parts.append(word)
    return " ".join(parts)


@router.post("/agents/supervisor/pdf")
def download_supervisor_report_pdf(
    payload: SupervisorPdfRequest,
    current_user: User = Depends(get_current_user),
):
    import importlib
    from datetime import datetime
    FPDF = importlib.import_module("fpdf").FPDF

    class ReportPDF(FPDF):
        def footer(self):
            self.set_y(-13)
            self.set_draw_color(203, 213, 225)
            self.line(self.l_margin, self.get_y(), self.w - self.r_margin, self.get_y())
            self.set_font("Helvetica", "", 8)
            self.set_text_color(100, 116, 139)
            self.set_x(self.l_margin)
            self.cell(0, 7, _safe_ascii(f"{payload.ticker} ({payload.market}) - Supervisor Research Report  |  Page {self.page_no()}"), align="R")

    pdf = ReportPDF()
    pdf.set_margins(14, 14, 14)
    pdf.set_auto_page_break(auto=True, margin=18)
    pdf.add_page()
    content_w = pdf.w - pdf.l_margin - pdf.r_margin

    # --- Top Executive Banner ---
    pdf.set_fill_color(15, 23, 42)  # slate-900
    pdf.rect(0, 0, pdf.w, 34, "F")
    pdf.set_fill_color(79, 70, 229)  # indigo-600 accent stripe
    pdf.rect(0, 34, pdf.w, 2.5, "F")

    pdf.set_xy(pdf.l_margin, 8)
    pdf.set_font("Helvetica", "B", 16)
    pdf.set_text_color(255, 255, 255)
    pdf.cell(content_w, 8, _safe_ascii(f"{payload.ticker} ({payload.market}) - Supervisor Research Report"), ln=True)

    pdf.set_x(pdf.l_margin)
    pdf.set_font("Helvetica", "", 9.5)
    pdf.set_text_color(203, 213, 225)
    pdf.cell(content_w, 6, _safe_ascii(f"Period: {payload.analysis_period}   |   Multi-Agent Equity Research Synthesis"), ln=True)

    # --- Metadata Summary Row ---
    pdf.set_y(42)
    meta_items = [
        ("Ticker", payload.ticker),
        ("Market", payload.market),
        ("Period", payload.analysis_period),
        ("Conflicts", str(len(payload.conflicts or []))),
        ("Generated", datetime.now().strftime("%Y-%m-%d")),
    ]
    cell_w = content_w / len(meta_items)
    for label, val in meta_items:
        x = pdf.get_x()
        y = pdf.get_y()
        pdf.set_fill_color(241, 245, 249)
        pdf.set_draw_color(203, 213, 225)
        pdf.rect(x, y, cell_w - 2, 13, "FD")
        pdf.set_xy(x + 2, y + 1.5)
        pdf.set_font("Helvetica", "B", 7)
        pdf.set_text_color(100, 116, 139)
        pdf.cell(cell_w - 6, 4, _safe_ascii(label.upper()), ln=False)
        pdf.set_xy(x + 2, y + 6)
        pdf.set_font("Helvetica", "B", 9.5)
        pdf.set_text_color(15, 23, 42)
        pdf.cell(cell_w - 6, 5, _safe_ascii(val), ln=False)
        pdf.set_xy(x + cell_w, y)
    pdf.set_y(60)

    def section_header(title: str):
        if pdf.get_y() > 255:
            pdf.add_page()
        y = pdf.get_y()
        pdf.set_fill_color(224, 231, 255)  # indigo-100
        pdf.rect(pdf.l_margin, y, content_w, 8, "F")
        pdf.set_fill_color(79, 70, 229)  # indigo-600 left bar
        pdf.rect(pdf.l_margin, y, 2.2, 8, "F")
        pdf.set_xy(pdf.l_margin + 5, y + 1)
        pdf.set_font("Helvetica", "B", 10.5)
        pdf.set_text_color(30, 27, 75)
        pdf.cell(content_w - 6, 6, _safe_ascii(title), ln=True)
        pdf.ln(2.5)

    # --- Research Request Box ---
    section_header("Research Request")
    pdf.set_font("Helvetica", "", 9.5)
    pdf.set_text_color(30, 41, 59)
    pdf.set_x(pdf.l_margin + 1)
    req_text = payload.research_query or f"Comprehensive multi-agent equity research for {payload.ticker} ({payload.market}, {payload.analysis_period})"
    pdf.multi_cell(content_w - 2, 5.2, _wrap_long_tokens(_safe_ascii(req_text)))
    pdf.ln(4)

    # --- Conflicting Findings ---
    if payload.conflicts:
        section_header("Conflicting Findings (Risk Analysis Agent)")
        for c in payload.conflicts:
            agents = _safe_ascii(str(c.get("agents", "Conflict")))
            severity = _safe_ascii(str(c.get("severity", "Info")))
            detail = _safe_ascii(str(c.get("detail", "")))
            if pdf.get_y() > 260:
                pdf.add_page()
            y_start = pdf.get_y()
            pdf.set_font("Helvetica", "B", 9)
            if severity.lower() in ("high", "critical"):
                pdf.set_text_color(159, 18, 57)
            elif severity.lower() == "moderate":
                pdf.set_text_color(146, 64, 14)
            else:
                pdf.set_text_color(30, 64, 175)
            pdf.set_x(pdf.l_margin + 3)
            pdf.cell(content_w - 4, 5, _safe_ascii(f"[{severity}]  {agents}"), ln=True)
            pdf.set_font("Helvetica", "", 9)
            pdf.set_text_color(51, 65, 85)
            pdf.set_x(pdf.l_margin + 3)
            pdf.multi_cell(content_w - 6, 4.8, _wrap_long_tokens(detail))
            pdf.set_draw_color(226, 232, 240)
            pdf.line(pdf.l_margin + 3, pdf.get_y() + 1, pdf.w - pdf.r_margin - 2, pdf.get_y() + 1)
            pdf.ln(3)
        pdf.ln(2)

    # --- Final Orchestrated Report (Structured Sections) ---
    section_header("Final Orchestrated Research Report")
    raw_lines = [p.strip() for p in (payload.final_report or "No report content.").splitlines() if p.strip()]
    for idx, para in enumerate(raw_lines):
        if pdf.get_y() > 258:
            pdf.add_page()
        colon_pos = para.find(":")
        is_title = idx == 0 and colon_pos == -1
        is_labeled = 0 < colon_pos < 55 and not para.startswith("http")
        if is_title:
            pdf.set_font("Helvetica", "B", 10.5)
            pdf.set_text_color(15, 23, 42)
            pdf.set_x(pdf.l_margin + 1)
            pdf.multi_cell(content_w - 2, 5.8, _wrap_long_tokens(_safe_ascii(para)))
            pdf.ln(2)
        elif is_labeled:
            sec_title = para[:colon_pos].strip()
            sec_body = para[colon_pos + 1:].strip()
            pdf.set_font("Helvetica", "B", 9.5)
            pdf.set_text_color(55, 48, 163)
            pdf.set_x(pdf.l_margin + 1)
            pdf.cell(content_w - 2, 5.2, _safe_ascii(sec_title), ln=True)
            pdf.set_font("Helvetica", "", 9.2)
            pdf.set_text_color(30, 41, 59)
            pdf.set_x(pdf.l_margin + 1)
            pdf.multi_cell(content_w - 2, 5.0, _wrap_long_tokens(_safe_ascii(sec_body)))
            pdf.ln(2.5)
        else:
            pdf.set_font("Helvetica", "", 9.2)
            pdf.set_text_color(30, 41, 59)
            pdf.set_x(pdf.l_margin + 1)
            pdf.multi_cell(content_w - 2, 5.0, _wrap_long_tokens(_safe_ascii(para)))
            pdf.ln(2)

    try:
        raw_out = pdf.output()
    except TypeError:
        raw_out = pdf.output(dest="S")
    if isinstance(raw_out, str):
        pdf_bytes = raw_out.encode("latin-1", "replace")
    else:
        pdf_bytes = bytes(raw_out)

    filename = f"{payload.ticker}_{payload.market}_{payload.analysis_period}_supervisor_report.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


def _safe_ascii(text: str) -> str:
    return (
        (text or "")
        .replace("—", "-")
        .replace("–", "-")
        .replace("²", "^2")
        .replace("·", "|")
        .encode("latin-1", "replace")
        .decode("latin-1")
    )


@router.get("/research/{task_id}/pdf")
def download_research_pdf(
    task_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    import importlib
    FPDF = importlib.import_module("fpdf").FPDF

    task = (
        db.query(ResearchTask)
        .filter(ResearchTask.task_id == task_id, ResearchTask.user_id == current_user.user_id)
        .first()
    )
    if not task:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Research task not found.")

    rd = json.loads(task.report_json) if task.report_json else {}
    company_title = f"{task.company_name or task.ticker} ({task.ticker})"
    retrieved_short = str(rd.get("retrieved_at") or "")[:10] or "Today"
    source_name = str(rd.get("data_source") or "Yahoo Finance (yfinance)")

    class StockReportPDF(FPDF):
        def footer(self):
            self.set_y(-13)
            self.set_draw_color(203, 213, 225)
            self.line(self.l_margin, self.get_y(), self.w - self.r_margin, self.get_y())
            self.set_font("Helvetica", "", 8)
            self.set_text_color(100, 116, 139)
            self.set_x(self.l_margin)
            self.cell(0, 7, _safe_ascii(f"{company_title} - Stock Research Report  |  Page {self.page_no()}"), align="R")

    pdf = StockReportPDF()
    pdf.set_margins(14, 14, 14)
    pdf.set_auto_page_break(auto=True, margin=18)
    pdf.add_page()
    content_w = pdf.w - pdf.l_margin - pdf.r_margin

    # --- Executive Top Banner ---
    pdf.set_fill_color(15, 23, 42)
    pdf.rect(0, 0, pdf.w, 34, "F")
    pdf.set_fill_color(79, 70, 229)
    pdf.rect(0, 34, pdf.w, 2.5, "F")

    pdf.set_xy(pdf.l_margin, 8)
    pdf.set_font("Helvetica", "B", 15.5)
    pdf.set_text_color(255, 255, 255)
    pdf.cell(content_w, 8, _safe_ascii(f"{company_title} - Stock Research Report"), ln=True)

    pdf.set_x(pdf.l_margin)
    pdf.set_font("Helvetica", "", 9.2)
    pdf.set_text_color(203, 213, 225)
    pdf.cell(content_w, 6, _safe_ascii(f"Source: {source_name}   |   Historical Market Data & Quantitative Brief"), ln=True)

    # --- Metadata Summary Row ---
    pdf.set_y(42)
    meta_items = [
        ("Ticker", str(task.ticker)),
        ("Market", str(task.market)),
        ("Period", str(task.analysis_period)),
        ("Status", str(task.status)),
        ("Retrieved", retrieved_short),
    ]
    cell_w = content_w / len(meta_items)
    for label, val in meta_items:
        x = pdf.get_x()
        y = pdf.get_y()
        pdf.set_fill_color(241, 245, 249)
        pdf.set_draw_color(203, 213, 225)
        pdf.rect(x, y, cell_w - 2, 13, "FD")
        pdf.set_xy(x + 2, y + 1.5)
        pdf.set_font("Helvetica", "B", 7)
        pdf.set_text_color(100, 116, 139)
        pdf.cell(cell_w - 6, 4, _safe_ascii(label.upper()), ln=False)
        pdf.set_xy(x + 2, y + 6)
        pdf.set_font("Helvetica", "B", 9.5)
        pdf.set_text_color(15, 23, 42)
        pdf.cell(cell_w - 6, 5, _safe_ascii(val), ln=False)
        pdf.set_xy(x + cell_w, y)
    pdf.set_y(60)

    def section_bar(title: str):
        if pdf.get_y() > 250:
            pdf.add_page()
        y = pdf.get_y()
        pdf.set_fill_color(224, 231, 255)
        pdf.rect(pdf.l_margin, y, content_w, 8, "F")
        pdf.set_fill_color(79, 70, 229)
        pdf.rect(pdf.l_margin, y, 2.2, 8, "F")
        pdf.set_xy(pdf.l_margin + 5, y + 1)
        pdf.set_font("Helvetica", "B", 10.5)
        pdf.set_text_color(30, 27, 75)
        pdf.cell(content_w - 6, 6, _safe_ascii(title), ln=True)
        pdf.ln(2.5)

    # --- Company Profile & Quantitative Summary (Strip Raw Markdown) ---
    section_bar("Company Profile & Quantitative Summary")
    summary_text = task.summary_markdown or "No summary available."
    kv_row_idx = 0
    for raw_line in summary_text.splitlines():
        line = raw_line.strip()
        if not line:
            pdf.ln(1.2)
            continue
        clean = line.replace("**", "").strip()
        # Markdown subheading (## or ###)
        if clean.startswith("#"):
            heading = clean.lstrip("#").strip()
            kv_row_idx = 0
            pdf.ln(1.5)
            pdf.set_font("Helvetica", "B", 10)
            pdf.set_text_color(55, 48, 163)
            pdf.set_x(pdf.l_margin + 1)
            pdf.cell(content_w - 2, 6, _safe_ascii(heading), ln=True)
            pdf.set_draw_color(226, 232, 240)
            pdf.line(pdf.l_margin + 1, pdf.get_y(), pdf.w - pdf.r_margin - 1, pdf.get_y())
            pdf.ln(1.5)
            continue
        # Bullet key-value row ("- Key: Value")
        if clean.startswith("-") and ":" in clean:
            body = clean.lstrip("-").strip()
            k, v = body.split(":", 1)
            fill = (kv_row_idx % 2 == 0)
            pdf.set_fill_color(248, 250, 252) if fill else pdf.set_fill_color(255, 255, 255)
            pdf.set_draw_color(226, 232, 240)
            pdf.set_x(pdf.l_margin + 1)
            pdf.set_font("Helvetica", "B", 9.2)
            pdf.set_text_color(30, 41, 59)
            pdf.cell(72, 6.2, _safe_ascii(k.strip()), border="B", fill=True)
            pdf.set_font("Helvetica", "", 9.2)
            pdf.set_text_color(15, 23, 42)
            pdf.cell(content_w - 74, 6.2, _safe_ascii(v.strip()), border="B", fill=True, ln=True)
            kv_row_idx += 1
            continue
        # Plain text line (e.g., Sector | Industry)
        pdf.set_font("Helvetica", "", 9.5)
        pdf.set_text_color(30, 41, 59)
        pdf.set_x(pdf.l_margin + 1)
        pdf.multi_cell(content_w - 2, 5.2, _wrap_long_tokens(_safe_ascii(clean)))
    pdf.ln(4)

    # --- Styled Recent Historical OHLCV Table ---
    if rd.get("series") and rd["series"].get("dates"):
        s = rd["series"]
        section_bar("Recent Historical OHLCV Data (Last 10 Trading Days)")
        col_widths = [32, 28, 28, 28, 28, content_w - 144]
        headers = [("Date", "L"), ("Open", "R"), ("High", "R"), ("Low", "R"), ("Close", "R"), ("Volume", "R")]

        pdf.set_fill_color(15, 23, 42)
        pdf.set_text_color(255, 255, 255)
        pdf.set_font("Helvetica", "B", 8.8)
        pdf.set_x(pdf.l_margin)
        for (h_label, align), cw in zip(headers, col_widths):
            pdf.cell(cw, 7, h_label, border=0, fill=True, align=align)
        pdf.ln(7)

        pdf.set_font("Helvetica", "", 8.8)
        pdf.set_draw_color(226, 232, 240)
        total = len(s["dates"])
        for r_idx, idx in enumerate(range(max(0, total - 10), total)):
            if pdf.get_y() > 266:
                pdf.add_page()
            pdf.set_fill_color(248, 250, 252) if (r_idx % 2 == 0) else pdf.set_fill_color(255, 255, 255)
            pdf.set_text_color(15, 23, 42)
            row_vals = [
                (str(s["dates"][idx]), "L"),
                (str(s["open"][idx]), "R"),
                (str(s["high"][idx]), "R"),
                (str(s["low"][idx]), "R"),
                (str(s["close"][idx]), "R"),
                (f"{int(s['volume'][idx]):,}", "R"),
            ]
            pdf.set_x(pdf.l_margin)
            for (val, align), cw in zip(row_vals, col_widths):
                pdf.cell(cw, 6.2, _safe_ascii(val), border="B", fill=True, align=align)
            pdf.ln(6.2)

    try:
        raw_out = pdf.output()
    except TypeError:
        raw_out = pdf.output(dest="S")
    pdf_bytes = raw_out.encode("latin-1", "replace") if isinstance(raw_out, str) else bytes(raw_out)
    filename = f"{task.ticker}_{task.market}_{task.analysis_period}_report.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/agents/fundamental/train")
def train_fundamental_ai_models(current_user: User = Depends(get_current_user)):
    try:
        from train_fundamental_models import train_and_evaluate  # type: ignore
        return train_and_evaluate()
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc))


@router.get("/sources")
def list_source_documents(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    docs = (
        db.query(SourceDocument)
        .filter(SourceDocument.user_id == current_user.user_id)
        .order_by(SourceDocument.retrieved_at.desc())
        .limit(50)
        .all()
    )
    return [
        {
            "source_id": d.source_id,
            "task_id": d.task_id,
            "ticker": d.ticker,
            "market": d.market,
            "source_name": d.source_name,
            "source_url": d.source_url,
            "data_type": d.data_type,
            "retrieved_at": d.retrieved_at,
        }
        for d in docs
    ]


class AiReportRequest(BaseModel):
    ticker: str
    market: str = "NSE"
    analysis_period: str = "1Y"
    selected_sections: list[str] | None = None


class AiReportExportRequest(BaseModel):
    report: dict


@router.post("/agents/report")
def generate_ai_report_endpoint(
    payload: AiReportRequest,
    current_user: User = Depends(get_current_user),
):
    try:
        return generate_ai_research_report(
            ticker=payload.ticker,
            market=payload.market or "NSE",
            analysis_period=payload.analysis_period or "1Y",
            selected_sections=payload.selected_sections,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))


@router.post("/agents/report/pdf")
def download_ai_report_pdf(
    payload: AiReportExportRequest,
    current_user: User = Depends(get_current_user),
):
    report = payload.report or {}
    pdf_bytes = render_report_pdf_bytes(report)
    ticker = (report.get("ticker") or "STOCK").upper()
    market = (report.get("market") or "NSE").upper()
    period = (report.get("analysis_period") or "1Y").upper()
    filename = f"{ticker}_{market}_{period}_ai_research_report.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/agents/report/markdown")
def download_ai_report_markdown(
    payload: AiReportExportRequest,
    current_user: User = Depends(get_current_user),
):
    report = payload.report or {}
    md_text = report.get("markdown") or render_report_markdown(report)
    ticker = (report.get("ticker") or "STOCK").upper()
    market = (report.get("market") or "NSE").upper()
    period = (report.get("analysis_period") or "1Y").upper()
    filename = f"{ticker}_{market}_{period}_ai_research_report.md"
    return Response(
        content=md_text.encode("utf-8"),
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/research/{task_id}/markdown")
def download_research_markdown(
    task_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    task = (
        db.query(ResearchTask)
        .filter(ResearchTask.task_id == task_id, ResearchTask.user_id == current_user.user_id)
        .first()
    )
    if not task:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Research task not found.")

    rd = json.loads(task.report_json) if task.report_json else {}
    lines = [
        f"# {task.company_name or task.ticker} ({task.ticker}) - Stock Research Report",
        "",
        f"**Market:** {task.market} | **Analysis Period:** {task.analysis_period} | **Status:** {task.status}",
        f"**Source:** {rd.get('data_source', 'Yahoo Finance (yfinance)')} | **Retrieved:** {rd.get('retrieved_at', '')}",
        "",
        "## Company Profile & Quantitative Summary",
        "",
        task.summary_markdown or "No summary available.",
    ]
    if rd.get("series") and rd["series"].get("dates"):
        s = rd["series"]
        lines.extend([
            "",
            "## Recent Historical OHLCV Data (Last 10 Trading Days)",
            "",
            "| Date | Open | High | Low | Close | Volume |",
            "| --- | --- | --- | --- | --- | --- |",
        ])
        total = len(s["dates"])
        for idx in range(max(0, total - 10), total):
            lines.append(
                f"| {s['dates'][idx]} | {s['open'][idx]} | {s['high'][idx]} | "
                f"{s['low'][idx]} | {s['close'][idx]} | {int(s['volume'][idx]):,} |"
            )

    md_text = "\n".join(lines)
    filename = f"{task.ticker}_{task.market}_{task.analysis_period}_report.md"
    return Response(
        content=md_text.encode("utf-8"),
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )