from datetime import datetime, timezone
import numpy as np
import pandas as pd
import yfinance as yf
from .indicators import calculate_indicators
from .features import create_features, add_market_features
from .conditions import identify_conditions
from .forecast import make_forecast
from .config import load_config

class DataUnavailable(Exception):
    pass

def fetch_history(ticker, zone):
    raw = yf.download(ticker, period='3y', interval='1d', auto_adjust=True, progress=False, threads=False)
    if raw.empty:
        raise DataUnavailable('No historical prices available')
    if isinstance(raw.columns, pd.MultiIndex):
        raw.columns = raw.columns.get_level_values(0)
    raw = raw.reset_index()
    raw['Date'] = pd.to_datetime(raw['Date']).dt.tz_localize(None).dt.normalize()
    today = pd.Timestamp.now(tz=zone).tz_localize(None).normalize()
    cols = ['Open','High','Low','Close','Volume']
    raw = raw[['Date']+cols].replace([np.inf,-np.inf],np.nan).dropna()
    raw = raw[(raw.Date < today) & (raw[cols[:4]] > 0).all(axis=1) & (raw.Volume >= 0)]
    raw = raw[(raw.High >= raw[['Open','Low','Close']].max(axis=1)) & (raw.Low <= raw[['Open','High','Close']].min(axis=1))]
    raw = raw.sort_values('Date').drop_duplicates('Date',keep='last').reset_index(drop=True)
    if raw.empty:
        raise DataUnavailable('No valid completed trading sessions')
    return raw

def number(x):
    return float(x) if pd.notna(x) and np.isfinite(x) else None

def analyze_stock(ticker):
    indian = ticker.upper().endswith(('.NS','.BO'))
    zone = 'Asia/Kolkata' if indian else 'America/New_York'
    data = create_features(calculate_indicators(fetch_history(ticker,zone)))
    row = data.iloc[-1]
    fields = ['Open','High','Low','Close','Volume','SMA_20','SMA_50','SMA_200','EMA_12','EMA_26','RSI_14','MACD','MACD_Signal','MACD_Histogram','Volatility_21','Volatility_63']
    forecast = {'status':'unavailable','reason':'Forecast validated on Indian NSE stocks only'}
    # BSE and US historical analysis remain available; no unvalidated forecast.
    if ticker.upper().endswith('.NS'):
        try:
            market = fetch_history('^NSEI','Asia/Kolkata').rename(columns={'Close':'Market_Close'})
            for p in [1,5,21,63]:
                market[f'Market_Return_{p}'] = market.Market_Close.pct_change(p,fill_method=None)
            market['Market_Volatility_21'] = market.Market_Return_1.rolling(21).std()*np.sqrt(252)*100
            enriched = add_market_features(data,market)
            forecast = make_forecast(enriched.iloc[-1])
        except Exception as exc:
            import logging
            logging.getLogger(__name__).exception('Forecast failed for %s',ticker)
            forecast = {'status':'unavailable','reason':'Market features or model unavailable; see server log'}
    threshold = float(load_config()['VOLATILITY_THRESHOLD']) if indian else None
    vol = number(row.Volatility_21)
    classification = ('Volatile' if vol >= threshold else 'Stable') if vol is not None and threshold is not None else 'Unavailable'
    return {'ticker':ticker,'source':'Yahoo Finance','retrieved_at':datetime.now(timezone.utc).isoformat(),
            'as_of':str(row.Date.date()),'adjusted_prices':True,'currency':'INR' if indian else 'USD',
            'indicators':{k:number(row[k]) for k in fields},'conditions':identify_conditions(row),
            'historical_returns':{str(p):number(row[f'Return_{p}']*100) for p in [5,21,63,126,252]},
            'volatility':{'annualized_percent':vol,'threshold':threshold,'classification':classification},
            'history':[{'date':str(r.Date.date()),**{k:number(r[k]) for k in fields}} for _,r in data.tail(252).iterrows()],
            'forecast':forecast,'disclaimer':'Historical indicators and experimental forecasts are not guaranteed predictions.'}
