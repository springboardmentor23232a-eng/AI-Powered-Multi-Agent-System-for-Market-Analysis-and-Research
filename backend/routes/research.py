
import json
import math

from fastapi import (
    APIRouter,
    Depends,
    status,
    BackgroundTasks,
    HTTPException
)

from sqlalchemy.orm import Session
from datetime import datetime, timezone

from database import get_db, SessionLocal
from models import (
    ResearchTask,
    AgentTask,
    AgentTaskAttempt,
    User,
)

from schemas import (
    ResearchTaskCreate,
    ResearchTaskResponse,
    ResearchTaskUpdate
)

from routes.authentication import get_current_user
from routes.agents import run_supervisor_background

from services.stock_data_service import collect_stock_data

from services.financial_analysis_service import (
    analyze_stock_data,
    generate_research_report
)

from services.fundamental_analysis_service import (
    generate_fundamental_report
)

from services.peer_comparison_service import (
    compare_with_peers
)

# News and Sentiment Analysis Agent
from services.news_sentiment_service import (
    analyze_company_news
)

# Official company domain configuration
from services.company_domain_service import (
    get_official_company_domains
)

# Stock Prediction Agent
from services.stock_prediction_service import (
    generate_stock_prediction
)

# Hybrid ML-Based Risk Analysis Agent
from services.risk_analysis_service import (
    analyze_risk
)
# Experimental ML-Based Volatility Forecast
from services.ml_volatility_forecast_service import (
    predict_ml_volatility
)

router = APIRouter(
    prefix="/research",
    tags=["Research History"]
)


# =====================================================
# HELPER: EXTRACT HISTORICAL CLOSING PRICES
# =====================================================

def extract_closing_prices(stock_data):

    if not isinstance(stock_data, dict):
        return []

    historical_data = stock_data.get(
        "historical_data",
        []
    )

    if not isinstance(historical_data, list):
        return []

    closing_prices = []

    for record in historical_data:

        if not isinstance(record, dict):
            continue

        close_price = record.get("close")

        try:

            close_price = float(close_price)

            if (
                math.isfinite(close_price)
                and close_price > 0
            ):

                closing_prices.append(close_price)

        except (TypeError, ValueError):

            continue

    return closing_prices


# =====================================================
# HELPER: EXTRACT HISTORICAL OHLCV DATA
# =====================================================

def extract_historical_data(stock_data):

    """
    Extracts historical OHLCV records for ML inference.

    Expected structure:

    [
        {
            "date": "2026-12-15",
            "open": 100.0,
            "high": 105.0,
            "low": 99.0,
            "close": 103.0,
            "volume": 1500000
        }
    ]

    Returns an empty list if historical data
    is unavailable.
    """

    if not isinstance(stock_data, dict):
        return []

    historical_data = stock_data.get(
        "historical_data",
        []
    )

    if not isinstance(historical_data, list):
        return []

    return historical_data


# =====================================================
# HELPER: FIND COMPANY SECTOR
# =====================================================

def extract_company_sector(*reports):

    """
    Searches available research reports for a sector field.

    Does not assume that every company belongs to
    a particular sector.
    """

    possible_keys = (
        "sector",
        "industry"
    )

    def search_dictionary(data):

        if isinstance(data, dict):

            for key in possible_keys:

                value = data.get(key)

                if (
                    isinstance(value, str)
                    and value.strip()
                ):

                    return value.strip()

            for value in data.values():

                result = search_dictionary(value)

                if result:
                    return result

        elif isinstance(data, list):

            for item in data:

                result = search_dictionary(item)

                if result:
                    return result

        return None

    for report in reports:

        sector = search_dictionary(report)

        if sector:
            return sector

    return "unknown"


# =====================================================
# BACKGROUND RESEARCH PROCESSING
# =====================================================

