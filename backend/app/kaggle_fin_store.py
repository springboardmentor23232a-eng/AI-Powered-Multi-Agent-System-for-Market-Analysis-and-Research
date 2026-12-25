"""Read access to the loaded Kaggle financial-statements data."""
from typing import Dict, List, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from .kaggle_fin_mapping import name_matches, norm_name
from .kaggle_fin_models import KaggleFinancial


def dataset_info(db: Session) -> Dict:
    n, = db.query(func.count(func.distinct(KaggleFinancial.company_key))).one()
    ds = db.query(KaggleFinancial.dataset, KaggleFinancial.multiplier, func.max(KaggleFinancial.loaded_at)) \
        .group_by(KaggleFinancial.dataset, KaggleFinancial.multiplier).first()
    return {"companies": n, "dataset": ds[0] if ds else None, "multiplier": ds[1] if ds else None,
            "loaded_at": ds[2] if ds else None}


def search(db: Session, q: str, limit: int = 20) -> List[Dict]:
    key = norm_name(q)
    query = db.query(KaggleFinancial.company_key, func.min(KaggleFinancial.company), func.min(KaggleFinancial.category),
                     func.min(KaggleFinancial.year), func.max(KaggleFinancial.year), func.count(KaggleFinancial.id)) \
        .group_by(KaggleFinancial.company_key)
    if key:
        query = query.filter(KaggleFinancial.company_key.contains(key))
    rows = query.order_by(func.min(KaggleFinancial.company)).limit(limit).all()
    return [{"company": r[1], "category": r[2], "first_year": r[3], "last_year": r[4], "years": r[5]} for r in rows]


def rows_for_company(db: Session, company: str) -> List[KaggleFinancial]:
    return (db.query(KaggleFinancial).filter(KaggleFinancial.company_key == norm_name(company))
            .order_by(KaggleFinancial.year).all())


def match_symbol(db: Session, symbol: str, yahoo_name: Optional[str] = None) -> List[KaggleFinancial]:
    """Rows of the dataset company that matches a ticker/Yahoo name exactly (no fuzzy guessing), else []."""
    keys = {r[0] for r in db.query(KaggleFinancial.company_key, KaggleFinancial.company).distinct().all()
            if name_matches(r[1], symbol, yahoo_name)}
    if len(keys) != 1:   # none, or ambiguous -> do not guess
        return []
    return (db.query(KaggleFinancial).filter(KaggleFinancial.company_key == keys.pop())
            .order_by(KaggleFinancial.year).all())
