
import json

from fastapi import (
    APIRouter,
    Depends,
    status,
    BackgroundTasks,
    HTTPException
)

from sqlalchemy.orm import Session

from database import get_db, SessionLocal
from models import ResearchTask, User

from schemas import (
    ResearchTaskCreate,
    ResearchTaskResponse,
    ResearchTaskUpdate
)

from routes.authentication import get_current_user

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


router = APIRouter(
    prefix="/research",
    tags=["Research History"]
)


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

        # STEP 4: TECHNICAL ANALYSIS

        technical_analysis = analyze_stock_data(
            stock_data
        )

        technical_report = generate_research_report(
            technical_analysis
        )

        # STEP 5: FUNDAMENTAL ANALYSIS

        fundamental_report = generate_fundamental_report(
            normalized_ticker
        )

        # STEP 6: PEER COMPARISON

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

        # STEP 7: NEWS AND SENTIMENT ANALYSIS

        try:

            print(
                f"Starting News and Sentiment Analysis "
                f"for {company_name} ({ticker})."
            )

            # Get official company domains for this ticker
            official_domains = get_official_company_domains(
                normalized_ticker
            )

            print(
                f"Configured official domains for "
                f"{normalized_ticker}: {official_domains}"
            )

            # Run News and Sentiment Agent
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

        # STEP 8: COMBINE ALL RESEARCH REPORTS

        combined_report = {

            "technical_analysis": technical_report,

            "technical_analysis_data": technical_analysis,

            "fundamental_analysis": fundamental_report,

            "peer_comparison": peer_comparison_report,

            "news_sentiment_analysis": news_sentiment_report

        }

        # STEP 9: CONVERT REPORT INTO JSON

        report_json = json.dumps(

            combined_report,

            indent=4,

            allow_nan=False,

            default=str

        )

        # STEP 10: SAVE REPORT

        task.report_content = report_json

        task.status = "Completed"

        db.commit()

        print(
            f"Research completed successfully for {ticker}."
        )

        print(
            "Technical, fundamental, peer comparison, "
            "and news sentiment reports saved."
        )

    except Exception as error:

        # HANDLE MAIN RESEARCH FAILURE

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
        mark_task_processing,
        new_task.research_id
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
