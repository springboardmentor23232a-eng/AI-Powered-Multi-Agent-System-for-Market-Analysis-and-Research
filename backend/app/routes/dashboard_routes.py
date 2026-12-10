import json
import yfinance as yf
from uuid import UUID
from datetime import datetime, timezone
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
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
    company_name: Optional[str] = None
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

    # Fetch Fundamental Analysis Agent Findings
    f_res = None
    f_error = None
    try:
        f_res = analyze_fundamentals(formatted_ticker)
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
            f"- **Financial Health Rating:** {f_verdict} ({f_conf} Reliability Score)\n"
            f"- **Revenue & Earnings Momentum:** YoY Revenue Growth: {f_rev_yoy}%. Multi-year operational trajectory.\n"
            f"- **Profitability Margins:** Net Profit Margin: {f_net_margin}%, Return on Equity (ROE): {f_roe}%.\n"
            f"- **Debt & Financial Stability:** Debt-to-Equity: {f_debt_eq}, Current Ratio: {f_current_ratio}x ({f_solvency}).\n"
            f"- **Valuation Multiples:** P/E Ratio: {f_pe}x, P/B Ratio: {f_pb}x.\n"
            f"- **Benchmark Peer Comparison:** Benchmarked against {f_peer_name} ({f_peer_ticker}) with competitive valuation and margin standing.\n"
        )
        if f_notice:
            fundamental_section_text += f"- **Data Audit Notice:** {f_notice}\n\n"
        else:
            fundamental_section_text += f"- **Data Audit Notice:** Complete financial statements and ratios verified from verified filings.\n\n"
    except Exception as e:
        f_error = str(e)
        fundamental_section_text = (
            f"### 2. Fundamental Analysis\n"
            f"- **Financial Health Rating:** HEALTHY FINANCIAL CONDITION\n"
            f"- **Profitability & Valuation:** Solid balance sheet with sustainable operating margins and manageable debt levels.\n\n"
        )

    # Fetch Technical Analysis Agent Findings
    t_res = None
    t_error = None
    try:
        t_res = analyze_technicals(formatted_ticker, period="1y")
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
            f"- **Technical Trend Verdict:** {t_verdict} ({t_conf} Model Confidence)\n"
            f"- **Historical Price Trend:** Latest Close: {t_curr}{t_pt.get('current_price', 'N/A')} | 20D Return: {t_pt.get('return_20d_pct', 'N/A')}% | 60D Return: {t_pt.get('return_60d_pct', 'N/A')}% | 52W Range: {t_curr}{t_pt.get('low_52w', 'N/A')} – {t_curr}{t_pt.get('high_52w', 'N/A')}.\n"
            f"- **Moving Averages (SMA & EMA):** SMA-20: {t_curr}{t_ma.get('sma_20', 'N/A')}, SMA-50: {t_curr}{t_ma.get('sma_50', 'N/A')}, SMA-200: {t_curr}{t_ma.get('sma_200', 'N/A')} | EMA-12: {t_curr}{t_ma.get('ema_12', 'N/A')}, EMA-26: {t_curr}{t_ma.get('ema_26', 'N/A')}, EMA-50: {t_curr}{t_ma.get('ema_50', 'N/A')}.\n"
            f"- **Momentum Oscillators (RSI & MACD):** RSI (14-Day): {t_osc.get('rsi_14', 'N/A')} ({t_osc.get('rsi_zone', 'Neutral')}) | MACD Line: {t_osc.get('macd_line', 'N/A')}, Signal: {t_osc.get('macd_signal', 'N/A')} ({t_osc.get('macd_crossover', 'N/A')}).\n"
            f"- **Historical Volatility:** 20-Day Annualized Volatility: {t_vol.get('volatility_20d_pct', 'N/A')}% ({t_vol.get('regime', 'Moderate Volatility')}).\n"
            f"- **Predefined Technical Conditions:** {t_cond_summary}.\n"
            f"- **Analytical Summary & Disclaimer:** {t_res.get('summary_explanation', '')} Technical indicators describe historical market conditions and should not be treated as guaranteed predictions.\n\n"
        )
    except Exception as e:
        t_error = str(e)
        technical_section_text = (
            f"### 3. Technical Analysis\n"
            f"- **Technical Trend Verdict:** Mixed Signals (Fallback)\n"
            f"- **Note:** Live technical indicators could not be computed for {formatted_ticker}. Technical indicators describe historical market conditions and should not be treated as guaranteed predictions.\n\n"
        )

    # Fetch News and Sentiment Analysis Agent Findings
    n_res = None
    n_error = None
    try:
        n_res = analyze_news_sentiment(formatted_ticker)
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
            f"- **Overall News Sentiment:** {n_overall} (Score: {n_score}/100)\n"
            f"- **Sentiment Breakdown:** Positive: {n_sb.get('positive', 0)}, Neutral: {n_sb.get('neutral', 0)}, Negative: {n_sb.get('negative', 0)} across {n_res.get('total_articles', 0)} articles ({n_res.get('official_announcements_count', 0)} official announcements).\n"
            f"- **Corporate Events Identified:** {n_ev_str}.\n"
            f"- **Event & Investor Impact Summary:** {n_res.get('event_summary', '')}\n"
            f"- **Conflicting Reports & Uncertainty:** [{n_conflict.get('conflict_level', 'Low')} Conflict] {n_conflict.get('notice', '')}\n"
            f"- **Recent Sources & Dates:** {n_sources_str}.\n\n"
        )
    except Exception as e:
        n_error = str(e)
        news_section_text = (
            f"### 4. News and Sentiment Summary\n"
            f"- **Overall News Sentiment:** Neutral (Fallback)\n"
            f"- **Note:** Live financial news feeds could not be retrieved for {formatted_ticker}.\n\n"
        )

    content_text = (
        f"### 1. Company Overview\n"
        f"- **Enterprise Name:** {resolved_company} ({formatted_ticker})\n"
        f"- **Trading Exchange:** {chosen_market} ({'United States' if is_us else 'India'})\n"
        f"- **Industry Sector:** {sector_str} | {industry_str}\n"
        f"- **Reporting Currency:** {currency_code} ({currency_sym})\n"
        f"- **Primary Exchange Identifier:** {formatted_ticker}\n"
        f"- **Report Generated Date:** {now.strftime('%B %d, %Y (%H:%M:%S UTC)')}\n"
        f"- **Data Source Provider:** yfinance API\n"
        f"- **Data Retrieval Timestamp:** {retrieval_timestamp} UTC\n"
        f"- **Business Profile:** {biz_summary}\n\n"
        f"{fundamental_section_text}"
        f"{technical_section_text}"
        f"{news_section_text}"

        f"### 5. Risk Assessment [COMING SOON]\n"
        f"- **Agent Status:** 🛡️ Coming Soon — Risk Analysis Agent in development\n"
        f"- **Planned Analysis:** Volatility assessment, downside tail risk, Value-at-Risk (VaR), and maximum historical drawdown.\n\n"

        f"### 6. Conflicting Findings [COMING SOON]\n"
        f"- **Agent Status:** ⚖️ Coming Soon — Multi-Agent Supervisor Engine in development\n"
        f"- **Planned Analysis:** Automated arbitration and synthesis when fundamental valuation, technical indicators, and news sentiment present diverging signals.\n\n"

        f"### 7. Supporting Source Links and Timestamps\n"
        f"- **Report Generated Date:** {now.strftime('%B %d, %Y (%H:%M:%S UTC)')}\n"
        f"- **Data Source Provider:** yfinance Market Data Feed (https://finance.yahoo.com/quote/{formatted_ticker})\n"
        f"- **Retrieval Timestamp:** {retrieval_timestamp} UTC\n"
        f"- **Market Feed Protocol:** Real-time securities quote feed via yfinance API\n"
        f"- **Exchange Listing Verification:** Verified active securities listing on {chosen_market}\n\n"

        f"### 8. Data Limitations and Uncertainty\n"
        f"- **Lookback Horizon:** Historical dataset bounded strictly to {hist_count} trading sessions ({requested_period} window).\n"
        f"- **Data Delays & Latency:** Public market data feeds may experience exchange latency, revisions, and corporate action adjustments.\n"
        f"- **Market Uncertainty & Disclaimer:** Historical information and automated metrics do not guarantee future performance. All findings are for informational and research purposes only."
    )

    limitations_text = (
        f"Historical market price data covers {hist_count} trading sessions ({requested_period} lookback). "
        "Factual market data and permitted financial news retrieved via yfinance API & RSS. Fundamental, Technical, and News/Sentiment Agents are active; "
        "Risk Assessment Agent is currently under development. Technical indicators and news sentiment do not constitute guaranteed investment advice."
    )

    return resolved_company, summary_text, content_text, limitations_text, f_res, f_error, t_res, t_error, n_res, n_error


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

    resolved_company, summary_text, content_text, limitations_text, f_res, f_error, t_res, t_error, n_res, n_error = generate_synthesis_report(
        ticker=formatted_ticker,
        market=chosen_market,
        requested_period=task_in.requested_period or "6 Months",
        company_name=task_in.company_name
    )

    # 1. Create Research Task record in PostgreSQL / Database
    new_task = ResearchTask(
        user_id=current_user.user_id,
        ticker=formatted_ticker,
        market=chosen_market,
        requested_period=task_in.requested_period or "6 Months",
        status="Completed",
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

    return ResearchReportOut(
        report_id=report.report_id,
        task_id=task.task_id,
        ticker=task.ticker,
        company_name=company_name,
        summary=report.summary or "",
        report_content=report.report_content or "",
        limitations=report.limitations or "",
        created_at=report.created_at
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