def mark_task_processing(research_id: int):

    db = SessionLocal()

    try:

        # STEP 1: FIND RESEARCH TASK

        task = (
            db.query(ResearchTask)
            .filter(
                ResearchTask.research_id == research_id
            )
            .first()
        )

        if not task:

            print(
                f"Research task {research_id} not found."
            )

            return

        # STEP 2: MARK TASK AS PROCESSING

        task.status = "Processing"
        task.report_content = None

        db.commit()

        ticker = task.ticker
        company_name = task.company_name
        market = task.market

        # STEP 3: COLLECT STOCK MARKET DATA

        stock_data = collect_stock_data(
            ticker,
            market,
            task.analysis_period
        )

        if not stock_data:

            raise ValueError(
                f"No stock market data available for {ticker}."
            )

        normalized_ticker = stock_data["ticker"]

        # -------------------------------------------------
        # STEP 4: TECHNICAL ANALYSIS
        # -------------------------------------------------

        technical_analysis = analyze_stock_data(
            stock_data
        )

        technical_report = generate_research_report(
            technical_analysis
        )

        # -------------------------------------------------
        # STEP 5: FUNDAMENTAL ANALYSIS
        # -------------------------------------------------

        fundamental_report = generate_fundamental_report(
            normalized_ticker
        )

        # -------------------------------------------------
        # STEP 6: PEER COMPARISON
        # -------------------------------------------------

        try:

            peer_comparison_report = compare_with_peers(
                normalized_ticker
            )

        except Exception as peer_error:

            print(
                f"Peer comparison unavailable for "
                f"{ticker}: {peer_error}"
            )

            peer_comparison_report = {

                "company": normalized_ticker,

                "peer_comparison_available": False,

                "message": (
                    "Peer comparison could not be completed."
                ),

                "details": str(peer_error)

            }

        # -------------------------------------------------
        # STEP 7: NEWS AND SENTIMENT ANALYSIS
        # -------------------------------------------------

        try:

            print(
                f"Starting News and Sentiment Analysis "
                f"for {company_name} ({ticker})."
            )

            official_domains = get_official_company_domains(
                normalized_ticker
            )

            print(
                f"Configured official domains for "
                f"{normalized_ticker}: {official_domains}"
            )

            news_sentiment_report = analyze_company_news(

                ticker=normalized_ticker,

                market=market,

                company_name=company_name,

                count=10,

                official_company_domains=official_domains

            )

            print(
                f"News and Sentiment Analysis completed "
                f"for {ticker}."
            )

        except Exception as news_error:

            print(
                f"News and Sentiment Analysis unavailable "
                f"for {ticker}: {news_error}"
            )

            news_sentiment_report = {

                "analysis_available": False,

                "company": company_name,

                "ticker": normalized_ticker,

                "message": (
                    "News and Sentiment Analysis "
                    "could not be completed."
                ),

                "details": str(news_error),

                "total_news": 0,

                "total_articles_analyzed": 0,

                "failed_articles": 0,

                "sentiment_distribution": {},

                "company_relevance_distribution": {},

                "corporate_event_distribution": {},

                "articles": []

            }

        # -------------------------------------------------
        # STEP 8: PREPARE EXTENDED HISTORICAL DATA
        # -------------------------------------------------

        """
        Five years of historical data are used for:

        1. Stock Prediction Agent.
        2. ML Risk Prediction component.

        The original analysis-period data remains
        available for technical and historical
        report calculations.

        We collect the extended dataset only once
        and reuse it for both agents.
        """

        extended_stock_data = None

        prediction_stock_data = None

        try:

            print(
                f"Preparing five-year historical data "
                f"for {normalized_ticker}."
            )

            if task.analysis_period == "5y":

                extended_stock_data = stock_data

            else:

                extended_stock_data = collect_stock_data(

                    ticker=normalized_ticker,

                    market=market,

                    period="5y"

                )

            if not isinstance(extended_stock_data, dict):

                raise ValueError(
                    "Five-year historical stock data "
                    "is unavailable."
                )

            extended_history = extract_historical_data(
                extended_stock_data
            )

            if not extended_history:

                raise ValueError(
                    "Five-year historical OHLCV data is empty."
                )

            prediction_stock_data = extended_stock_data

            print(
                f"Extended historical data prepared: "
                f"{len(extended_history)} records."
            )

        except Exception as history_error:

            print(
                f"Extended historical data unavailable "
                f"for {normalized_ticker}: {history_error}"
            )

            extended_stock_data = None

            prediction_stock_data = None

        # -------------------------------------------------
        # STEP 9: STOCK PREDICTION ANALYSIS
        # -------------------------------------------------

        prediction_report = {

            "analysis_available": False,

            "ticker": normalized_ticker,

            "message": (
                "Stock Prediction Analysis could not be completed."
            )

        }

        try:

            print(
                f"Starting Stock Prediction Analysis "
                f"for {normalized_ticker}."
            )

            if not prediction_stock_data:

                raise ValueError(
                    "Five-year historical stock data "
                    "is unavailable."
                )

            prediction_report = generate_stock_prediction(
                prediction_stock_data
            )

            if not isinstance(prediction_report, dict):

                raise ValueError(
                    "Prediction service returned an invalid result."
                )

            prediction_report["analysis_available"] = True

            print(
                f"Stock Prediction Analysis completed "
                f"for {normalized_ticker}."
            )

        except Exception as prediction_error:

            print(
                f"Stock Prediction Analysis unavailable "
                f"for {normalized_ticker}: {prediction_error}"
            )

            prediction_report = {

                "analysis_available": False,

                "ticker": normalized_ticker,

                "message": (
                    "Stock Prediction Analysis could not "
                    "be completed."
                ),

                "details": str(prediction_error)

            }

        # -------------------------------------------------
        # STEP 10: COMBINE EXISTING AGENT REPORTS
        # -------------------------------------------------

        combined_report = {

            "technical_analysis": technical_report,

            "technical_analysis_data": technical_analysis,

            "fundamental_analysis": fundamental_report,

            "peer_comparison": peer_comparison_report,

            "news_sentiment_analysis": news_sentiment_report,

            "prediction_analysis": prediction_report

        }

        # -------------------------------------------------
        # STEP 11: PREPARE DATA FOR RISK ANALYSIS
        # -------------------------------------------------

        # Keep the original analysis-period closing prices
        # for the existing statistical risk services.

        closing_prices = extract_closing_prices(
            stock_data
        )

        # Use five-year OHLCV history for ML inference.
        # If extended history is unavailable, fall back
        # to the original research-period history.
        #
        # The ML service will decide whether the available
        # records are sufficient for prediction.

        if extended_stock_data:

            ml_historical_data = extract_historical_data(
                extended_stock_data
            )

        else:

            ml_historical_data = extract_historical_data(
                stock_data
            )

        sector = extract_company_sector(

            technical_analysis,

            fundamental_report,

            peer_comparison_report,

            news_sentiment_report

        )

        print(
            f"Risk Analysis sector identified: {sector}"
        )

        print(
            f"Historical closing prices available: "
            f"{len(closing_prices)}"
        )

        print(
            f"Historical OHLCV records available for ML: "
            f"{len(ml_historical_data)}"
        )

        # -------------------------------------------------
        # STEP 12: HYBRID ML-BASED RISK ANALYSIS AGENT
        # -------------------------------------------------

        try:

            print(
                f"Starting Hybrid ML-Based Risk Analysis "
                f"for {normalized_ticker}."
            )

            risk_report = analyze_risk(

                combined_report=combined_report,

                closing_prices=closing_prices,

                sector=sector,

                historical_data=ml_historical_data,

                market=market,

                analysis_period=task.analysis_period

            )

            if not isinstance(risk_report, dict):

                raise ValueError(
                    "Risk Analysis Agent returned an invalid result."
                )

            combined_report["risk_analysis"] = risk_report

            print(
                f"Risk Analysis Agent completed "
                f"for {normalized_ticker}."
            )

            risk_summary = risk_report.get(
                "summary",
                {}
            )

            print(
                "Total Risk Components:",
                risk_summary.get("total_components")
            )

            print(
                "Successful Risk Components:",
                risk_summary.get("successful_components")
            )

            print(
                "Failed Risk Components:",
                risk_summary.get("failed_components")
            )

            print(
                "Warning Risk Components:",
                risk_summary.get("warning_components")
            )

            print(
                "Unavailable Risk Components:",
                risk_summary.get("unavailable_components")
            )

            # Display ML prediction result.

            analyses = risk_report.get(
                "analyses",
                {}
            )

            ml_result = analyses.get(
                "ml_risk_prediction",
                {}
            )

            print(
                "ML Risk Prediction Status:",
                ml_result.get("analysis_status")
            )

            print(
                "ML Predicted Risk:",
                ml_result.get("predicted_risk", "Unavailable")
            )

        except Exception as risk_error:

            print(
                f"Risk Analysis unavailable "
                f"for {normalized_ticker}: {risk_error}"
            )

            combined_report["risk_analysis"] = {

                "analysis_status": "failed",

                "risk_analysis_available": False,

                "sector": sector,

                "message": (
                    "Risk Analysis Agent could not be completed."
                ),

                "details": str(risk_error)

            }


        # -------------------------------------------------
        # STEP 12B: EXPERIMENTAL ML VOLATILITY FORECAST
        # -------------------------------------------------

        try:

            print(
                f"Starting Experimental ML Volatility Forecast "
                f"for {normalized_ticker}."
            )

            volatility_report = predict_ml_volatility(
                ml_historical_data
            )

            if not isinstance(volatility_report, dict):

                raise ValueError(
                    "ML Volatility Forecast returned an invalid result."
                )

            combined_report["volatility_forecast"] = (
                volatility_report
            )

            print(
                f"ML Volatility Forecast completed "
                f"for {normalized_ticker}."
            )

            print(
                "Volatility Forecast Status:",
                volatility_report.get("analysis_status")
            )

            print(
                "Predicted Annualized Volatility:",
                volatility_report.get(
                    "predicted_annualized_volatility_percent",
                    "Unavailable"
                )
            )

            print(
                "Forecast Horizon:",
                volatility_report.get(
                    "forecast_horizon_trading_sessions"
                )
            )

            print(
                "Model Deployment Ready:",
                volatility_report.get("deployment_ready")
            )

        except Exception as volatility_error:

            print(
                f"ML Volatility Forecast unavailable "
                f"for {normalized_ticker}: {volatility_error}"
            )

            combined_report["volatility_forecast"] = {

                "analysis_status": "failed",

                "analysis_available": False,

                "forecast_type": "experimental_ml_regression",

                "model_name": "HistGradientBoosting",

                "forecast_horizon_trading_sessions": 20,

                "deployment_ready": False,

                "message": (
                    "Experimental ML Volatility Forecast "
                    "could not be completed."
                ),

                "details": str(volatility_error)

            }

        # -------------------------------------------------
        # STEP 13: CONVERT COMPLETE REPORT INTO JSON
        # -------------------------------------------------

        report_json = json.dumps(

            combined_report,

            indent=4,

            allow_nan=False,

            default=str

        )

        # -------------------------------------------------
        # STEP 14: SAVE COMPLETE RESEARCH REPORT
        # -------------------------------------------------

        task.report_content = report_json

        task.status = "Completed"

        db.commit()

        print(
            f"Research completed successfully for {ticker}."
        )

        print(
            "Technical, fundamental, peer comparison, "
            "news sentiment, prediction, and hybrid risk "
            "analysis reports saved."
        )

    except Exception as error:

        # -------------------------------------------------
        # HANDLE MAIN RESEARCH FAILURE
        # -------------------------------------------------

        db.rollback()

        try:

            failed_task = (
                db.query(ResearchTask)
                .filter(
                    ResearchTask.research_id == research_id
                )
                .first()
            )

            if failed_task:

                failed_task.status = "Failed"

                failed_task.report_content = json.dumps(

                    {
                        "error": "Research processing failed.",
                        "details": str(error)
                    },

                    indent=4

                )

                db.commit()

        except Exception as db_error:

            db.rollback()

            print(
                f"Could not save failure status: {db_error}"
            )

        print(
            f"Research processing error for task "
            f"{research_id}: {error}"
        )

    finally:

        db.close()


