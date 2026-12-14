from functools import lru_cache
import joblib
import numpy as np
import pandas as pd
from .config import MODEL_DIR, load_config
from .features import FEATURES

@lru_cache(maxsize=2)
def load_model(horizon):
    filename = {5:'short_term_model.joblib',21:'medium_term_model.joblib'}[horizon]
    bundle = joblib.load(MODEL_DIR / filename)
    if bundle['features'] != FEATURES or bundle['horizon'] != horizon:
        raise ValueError('Model metadata mismatch')
    return bundle

def make_forecast(row):
    threshold = float(load_config()['VOLATILITY_THRESHOLD'])
    volatility = float(row['Volatility_21'])
    if not np.isfinite(volatility):
        return {'status':'unavailable','reason':'Insufficient volatility history'}
    category = 'Volatile' if volatility >= threshold else 'Stable'
    horizon = 5 if category == 'Volatile' else 21
    X = row[FEATURES].to_frame().T.astype(float)
    if not np.isfinite(X.to_numpy()).all():
        return {'status':'unavailable','reason':'Missing model features'}
    bundle = load_model(horizon)
    model = bundle['model']
    returns = np.zeros(horizon) if model is None else np.asarray(model.predict(X))[0]
    price = float(row['Close'])
    lower = price * (1 + returns + bundle['uncertainty']['lower'])
    upper = price * (1 + returns + bundle['uncertainty']['upper'])
    prices = price * (1 + returns)
    if not np.isfinite([prices,lower,upper]).all() or (prices <= 0).any():
        return {'status':'unavailable','reason':'Invalid forecast output'}
    dates = pd.bdate_range(row['Date'] + pd.Timedelta(days=1), periods=horizon)
    return {'status':'ok','classification':category,'horizon':horizon,
            'model':bundle['model_name'],'threshold':threshold,
            'growth_percent':float(returns[-1]*100),'final_price':float(prices[-1]),
            'boundary':str(row['Date'].date()),'last_price':price,
            'points':[{'date':str(d.date()),'predicted':float(p),'lower':max(0.,float(l)), 'upper':float(u)} for d,p,l,u in zip(dates,prices,lower,upper)],
            'warning':'Experimental forecast; limited predictive advantage. Dates exclude weekends only; ranges are empirical, not guarantees.'}
