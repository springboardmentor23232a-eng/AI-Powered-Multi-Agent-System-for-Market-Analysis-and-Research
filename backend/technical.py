from fastapi import APIRouter, Depends, HTTPException
from auth import get_current_user
from market_data import get_stock_info
from technical_agent.agent import analyze_stock, DataUnavailable
import logging

router = APIRouter(tags=['technical'])

@router.get('/stocks/{ticker}/technical-analysis')
def technical_analysis(ticker: str, current_user=Depends(get_current_user)):
    stock = get_stock_info(ticker)
    if not stock:
        raise HTTPException(400, 'Unknown or unverifiable ticker')
    try:
        return analyze_stock(stock['ticker'])
    except DataUnavailable as exc:
        raise HTTPException(502, str(exc)) from exc
    except Exception as exc:
        logging.getLogger(__name__).exception('Technical analysis failed')
        raise HTTPException(500, 'Technical analysis failed; see server log') from exc