# =====================================================
# CREATE A NEW RESEARCH TASK
# =====================================================

@router.post(
    "/tasks",
    response_model=ResearchTaskResponse,
    status_code=status.HTTP_201_CREATED
)
def create_research_task(
    task_data: ResearchTaskCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):

    new_task = ResearchTask(

        user_id=current_user.id,

        company_name=task_data.company_name,

        ticker=task_data.ticker.strip().upper(),

        market=task_data.market,

        analysis_period=task_data.analysis_period,

        status="Pending"

    )

    db.add(new_task)

    db.commit()

    db.refresh(new_task)

    background_tasks.add_task(
        run_supervisor_background,
        new_task.research_id,
        current_user.id,
    )

    return new_task


# =====================================================
# GET RESEARCH HISTORY
# =====================================================

@router.get(
    "/tasks",
    response_model=list[ResearchTaskResponse]
)
def get_research_history(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):

    research_tasks = (

        db.query(ResearchTask)

        .filter(
            ResearchTask.user_id == current_user.id
        )

        .order_by(
            ResearchTask.research_date.desc()
        )

        .all()

    )

    return research_tasks


# =====================================================
# GET LIVE SUPERVISOR EXECUTION STATUS
# =====================================================

@router.get("/tasks/{research_id}/execution-status")
def get_execution_status(
    research_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):

    # -------------------------------------------------
    # 1. Verify research ownership
    # -------------------------------------------------

    research_task = (
        db.query(ResearchTask)
        .filter(
            ResearchTask.research_id == research_id,
            ResearchTask.user_id == current_user.id
        )
        .first()
    )

    if not research_task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Research task not found."
        )

    # -------------------------------------------------
    # 2. Calculate duration safely
    # -------------------------------------------------

    def calculate_duration(started_at, completed_at=None):

        if not started_at:
            return None

        if started_at.tzinfo is None:
            started_at = started_at.replace(
                tzinfo=timezone.utc
            )

        if completed_at is None:
            completed_at = datetime.now(timezone.utc)

        elif completed_at.tzinfo is None:
            completed_at = completed_at.replace(
                tzinfo=timezone.utc
            )

        duration = (
            completed_at - started_at
        ).total_seconds()

        return round(max(0.0, duration), 4)

    # -------------------------------------------------
    # 3. Retrieve specialist agent records
    # -------------------------------------------------

    agent_tasks = (
        db.query(AgentTask)
        .filter(
            AgentTask.research_id == research_id
        )
        .order_by(AgentTask.agent_task_id.asc())
        .all()
    )

    agents = []

    # -------------------------------------------------
    # 4. Build agent execution details
    # -------------------------------------------------

    for agent in agent_tasks:

        attempts = sorted(
            agent.attempts,
            key=lambda attempt: attempt.attempt_number
        )

        attempt_details = []

        for attempt in attempts:

            attempt_details.append({
                "attempt_number": attempt.attempt_number,
                "status": attempt.status,
                "error": attempt.error,
                "started_at": (
                    attempt.started_at.isoformat()
                    if attempt.started_at else None
                ),
                "completed_at": (
                    attempt.completed_at.isoformat()
                    if attempt.completed_at else None
                ),
                "duration_sec": calculate_duration(
                    attempt.started_at,
                    attempt.completed_at
                )
            })

        agent_duration = calculate_duration(
            agent.started_at,
            agent.completed_at
        )

        agents.append({

            "agent_task_id": agent.agent_task_id,

            "agent_name": agent.agent_name,

            "status": agent.status,

            "retry_count": agent.retry_count,

            "error": agent.error,

            "started_at": (
                agent.started_at.isoformat()
                if agent.started_at else None
            ),

            "completed_at": (
                agent.completed_at.isoformat()
                if agent.completed_at else None
            ),

            "duration_sec": agent_duration,

            "attempts": attempt_details

        })

    # -------------------------------------------------
    # 5. Return execution status
    # -------------------------------------------------

    return {

        "research_id": research_task.research_id,

        "research_status": research_task.status,

        "agents": agents

    }


