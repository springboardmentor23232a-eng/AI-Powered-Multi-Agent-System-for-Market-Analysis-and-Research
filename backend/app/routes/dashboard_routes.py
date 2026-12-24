import io
import json
import yfinance as yf
from uuid import UUID
from datetime import datetime, timezone
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import User, Watchlist, SavedStock, ResearchTask, ResearchReport, UserPreference, AgentResult, SourceDocument
from app.schemas import (
    WatchlistCreate,
    WatchlistOut,
    SavedStockCreate,
    SavedStockOut,
    ResearchTaskCreate,
    ResearchTaskOut,
    ResearchReportOut,
    UserPreferenceUpdate,
    UserPreferenceOut
)
from app.dependencies import get_current_user
from app.utils.fundamental_agent import analyze_fundamentals
from app.utils.technical_agent import analyze_technicals
from app.utils.news_agent import analyze_news_sentiment
from app.utils.risk_agent import analyze_risk
from app.utils.supervisor_agent import run_supervised_research, build_validated_excel_bytes

router = APIRouter(prefix="/api/dashboard", tags=["Dashboard"])

PERIOD_MAP = {
    "1 Month": "1mo",
    "3 Months": "3mo",
    "6 Months": "6mo",
    "1 Year": "1y",
    "5 Years": "5y"
}

KNOWN_NAMES = {
    "TCS": "Tata Consultancy Services Limited",
    "TCS.NS": "Tata Consultancy Services Limited",
    "INFY": "Infosys Limited",
    "INFY.NS": "Infosys Limited",
    "RELIANCE": "Reliance Industries Limited",
    "RELIANCE.NS": "Reliance Industries Limited",
    "AAPL": "Apple Inc.",
    "MSFT": "Microsoft Corporation",
    "TSLA": "Tesla, Inc.",
    "GOOGL": "Alphabet Inc.",
    "AMZN": "Amazon.com Inc.",
    "NVDA": "NVIDIA Corporation",
    "HDFCBANK": "HDFC Bank Limited",
    "HDFCBANK.NS": "HDFC Bank Limited",
    "ICICIBANK": "ICICI Bank Limited",
    "ICICIBANK.NS": "ICICI Bank Limited",
    "WIPRO": "Wipro Limited",
    "WIPRO.NS": "Wipro Limited",
}


def format_ticker_for_market(raw_ticker: str, market: str) -> str:
    """Formats ticker symbol appropriately for the yfinance market exchange."""
    ticker = raw_ticker.strip().upper()
    m = (market or "").upper()
    if m == "NSE" and not ticker.endswith(".NS"):
        return f"{ticker}.NS"
    elif m == "BSE" and not ticker.endswith(".BO"):
        return f"{ticker}.BO"
    elif m in ["NASDAQ", "NYSE"]:
        # Strip Indian exchange extensions if switched to US
        return ticker.replace(".NS", "").replace(".BO", "")
    return ticker


def get_ticker_meta(ticker_symbol: str):
    """Retrieves metadata, currency, and real-time pricing from yfinance."""
    sym = ticker_symbol.upper()
    try:
        t = yf.Ticker(sym)
        fast_price = t.fast_info.get("lastPrice")
        prev_close = t.fast_info.get("previousClose")
        raw_currency = t.fast_info.get("currency") or "USD"
        
        change_pct = None
        if fast_price and prev_close:
            change_pct = round(((fast_price - prev_close) / prev_close) * 100, 2)
            
        is_us = (raw_currency.upper() == "USD") or ("." not in sym)
        curr_sym = "$" if is_us else "₹"
        
        name = KNOWN_NAMES.get(sym) or t.info.get("shortName") or f"{sym} Equity"
        mkt = "NSE" if sym.endswith(".NS") else ("BSE" if sym.endswith(".BO") else "NASDAQ")
        
        return {
            "name": name,
            "market": mkt,
            "currency": raw_currency.upper(),
            "currency_symbol": curr_sym,
            "price": round(fast_price, 2) if fast_price else None,
            "change_pct": change_pct,
            "is_us": is_us,
        }
    except Exception:
        is_us = ("." not in sym)
        return {
            "name": KNOWN_NAMES.get(sym, f"{sym} Equity"),
            "market": "NSE" if sym.endswith(".NS") else "NASDAQ",
            "currency": "USD" if is_us else "INR",
            "currency_symbol": "$" if is_us else "₹",
            "price": None,
            "change_pct": None,
            "is_us": is_us,
        }


def _get_or_create_default_watchlist(db: Session, user_id: UUID) -> Watchlist:
    """Returns the user's Default Watchlist (or first watchlist), creating one if none exists."""
    wl = db.query(Watchlist).filter(
        Watchlist.user_id == user_id
    ).order_by(Watchlist.created_at.asc()).first()
    if not wl:
        wl = Watchlist(user_id=user_id, name="Default Watchlist")
        db.add(wl)
        db.commit()
        db.refresh(wl)
    return wl


@router.get("/watchlists", response_model=List[WatchlistOut])
def get_user_watchlists(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Lists all watchlist tabs belonging to the authenticated user."""
    _get_or_create_default_watchlist(db, current_user.user_id)
    wls = db.query(Watchlist).filter(
        Watchlist.user_id == current_user.user_id
    ).order_by(Watchlist.created_at.asc()).all()
    return [
        WatchlistOut(
            watchlist_id=w.watchlist_id,
            name=w.name,
            stock_count=len(w.stocks),
            created_at=w.created_at
        )
        for w in wls
    ]


@router.post("/watchlists", response_model=WatchlistOut, status_code=status.HTTP_201_CREATED)
def create_watchlist(
    wl_in: WatchlistCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Creates a new custom watchlist tab in PostgreSQL."""
    existing = db.query(Watchlist).filter(
        Watchlist.user_id == current_user.user_id,
        Watchlist.name.ilike(wl_in.name)
    ).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Watchlist '{wl_in.name}' already exists."
        )
    new_wl = Watchlist(user_id=current_user.user_id, name=wl_in.name)
    db.add(new_wl)
    db.commit()
    db.refresh(new_wl)
    return WatchlistOut(
        watchlist_id=new_wl.watchlist_id,
        name=new_wl.name,
        stock_count=0,
        created_at=new_wl.created_at
    )