# =====================================================
# UPDATE RESEARCH TASK
# =====================================================

@router.patch(
    "/tasks/{research_id}",
    response_model=ResearchTaskResponse
)
def update_research_task(
    research_id: int,
    task_data: ResearchTaskUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):

    task = (

        db.query(ResearchTask)

        .filter(
            ResearchTask.research_id == research_id,
            ResearchTask.user_id == current_user.id
        )

        .first()

    )

    if not task:

        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Research task not found"
        )

    allowed_statuses = [
        "Pending",
        "Processing",
        "Completed",
        "Failed"
    ]

    if task_data.status not in allowed_statuses:

        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid research status"
        )

    task.status = task_data.status

    if task_data.report_content is not None:

        task.report_content = task_data.report_content

    db.commit()

    db.refresh(task)

    return task


# =====================================================
# DELETE A RESEARCH TASK
# =====================================================

@router.delete(
    "/tasks/{research_id}",
    status_code=status.HTTP_200_OK
)
def delete_research_task(
    research_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):

    task = (

        db.query(ResearchTask)

        .filter(
            ResearchTask.research_id == research_id,
            ResearchTask.user_id == current_user.id
        )

        .first()

    )

    if not task:

        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Research task not found"
        )

    db.delete(task)

    db.commit()

    return {
        "message": "Research task deleted successfully"
    }


# =====================================================
# DELETE ALL RESEARCH HISTORY
# =====================================================

@router.delete(
    "/tasks",
    status_code=status.HTTP_200_OK
)
def delete_all_research_history(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):

    deleted_count = (

        db.query(ResearchTask)

        .filter(
            ResearchTask.user_id == current_user.id
        )

        .delete(synchronize_session=False)

    )

    db.commit()

    return {

        "message": (
            "All research history deleted successfully"
        ),

        "deleted_count": deleted_count

    }