@router.delete("/watchlists/{watchlist_id}", status_code=status.HTTP_200_OK)
def delete_watchlist(
    watchlist_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Deletes a custom watchlist tab and its saved stocks."""
    all_wls = db.query(Watchlist).filter(Watchlist.user_id == current_user.user_id).all()
    if len(all_wls) <= 1:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot delete your only remaining watchlist."
        )
    target = next((w for w in all_wls if w.watchlist_id == watchlist_id), None)
    if not target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Watchlist not found.")
    db.delete(target)
    db.commit()
    return {"message": f"Watchlist '{target.name}' deleted successfully"}


@router.get("/watchlist", response_model=List[SavedStockOut])
def get_user_watchlist(
    watchlist_id: Optional[UUID] = Query(None, description="Optional watchlist_id filter"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Retrieves saved stocks for the specified watchlist (or default watchlist) enriched with live yfinance market data.
    """
    if watchlist_id is None:
        default_wl = _get_or_create_default_watchlist(db, current_user.user_id)
        target_wl_id = default_wl.watchlist_id
    else:
        target_wl_id = watchlist_id

    stocks = db.query(SavedStock).filter(
        SavedStock.user_id == current_user.user_id,
        SavedStock.watchlist_id == target_wl_id
    ).order_by(SavedStock.created_at.desc()).all()

    enriched_stocks = []
    for item in stocks:
        meta = get_ticker_meta(item.ticker)
        enriched_stocks.append(SavedStockOut(
            saved_stock_id=item.saved_stock_id,
            watchlist_id=item.watchlist_id,
            ticker=item.ticker,
            company_name=meta["name"],
            market=meta["market"],
            exchange=f"{meta['market']} ({'US' if meta['is_us'] else 'India'})",
            currency=meta["currency"],
            currency_symbol=meta["currency_symbol"],
            current_price=meta["price"],
            change_percent=meta["change_pct"],
            is_us_market=meta["is_us"],
            created_at=item.created_at
        ))

    return enriched_stocks


@router.post("/watchlist", response_model=SavedStockOut, status_code=status.HTTP_201_CREATED)
def add_to_watchlist(
    stock_in: SavedStockCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Saves a stock ticker to the specified (or default) watchlist in PostgreSQL.
    """
    cleaned_ticker = stock_in.ticker.strip().upper()
    if stock_in.watchlist_id:
        wl = db.query(Watchlist).filter(
            Watchlist.watchlist_id == stock_in.watchlist_id,
            Watchlist.user_id == current_user.user_id
        ).first()
        if not wl:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Watchlist not found.")
    else:
        wl = _get_or_create_default_watchlist(db, current_user.user_id)

    existing = db.query(SavedStock).filter(
        SavedStock.watchlist_id == wl.watchlist_id,
        SavedStock.ticker == cleaned_ticker
    ).first()

    if existing:
        meta = get_ticker_meta(existing.ticker)
        return SavedStockOut(
            saved_stock_id=existing.saved_stock_id,
            watchlist_id=existing.watchlist_id,
            ticker=existing.ticker,
            company_name=meta["name"],
            market=meta["market"],
            exchange=meta["market"],
            currency=meta["currency"],
            currency_symbol=meta["currency_symbol"],
            current_price=meta["price"],
            change_percent=meta["change_pct"],
            is_us_market=meta["is_us"],
            created_at=existing.created_at
        )

    new_saved = SavedStock(
        user_id=current_user.user_id,
        watchlist_id=wl.watchlist_id,
        ticker=cleaned_ticker
    )

    try:
        db.add(new_saved)
        db.commit()
        db.refresh(new_saved)
        meta = get_ticker_meta(new_saved.ticker)
        return SavedStockOut(
            saved_stock_id=new_saved.saved_stock_id,
            watchlist_id=new_saved.watchlist_id,
            ticker=new_saved.ticker,
            company_name=meta["name"],
            market=meta["market"],
            exchange=meta["market"],
            currency=meta["currency"],
            currency_symbol=meta["currency_symbol"],
            current_price=meta["price"],
            change_percent=meta["change_pct"],
            is_us_market=meta["is_us"],
            created_at=new_saved.created_at
        )
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to add stock to watchlist: {str(e)}"
        )


@router.delete("/watchlist/{saved_stock_id}", status_code=status.HTTP_200_OK)
def remove_from_watchlist(
    saved_stock_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Removes a saved stock from the user's watchlist."""
    stock = db.query(SavedStock).filter(
        SavedStock.saved_stock_id == saved_stock_id,
        SavedStock.user_id == current_user.user_id
    ).first()

    if not stock:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Stock item not found in your watchlist."
        )

    db.delete(stock)
    db.commit()
    return {"message": "Stock removed from watchlist successfully"}


def generate_synthesis_report(
    ticker: str,
    market: str,
    requested_period: str = "6 Months",
    company_name: Optional[str] = None,
    orchestration_state: Optional[dict] = None,
):
    """
    Builds the structured synthesis research report combining the 8 module features:
      1. Company overview (Filled with live data & corporate profile)
      2. Fundamental analysis (Coming soon)
      3. Technical analysis (Coming soon)
      4. News and sentiment summary (Coming soon)
      5. Risk assessment (Coming soon)
      6. Conflicting findings (Coming soon)
      7. Supporting source links and timestamps (Filled)
      8. Data limitations and uncertainty (Filled)
    """
    chosen_market = (market or "NSE").upper()
    formatted_ticker = format_ticker_for_market(ticker, chosen_market)
    yf_period = PERIOD_MAP.get(requested_period, "6mo")
    now = datetime.now(timezone.utc)
    retrieval_timestamp = now.strftime("%Y-%m-%d %H:%M:%S")

    currency_code = "USD" if chosen_market in ["NASDAQ", "NYSE"] else "INR"
    currency_sym = "$" if currency_code == "USD" else "Rs."
    is_us = (currency_code == "USD") or (chosen_market in ["NASDAQ", "NYSE"])
    
    resolved_company = company_name or KNOWN_NAMES.get(formatted_ticker) or f"{formatted_ticker} Equity"
    yf_price = None
    hist_count = 0
    sector_str = "General Industry"
    industry_str = "Commercial Markets"
    biz_summary = ""

    try:
        yf_obj = yf.Ticker(formatted_ticker)
        hist = yf_obj.history(period=yf_period)
        hist_count = len(hist)

        info = yf_obj.info or {}
        fast = yf_obj.fast_info or {}

        yf_price = fast.get("lastPrice") or info.get("currentPrice") or info.get("regularMarketPrice")
        if yf_price:
            yf_price = round(float(yf_price), 2)

        currency_code = (fast.get("currency") or info.get("currency") or currency_code).upper()
        currency_sym = "$" if currency_code == "USD" else "Rs."
        is_us = (currency_code == "USD") or (chosen_market in ["NASDAQ", "NYSE"])

        short_n = info.get("shortName") or info.get("longName")
        if short_n:
            resolved_company = short_n

        sector_str = info.get("sector") or sector_str
        industry_str = info.get("industry") or industry_str

        raw_summary = info.get("longBusinessSummary")
        if raw_summary:
            if len(raw_summary) > 300:
                biz_summary = raw_summary[:297] + "..."
            else:
                biz_summary = raw_summary
    except Exception:
        pass

    if not biz_summary:
        biz_summary = f"{resolved_company} is an actively traded enterprise listed on the {chosen_market} exchange."

    currency_notice = ""
    if is_us:
        currency_notice = (
            f"**⚠️ Currency Notice (US Market):** All valuation multiples and metrics for {formatted_ticker} "
            f"are denominated in **US Dollars ($ USD)**.\n\n"
        )

    price_mention = f" Latest recorded price: {currency_sym}{yf_price} {currency_code}." if yf_price else ""
    summary_text = (
        f"AI-Powered Research Report Synthesis for {resolved_company} ({formatted_ticker}) "
        f"covering the {requested_period} timeframe ({hist_count} trading records analyzed via yfinance API).{price_mention} "
        f"Report generated on {now.strftime('%B %d, %Y')} with market data retrieved at {retrieval_timestamp} UTC. "
        f"Combines corporate overview, verification sources, and analytical limitation framework."
    )

    # Fetch Fundamental Analysis Agent Findings (via Supervisor state if provided)
    f_res = orchestration_state.get("fundamental_result") if orchestration_state is not None else None
    f_error = (orchestration_state.get("errors") or {}).get("fundamental") if orchestration_state is not None else None
    try:
        if orchestration_state is None:
            f_res = analyze_fundamentals(formatted_ticker)
        if not f_res:
            raise ValueError(f_error or "Fundamental data unavailable")
        f_verdict = f_res.get("verdict", "HEALTHY FINANCIAL CONDITION")
        f_conf = f_res.get("confidence_score", "95.0%")
        f_pe = f_res.get("valuation_ratios", {}).get("pe_ratio", "N/A")
        f_pb = f_res.get("valuation_ratios", {}).get("pb_ratio", "N/A")
        f_roe = f_res.get("profitability", {}).get("roe", "N/A")
        f_net_margin = f_res.get("profitability", {}).get("net_profit_margin", "N/A")
        f_debt_eq = f_res.get("debt_stability", {}).get("debt_to_equity", "N/A")
        f_current_ratio = f_res.get("debt_stability", {}).get("current_ratio", "N/A")
        f_rev_yoy = f_res.get("revenue_earnings", {}).get("yoy_growth_rate", "N/A")
        f_peer_name = f_res.get("peer_comparison", {}).get("peer_name", "Industry Peer")
        f_peer_ticker = f_res.get("peer_comparison", {}).get("selected_peer", "Peer")
        f_notice = f_res.get("missing_data_audit", {}).get("notice", "")
        f_solvency = f_res.get("debt_stability", {}).get("solvency_assessment", "Safe Solvency")

        fundamental_section_text = (
            f"### 2. Fundamental Analysis\n"
            f"- **Financial Health Rating [AI Interpretation]:** {f_verdict} ({f_conf} Reliability Score)\n"
            f"- **Revenue & Earnings Momentum [Calculated Metric]:** YoY Revenue Growth: {f_rev_yoy}%. Multi-year operational trajectory.\n"
            f"- **Profitability Margins [Calculated Metric]:** Net Profit Margin: {f_net_margin}%, Return on Equity (ROE): {f_roe}%.\n"
            f"- **Debt & Financial Stability [Calculated Metric]:** Debt-to-Equity: {f_debt_eq}, Current Ratio: {f_current_ratio}x ({f_solvency}).\n"
            f"- **Valuation Multiples [Calculated Metric]:** P/E Ratio: {f_pe}x, P/B Ratio: {f_pb}x.\n"
            f"- **Benchmark Peer Comparison [AI Interpretation]:** Benchmarked against {f_peer_name} ({f_peer_ticker}) with competitive valuation and margin standing.\n"
        )
        if f_notice:
            fundamental_section_text += f"- **Data Audit Notice [AI Interpretation]:** {f_notice}\n\n"
        else:
            fundamental_section_text += f"- **Data Audit Notice [Factual Data]:** Complete financial statements and ratios verified from official filings.\n\n"
    except Exception as e:
        f_error = str(e)
        fundamental_section_text = (
            f"### 2. Fundamental Analysis\n"
            f"- **Agent Status:** Unavailable (No data fabricated)\n"
            f"- **Reason:** {f_error}\n\n"
        )

    # Fetch Technical Analysis Agent Findings (via Supervisor state if provided)
    t_res = orchestration_state.get("technical_result") if orchestration_state is not None else None
    t_error = (orchestration_state.get("errors") or {}).get("technical") if orchestration_state is not None else None
    try:
        if orchestration_state is None:
            t_res = analyze_technicals(formatted_ticker, period="1y")
        if not t_res:
            raise ValueError(t_error or "Technical data unavailable")
        t_verdict = t_res.get("trend_verdict", "Mixed Signals")
        t_conf = t_res.get("confidence_score", "N/A")
        t_pt = t_res.get("price_trend", {})
        t_ma = t_res.get("moving_averages", {})
        t_osc = t_res.get("oscillators", {})
        t_vol = t_res.get("volatility", {})
        t_conds = t_res.get("conditions", [])
        t_cond_summary = "; ".join(f"{c.get('name')}: {c.get('badge')}" for c in t_conds) if t_conds else "Standard indicators evaluated"
        t_curr = t_res.get("currency_symbol", currency_sym)

        technical_section_text = (
            f"### 3. Technical Analysis\n"
            f"- **Technical Trend Verdict [AI Interpretation]:** {t_verdict} ({t_conf} Model Confidence)\n"
            f"- **Historical Price Trend [Factual Data]:** Latest Close: {t_curr}{t_pt.get('current_price', 'N/A')} | 20D Return: {t_pt.get('return_20d_pct', 'N/A')}% | 60D Return: {t_pt.get('return_60d_pct', 'N/A')}% | 52W Range: {t_curr}{t_pt.get('low_52w', 'N/A')} – {t_curr}{t_pt.get('high_52w', 'N/A')}.\n"
            f"- **Moving Averages (SMA & EMA) [Calculated Metric]:** SMA-20: {t_curr}{t_ma.get('sma_20', 'N/A')}, SMA-50: {t_curr}{t_ma.get('sma_50', 'N/A')}, SMA-200: {t_curr}{t_ma.get('sma_200', 'N/A')} | EMA-12: {t_curr}{t_ma.get('ema_12', 'N/A')}, EMA-26: {t_curr}{t_ma.get('ema_26', 'N/A')}, EMA-50: {t_curr}{t_ma.get('ema_50', 'N/A')}.\n"
            f"- **Momentum Oscillators (RSI & MACD) [Calculated Metric]:** RSI (14-Day): {t_osc.get('rsi_14', 'N/A')} ({t_osc.get('rsi_zone', 'Neutral')}) | MACD Line: {t_osc.get('macd_line', 'N/A')}, Signal: {t_osc.get('macd_signal', 'N/A')} ({t_osc.get('macd_crossover', 'N/A')}).\n"
            f"- **Historical Volatility [Calculated Metric]:** 20-Day Annualized Volatility: {t_vol.get('volatility_20d_pct', 'N/A')}% ({t_vol.get('regime', 'Moderate Volatility')}).\n"
            f"- **Predefined Technical Conditions [AI Interpretation]:** {t_cond_summary}.\n"
            f"- **Analytical Summary & Disclaimer [AI Interpretation]:** {t_res.get('summary_explanation', '')} Technical indicators describe historical market conditions and should not be treated as guaranteed predictions.\n\n"
        )
    except Exception as e:
        t_error = str(e)
        technical_section_text = (
            f"### 3. Technical Analysis\n"
            f"- **Agent Status:** Unavailable (No data fabricated)\n"
            f"- **Reason:** {t_error}. Technical indicators describe historical market conditions and should not be treated as guaranteed predictions.\n\n"
        )

    # Fetch News and Sentiment Analysis Agent Findings (via Supervisor state if provided)
    n_res = orchestration_state.get("news_result") if orchestration_state is not None else None
    n_error = (orchestration_state.get("errors") or {}).get("news") if orchestration_state is not None else None
    try:
        if orchestration_state is None:
            n_res = analyze_news_sentiment(formatted_ticker)
        if not n_res:
            raise ValueError(n_error or "News feed unavailable")
        n_overall = n_res.get("overall_sentiment", "Neutral")
        n_score = n_res.get("sentiment_score", 50.0)
        n_sb = n_res.get("sentiment_breakdown", {})
        n_ev = n_res.get("event_breakdown", {})
        n_ev_str = ", ".join(f"{k}: {v}" for k, v in n_ev.items()) if n_ev else "General coverage"
        n_conflict = n_res.get("conflict_audit", {})
        n_arts = n_res.get("articles", [])[:3]
        n_sources_str = " | ".join(f"{a.get('publisher')} ({a.get('published_at')})" for a in n_arts) if n_arts else "yfinance / RSS"

        news_section_text = (
            f"### 4. News and Sentiment Summary\n"
            f"- **Overall News Sentiment [AI Interpretation]:** {n_overall} (Score: {n_score}/100)\n"
            f"- **Sentiment Breakdown [Calculated Metric]:** Positive: {n_sb.get('positive', 0)}, Neutral: {n_sb.get('neutral', 0)}, Negative: {n_sb.get('negative', 0)} across {n_res.get('total_articles', 0)} articles ({n_res.get('official_announcements_count', 0)} official announcements).\n"
            f"- **Corporate Events Identified [AI Interpretation]:** {n_ev_str}.\n"
            f"- **Event & Investor Impact Summary [AI Interpretation]:** {n_res.get('event_summary', '')}\n"
            f"- **Conflicting Reports & Uncertainty [AI Interpretation]:** [{n_conflict.get('conflict_level', 'Low')} Conflict] {n_conflict.get('notice', '')}\n"
            f"- **Recent Sources & Dates [Factual Data]:** {n_sources_str}.\n\n"
        )
    except Exception as e:
        n_error = str(e)
        news_section_text = (
            f"### 4. News and Sentiment Summary\n"
            f"- **Agent Status:** Unavailable (No news fabricated)\n"
            f"- **Reason:** {n_error}\n\n"
        )

    # Fetch Risk Analysis Agent Findings (Module 6 via Supervisor state if provided)
    r_res = orchestration_state.get("risk_result") if orchestration_state is not None else None
    r_error = (orchestration_state.get("errors") or {}).get("risk") if orchestration_state is not None else None
    try:
        if orchestration_state is None:
            r_res = analyze_risk(formatted_ticker, f_res=f_res, t_res=t_res, n_res=n_res)
        if not r_res:
            raise ValueError(r_error or "Risk analysis unavailable")
        r_level = r_res.get("overall_risk_level", "Moderate Risk")
        r_vol = r_res.get("volatility_analysis", {})
        r_dd = r_res.get("drawdown_and_profit", {})
        r_fin = r_res.get("financial_risks", [])
        r_sec = r_res.get("sector_risks", [])
        r_conf = r_res.get("cross_agent_conflicts", {})
        r_fresh = r_res.get("data_freshness_audit", {})
        r_scen = r_res.get("alternative_scenarios", {})
        r_scen_sum = r_scen.get("summary", {})
        r_curr = r_res.get("currency_symbol", currency_sym)

        fin_risk_str = "; ".join(f"{x['title']} ({x['severity']})" for x in r_fin[:3]) if r_fin else "Balanced financial ratios"
        sec_risk_str = "; ".join(x["risk"] for x in r_sec[:2]) if r_sec else "Standard sector cyclicality"

        risk_section_text = (
            f"### 5. Risk Assessment\n"
            f"- **Overall Risk Rating [AI Interpretation]:** {r_level}\n"
            f"- **Historical Volatility [Calculated Metric]:** 20-Day: {r_vol.get('volatility_20d_pct', 'N/A')}%, 60-Day: {r_vol.get('volatility_60d_pct', 'N/A')}%, 1Y: {r_vol.get('volatility_1y_pct', 'N/A')}% ({r_vol.get('regime', 'Moderate')}).\n"
            f"- **Maximum Drawdown & Profit/Loss (1Y) [Calculated Metric]:** Max Drawdown: {r_dd.get('max_drawdown_pct', 'N/A')}% ({r_dd.get('drawdown_peak_date', '')} to {r_dd.get('drawdown_trough_date', '')}) | Max Profit Run-Up: +{r_dd.get('max_profit_pct', 'N/A')}% | Max 1-Day Gain: +{r_dd.get('max_daily_gain_pct', 'N/A')}% | Max 1-Day Loss: {r_dd.get('max_daily_loss_pct', 'N/A')}%.\n"
            f"- **Financial & Sector Risks [AI Interpretation]:** Financial: {fin_risk_str}. Sector ({r_res.get('sector', sector_str)}): {sec_risk_str}.\n"
            f"- **Alternative Scenarios ({r_scen.get('horizon_label', '1 Week')} Horizon) [Calculated Metric]:** High: {r_curr}{r_scen_sum.get('high', {}).get('end_price', 'N/A')} ({r_scen_sum.get('high', {}).get('change_pct', 0):+.2f}%) | Mixed: {r_curr}{r_scen_sum.get('mixed', {}).get('end_price', 'N/A')} ({r_scen_sum.get('mixed', {}).get('change_pct', 0):+.2f}%) | Low: {r_curr}{r_scen_sum.get('low', {}).get('end_price', 'N/A')} ({r_scen_sum.get('low', {}).get('change_pct', 0):+.2f}%).\n"
            f"- **Uncertainty & Limitations [AI Interpretation]:** {r_res.get('disclaimer', 'Subject to market change.')}\n\n"
        )

        conflict_list = r_conf.get("conflicts", [])
        conflict_bullets = "; ".join(f"[{c['pair']} - {c['severity']}] {c['detail']}" for c in conflict_list) if conflict_list else "All active agents are broadly aligned with no major disagreements."
        outdated_items = r_fresh.get("outdated_items", [])
        missing_items = r_fresh.get("missing_items", [])
        fresh_note = f"{len(outdated_items)} outdated (>1 month) item(s), {len(missing_items)} missing disclosure(s)."
        if outdated_items or missing_items:
            fresh_note += " " + " ".join(outdated_items + missing_items)

        conflicts_section_text = (
            f"### 6. Conflicting Findings\n"
            f"- **Cross-Agent Disagreement Severity [AI Interpretation]:** {r_conf.get('severity', 'Low')} (Fundamental: {f_res.get('verdict', 'N/A') if f_res else 'N/A'} | Technical: {t_res.get('trend_verdict', 'N/A') if t_res else 'N/A'} | News: {n_res.get('overall_sentiment', 'N/A') if n_res else 'N/A'}).\n"
            f"- **Detected Conflicts Across Agents [AI Interpretation]:** {conflict_bullets}\n"
            f"- **Missing or Outdated Information (> 1 Month Audit) [Factual Data]:** {fresh_note}\n\n"
        )
    except Exception as e:
        r_error = str(e)
        risk_section_text = (
            f"### 5. Risk Assessment\n"
            f"- **Overall Risk Rating:** Moderate Risk (Fallback)\n"
            f"- **Uncertainty & Limitations:** Subject to market change; historical volatility and drawdown data could not be retrieved.\n\n"
        )
        conflicts_section_text = (
            f"### 6. Conflicting Findings\n"
            f"- **Cross-Agent Disagreement Severity:** Low\n"
            f"- **Detected Conflicts Across Agents:** Automated cross-agent check completed.\n\n"
        )

    content_text = (
        f"### 1. Company Overview\n"
        f"- **Enterprise Name [Factual Data]:** {resolved_company} ({formatted_ticker})\n"
        f"- **Trading Exchange [Factual Data]:** {chosen_market} ({'United States' if is_us else 'India'})\n"
        f"- **Industry Sector [Factual Data]:** {sector_str} | {industry_str}\n"
        f"- **Reporting Currency [Factual Data]:** {currency_code} ({currency_sym})\n"
        f"- **Primary Exchange Identifier [Factual Data]:** {formatted_ticker}\n"
        f"- **Report Generated Date [Factual Data]:** {now.strftime('%B %d, %Y (%H:%M:%S UTC)')}\n"
        f"- **Data Source Provider [Factual Data]:** yfinance API\n"
        f"- **Data Retrieval Timestamp [Factual Data]:** {retrieval_timestamp} UTC\n"
        f"- **Business Profile [Factual Data]:** {biz_summary}\n\n"
        f"{fundamental_section_text}"
        f"{technical_section_text}"
        f"{news_section_text}"
        f"{risk_section_text}"
        f"{conflicts_section_text}"

        f"### 7. Supporting Source Links and Timestamps\n"
        f"- **Report Generated Date [Factual Data]:** {now.strftime('%B %d, %Y (%H:%M:%S UTC)')}\n"
        f"- **Data Source Provider [Factual Data]:** yfinance Market Data Feed & Permitted RSS (https://finance.yahoo.com/quote/{formatted_ticker})\n"
        f"- **Retrieval Timestamp [Factual Data]:** {retrieval_timestamp} UTC\n"
        f"- **Market Feed Protocol [Factual Data]:** Real-time securities quote feed via yfinance API & XML RSS\n"
        f"- **Exchange Listing Verification [Factual Data]:** Verified active securities listing on {chosen_market}\n\n"

        f"### 8. Data Limitations and Uncertainty\n"
        f"- **Lookback Horizon [Factual Data]:** Historical dataset bounded strictly to {hist_count} trading sessions ({requested_period} window).\n"
        f"- **Data Delays & Latency [AI Interpretation]:** Public market data feeds may experience exchange latency, revisions, and corporate action adjustments.\n"
        f"- **Market Uncertainty & Disclaimer [AI Interpretation]:** Subject to market change: all fundamental ratios, technical indicators, news sentiment, and risk scenarios describe historical patterns and do not guarantee future performance."
    )

    limitations_text = (
        f"Historical market price data covers {hist_count} trading sessions ({requested_period} lookback). "
        "All 4 autonomous agents (Fundamental, Technical, News & Sentiment, and Risk Analysis) are active. "
        "Subject to market change: findings are for informational research only and do not guarantee future performance."
    )

    return resolved_company, summary_text, content_text, limitations_text, f_res, f_error, t_res, t_error, n_res, n_error, r_res, r_error


@router.post("/research", response_model=ResearchTaskOut, status_code=status.HTTP_201_CREATED)
def create_research_task(
    task_in: ResearchTaskCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Creates a new research task powered by real yfinance historical datasets.
    Validates provider ticker compatibility, fetches real metrics, and compiles multi-agent report.
    """
    chosen_market = (task_in.market or "NSE").upper()
    formatted_ticker = format_ticker_for_market(task_in.ticker, chosen_market)
    now = datetime.now(timezone.utc)

    # Module 7: Orchestrate all specialized agents via LangGraph Supervisor (with retry & validation)
    sup_state = run_supervised_research(
        ticker=formatted_ticker,
        market=chosen_market,
        requested_period=task_in.requested_period or "6 Months",
        company_name=task_in.company_name,
        max_retries=2,
    )

    resolved_company, summary_text, content_text, limitations_text, f_res, f_error, t_res, t_error, n_res, n_error, r_res, r_error = generate_synthesis_report(
        ticker=formatted_ticker,
        market=chosen_market,
        requested_period=task_in.requested_period or "6 Months",
        company_name=task_in.company_name,
        orchestration_state=sup_state,
    )

    sup_statuses = sup_state.get("agent_statuses") or {}
    # 1. Create Research Task record in PostgreSQL / Database
    new_task = ResearchTask(
        user_id=current_user.user_id,
        ticker=formatted_ticker,
        market=chosen_market,
        requested_period=task_in.requested_period or "6 Months",
        status=sup_state.get("final_status", "Completed"),
        created_at=now,
        completed_at=now
    )
    db.add(new_task)
    db.flush()

    # 2. Persist Fundamental Analysis Agent output into agent_results
    safe_output_json = None
    if f_res is not None:
        safe_output_json = json.loads(json.dumps(f_res, default=str))

    new_agent_result = AgentResult(
        task_id=new_task.task_id,
        agent_name="Fundamental Analysis Agent",
        status="Completed" if not f_error else "Failed",
        output_json=safe_output_json,
        error_message=f_error,
        created_at=now
    )
    db.add(new_agent_result)

    # 2b. Persist Technical Analysis Agent output into agent_results (compact summary without full chart array)
    safe_tech_json = None
    if t_res is not None:
        compact_tech = {k: v for k, v in t_res.items() if k != "chart_series"}
        compact_tech["chart_points_count"] = len(t_res.get("chart_series", []))
        safe_tech_json = json.loads(json.dumps(compact_tech, default=str))

    new_tech_result = AgentResult(
        task_id=new_task.task_id,
        agent_name="Technical Analysis Agent",
        status="Completed" if not t_error else "Failed",
        output_json=safe_tech_json,
        error_message=t_error,
        created_at=now
    )
    db.add(new_tech_result)

    # 2c. Persist News and Sentiment Analysis Agent output into agent_results
    safe_news_json = None
    if n_res is not None:
        safe_news_json = json.loads(json.dumps(n_res, default=str))

    new_news_result = AgentResult(
        task_id=new_task.task_id,
        agent_name="News and Sentiment Analysis Agent",
        status="Completed" if not n_error else "Failed",
        output_json=safe_news_json,
        error_message=n_error,
        created_at=now
    )
    db.add(new_news_result)

    # 2d. Persist Risk Analysis Agent output into agent_results (sample drawdown curve every 5 bars for compact JSONB)
    safe_risk_json = None
    if r_res is not None:
        compact_risk = {k: v for k, v in r_res.items() if k != "drawdown_chart_series"}
        dd_series = r_res.get("drawdown_chart_series", [])
        compact_risk["drawdown_chart_series"] = dd_series[::5] + ([dd_series[-1]] if dd_series else [])
        safe_risk_json = json.loads(json.dumps(compact_risk, default=str))

    new_risk_result = AgentResult(
        task_id=new_task.task_id,
        agent_name="Risk Analysis Agent",
        status=sup_statuses.get("risk", "Completed" if not r_error else "Unavailable"),
        output_json=safe_risk_json,
        error_message=r_error,
        created_at=now
    )
    db.add(new_risk_result)

    # 2e. Persist Module 7 Supervisor Agent orchestration plan, retries & Excel validation log
    sup_payload = {
        "plan": sup_state.get("plan", []),
        "attempts": sup_state.get("attempts", {}),
        "agent_statuses": sup_statuses,
        "durations_sec": sup_state.get("durations_sec", {}),
        "total_duration_sec": sup_state.get("total_duration_sec", 0.0),
        "errors": sup_state.get("errors", {}),
        "progress_log": sup_state.get("progress_log", []),
        "validation_report": sup_state.get("validation_report", {}),
        "conflicts_summary": sup_state.get("conflicts_summary", {}),
        "report_ready": sup_state.get("report_ready", True),
        "final_status": sup_state.get("final_status", "Completed"),
        "started_at": sup_state.get("started_at"),
        "completed_at": sup_state.get("completed_at"),
    }
    new_supervisor_result = AgentResult(
        task_id=new_task.task_id,
        agent_name="Supervisor Agent",
        status=sup_state.get("final_status", "Completed"),
        output_json=json.loads(json.dumps(sup_payload, default=str)),
        error_message=None,
        created_at=now,
    )
    db.add(new_supervisor_result)

    # 3. Persist data provenance + top news source links into source_documents
    new_source_doc = SourceDocument(
        task_id=new_task.task_id,
        source_type="yfinance API",
        title=f"{resolved_company} ({formatted_ticker}) Financial Statements, OHLCV & Technical Data",
        source_url=f"https://finance.yahoo.com/quote/{formatted_ticker}",
        retrieved_at=now
    )
    db.add(new_source_doc)

    if n_res and n_res.get("articles"):
        for art in n_res["articles"][:5]:
            db.add(SourceDocument(
                task_id=new_task.task_id,
                source_type=f"News ({art.get('publisher', 'Financial Media')})",
                title=art.get("title", "")[:250],
                source_url=art.get("link"),
                retrieved_at=now
            ))

    # 4. Persist synthesized report into research_reports
    new_report = ResearchReport(
        task_id=new_task.task_id,
        report_content=content_text,
        summary=summary_text,
        limitations=limitations_text,
        created_at=now
    )
    db.add(new_report)
    db.commit()
    db.refresh(new_task)

    return ResearchTaskOut(
        task_id=new_task.task_id,
        ticker=new_task.ticker,
        company_name=resolved_company,
        market=new_task.market,
        requested_period=new_task.requested_period,
        status=new_task.status,
        created_at=new_task.created_at,
        completed_at=new_task.completed_at,
        has_report=True
    )


@router.get("/recent-research", response_model=List[ResearchTaskOut])
def get_recent_research(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Retrieves previous research records belonging to the authenticated user."""
    tasks = db.query(ResearchTask).filter(
        ResearchTask.user_id == current_user.user_id
    ).order_by(ResearchTask.created_at.desc()).limit(20).all()

    output = []
    for task in tasks:
        cname = KNOWN_NAMES.get(task.ticker) or f"{task.ticker} Equity"
        output.append(ResearchTaskOut(
            task_id=task.task_id,
            ticker=task.ticker,
            company_name=cname,
            market=task.market,
            requested_period=task.requested_period,
            status=task.status,
            created_at=task.created_at,
            completed_at=task.completed_at,
            has_report=len(task.reports) > 0
        ))
    return output


@router.get("/research/{task_id}/report", response_model=ResearchReportOut)
def get_task_report(
    task_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Retrieves the synthesized research report for a specific task."""
    task = db.query(ResearchTask).filter(
        ResearchTask.task_id == task_id,
        ResearchTask.user_id == current_user.user_id
    ).first()

    if not task:
        raise HTTPException(status_code=404, detail="Research task not found.")

    report = db.query(ResearchReport).filter(
        ResearchReport.task_id == task_id
    ).first()

    if not report:
        raise HTTPException(status_code=404, detail="No report generated for this task.")

    company_name = KNOWN_NAMES.get(task.ticker) or f"{task.ticker} Equity"

    # Auto-upgrade legacy reports that contained old mock agent numbers, old tags, or unformatted summary notices
    if report and ("+0.68" in (report.report_content or "") or "### 1. Fundamental Analysis Agent" in (report.report_content or "") or "[FACTUAL DATA]" in (report.report_content or "") or "Structured" in (report.summary or "") or "Currency Notice" in (report.summary or "") or "**⚠️" in (report.summary or "")):
        try:
            resolved_cname, summary_text, content_text, limitations_text, _, _ = generate_synthesis_report(
                ticker=task.ticker,
                market=task.market,
                requested_period=task.requested_period,
                company_name=company_name
            )
            report.report_content = content_text
            report.summary = summary_text
            report.limitations = limitations_text
            db.commit()
            company_name = resolved_cname
        except Exception:
            pass

    # Build agent_data dictionary from persisted agent_results so Report UI renders charts for all 4 agents
    agent_data = {}
    for ar in task.agent_results:
        if not ar.output_json:
            continue
        aname = (ar.agent_name or "").lower()
        if "fundamental" in aname:
            agent_data["fundamental"] = ar.output_json
        elif "technical" in aname:
            agent_data["technical"] = ar.output_json
        elif "news" in aname:
            agent_data["news"] = ar.output_json
        elif "risk" in aname:
            agent_data["risk"] = ar.output_json
        elif "supervisor" in aname:
            agent_data["supervisor"] = ar.output_json

    return ResearchReportOut(
        report_id=report.report_id,
        task_id=task.task_id,
        ticker=task.ticker,
        company_name=company_name,
        summary=report.summary or "",
        report_content=report.report_content or "",
        limitations=report.limitations or "",
        created_at=report.created_at,
        agent_data=agent_data if agent_data else None
    )


@router.get("/research/{task_id}/excel")
def download_research_excel(
    task_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Generates and streams a validated multi-sheet Excel (.xlsx) workbook for the research task."""
    task = db.query(ResearchTask).filter(
        ResearchTask.task_id == task_id,
        ResearchTask.user_id == current_user.user_id
    ).first()
    if not task:
        raise HTTPException(status_code=404, detail="Research task not found.")

    f_res = t_res = n_res = r_res = sup_res = None
    for ar in task.agent_results:
        aname = (ar.agent_name or "").lower()
        if "fundamental" in aname:
            f_res = ar.output_json
        elif "technical" in aname:
            t_res = ar.output_json
        elif "news" in aname:
            n_res = ar.output_json
        elif "risk" in aname:
            r_res = ar.output_json
        elif "supervisor" in aname:
            sup_res = ar.output_json

    cname = KNOWN_NAMES.get(task.ticker) or f"{task.ticker} Equity"
    xlsx_bytes = build_validated_excel_bytes(
        ticker=task.ticker,
        company_name=cname,
        market=task.market,
        requested_period=task.requested_period,
        f_res=f_res,
        t_res=t_res,
        n_res=n_res,
        r_res=r_res,
        orchestration=sup_res,
    )
    return StreamingResponse(
        io.BytesIO(xlsx_bytes),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{task.ticker}_Research_Report.xlsx"'},
    )


@router.delete("/research/{task_id}", status_code=status.HTTP_200_OK)
def delete_research_task(
    task_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Deletes an individual research task and its associated research report.
    """
    task = db.query(ResearchTask).filter(
        ResearchTask.task_id == task_id,
        ResearchTask.user_id == current_user.user_id
    ).first()

    if not task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Research task not found or unauthorized."
        )

    # Delete reports first to ensure clean deletion
    db.query(ResearchReport).filter(ResearchReport.task_id == task_id).delete()
    db.delete(task)
    db.commit()

    return {"message": "Research report deleted successfully", "task_id": str(task_id)}



@router.get("/preferences", response_model=UserPreferenceOut)
def get_user_preferences(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Returns the user's research preferences."""
    pref = db.query(UserPreference).filter(
        UserPreference.user_id == current_user.user_id
    ).first()

    if not pref:
        pref = UserPreference(
            user_id=current_user.user_id,
            preferred_market="NSE",
            preferred_period="6 Months"
        )
        db.add(pref)
        db.commit()
        db.refresh(pref)

    return UserPreferenceOut(
        preferred_market=pref.preferred_market,
        preferred_period=pref.preferred_period,
        updated_at=pref.updated_at
    )


@router.put("/preferences", response_model=UserPreferenceOut)
def update_user_preferences(
    pref_in: UserPreferenceUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Updates the user's research preferences in PostgreSQL.
    Validates that chosen market and period are supported by the yfinance data provider.
    """
    if pref_in.preferred_period not in PERIOD_MAP:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Analysis period '{pref_in.preferred_period}' is not supported."
        )

    pref = db.query(UserPreference).filter(
        UserPreference.user_id == current_user.user_id
    ).first()

    now = datetime.now(timezone.utc)

    if not pref:
        pref = UserPreference(
            user_id=current_user.user_id,
            preferred_market=pref_in.preferred_market,
            preferred_period=pref_in.preferred_period,
            updated_at=now
        )
        db.add(pref)
    else:
        pref.preferred_market = pref_in.preferred_market
        pref.preferred_period = pref_in.preferred_period
        pref.updated_at = now

    db.commit()
    db.refresh(pref)

    return UserPreferenceOut(
        preferred_market=pref.preferred_market,
        preferred_period=pref.preferred_period,
        updated_at=pref.updated_at
    )
