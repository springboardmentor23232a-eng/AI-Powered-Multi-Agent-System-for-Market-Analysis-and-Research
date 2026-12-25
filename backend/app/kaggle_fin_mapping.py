"""Pure helpers (pandas only) for the Kaggle *financial statements* dataset:
column matching, unit handling, and conversion to the table format used by fundamental_analysis.py.

Nothing is guessed: columns are matched by name only, and the loader prints what was and was not matched."""
import math
import re
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

# standard field -> accepted column names (compared after normalisation: lower-case, no spaces/punctuation, no "(units)")
ALIASES: Dict[str, List[str]] = {
    "company": ["company", "companyname", "name", "ticker", "symbol", "firm"],
    "year": ["year", "fiscalyear", "fy", "reportyear", "date"],
    "category": ["category", "sector", "industry"],
    "revenue": ["revenue", "totalrevenue", "sales", "netsales", "totalsales"],
    "gross_profit": ["grossprofit"],
    "operating_income": ["operatingincome", "ebit", "operatingprofit"],
    "net_income": ["netincome", "netprofit", "profitaftertax", "netearnings"],
    "ebitda": ["ebitda"],
    "eps": ["eps", "earningspershare", "dilutedeps", "basiceps"],
    "total_assets": ["totalassets", "assets"],
    "total_liabilities": ["totalliabilities", "liabilities"],
    "total_equity": ["shareholdersequity", "totalequity", "equity", "totalshareholdersequity", "stockholdersequity", "shareholderequity"],
    "total_debt": ["totaldebt", "debt"],
    "cash": ["cash", "cashandcashequivalents", "cashequivalents"],
    "current_assets": ["currentassets", "totalcurrentassets"],
    "current_liabilities": ["currentliabilities", "totalcurrentliabilities"],
    "operating_cash_flow": ["operatingcashflow", "cashflowfromoperating", "cashflowfromoperatingactivities",
                            "netcashfromoperatingactivities", "cashfromoperations", "netcashprovidedbyoperatingactivities"],
    "free_cash_flow": ["freecashflow", "fcf"],
    "market_cap": ["marketcap", "marketcapitalization"],
}
# amounts that are scaled by --multiplier (per-share figures, ratios and market cap are not)
MONETARY = ["revenue", "gross_profit", "operating_income", "net_income", "ebitda", "total_assets", "total_liabilities",
            "total_equity", "total_debt", "cash", "current_assets", "current_liabilities", "operating_cash_flow",
            "free_cash_flow"]
NUMERIC = MONETARY + ["eps", "market_cap"]

# standard field -> (statement group, line-item name understood by fundamental_analysis.ITEM_ALIASES)
TO_TABLE = {
    "revenue": ("income", "Total Revenue"), "gross_profit": ("income", "Gross Profit"),
    "operating_income": ("income", "Operating Income"), "net_income": ("income", "Net Income"),
    "ebitda": ("income", "EBITDA"), "eps": ("income", "Diluted EPS"),
    "total_assets": ("balance", "Total Assets"), "total_liabilities": ("balance", "Total Liabilities Net Minority Interest"),
    "total_equity": ("balance", "Stockholders Equity"), "total_debt": ("balance", "Total Debt"),
    "cash": ("balance", "Cash And Cash Equivalents"), "current_assets": ("balance", "Current Assets"),
    "current_liabilities": ("balance", "Current Liabilities"),
    "operating_cash_flow": ("cashflow", "Operating Cash Flow"), "free_cash_flow": ("cashflow", "Free Cash Flow"),
}


def norm(s: Any) -> str:
    s = re.sub(r"\(.*?\)", "", str(s))
    return re.sub(r"[^a-z0-9]", "", s.lower())


def norm_name(s: Any) -> str:
    """Company-name key: lower-case, no punctuation, common legal suffixes removed."""
    s = re.sub(r"[^a-z0-9 ]", " ", str(s).lower())
    s = re.sub(r"\b(inc|incorporated|corp|corporation|co|company|ltd|limited|plc|llc|the|holdings|group|sa|ag|nv)\b", " ", s)
    return re.sub(r"\s+", "", s)


def map_columns(columns) -> Tuple[Dict[str, str], List[str]]:
    """Returns ({standard_field: original_column}, [unmatched original columns])."""
    by_norm: Dict[str, str] = {}
    for c in columns:
        by_norm.setdefault(norm(c), c)
    mapping, used = {}, set()
    for field, names in ALIASES.items():
        for n in names:
            col = by_norm.get(n)
            if col is not None and col not in used:
                mapping[field] = col
                used.add(col)
                break
    return mapping, [c for c in columns if c not in used]


def _num(v) -> Optional[float]:
    try:
        if v is None:
            return None
        if isinstance(v, str):
            v = v.replace(",", "").replace("$", "").strip()
            if v in ("", "-", "N/A", "n/a", "NA", "nan"):
                return None
        f = float(v)
        return None if math.isnan(f) or math.isinf(f) else f
    except (TypeError, ValueError):
        return None


def frame_to_records(df: pd.DataFrame, mapping: Dict[str, str], multiplier: float = 1.0) -> List[Dict[str, Any]]:
    """One record per company-year: {"company","category","year","data":{std: float},"raw":{col: value}}."""
    if "company" not in mapping or "year" not in mapping:
        raise ValueError("Could not find a company column and a year column.")
    years = pd.to_numeric(df[mapping["year"]], errors="coerce")
    if years.isna().mean() > 0.5:  # maybe full dates
        years = pd.to_datetime(df[mapping["year"]], errors="coerce").dt.year
    out = []
    for idx, row in df.iterrows():
        y = years.loc[idx]
        company = row[mapping["company"]]
        if pd.isna(y) or pd.isna(company) or not str(company).strip():
            continue
        data = {}
        for f in NUMERIC:
            if f in mapping:
                v = _num(row[mapping[f]])
                if v is not None and f in MONETARY:
                    v *= multiplier
                data[f] = v
        cat = row[mapping["category"]] if "category" in mapping else None
        raw = {str(c): (None if pd.isna(v) else (v.item() if hasattr(v, "item") else v)) for c, v in row.items()}
        out.append({"company": str(company).strip(), "category": None if cat is None or pd.isna(cat) else str(cat),
                    "year": int(y), "data": data, "raw": raw})
    return out


def rows_to_tables(rows: List[Dict[str, Any]]) -> Dict[str, Dict]:
    """rows: [{"year": 2019, "data": {...}}] -> tables for fundamental_analysis.analyse().
    The dataset only gives a fiscal year, so 31 December of that year is used for ordering."""
    tables: Dict[str, Dict] = {"income_annual": {}, "balance_annual": {}, "cashflow_annual": {},
                               "income_quarterly": {}, "balance_quarterly": {}, "cashflow_quarterly": {}}
    for r in rows:
        d = f"{int(r['year'])}-12-31"
        for field, (group, item) in TO_TABLE.items():
            v = r["data"].get(field)
            if v is not None:
                tables[f"{group}_annual"].setdefault(item, {})[d] = v
    return tables


def name_matches(company: str, symbol: str, yahoo_name: Optional[str] = None) -> bool:
    """Conservative match between a dataset company and a ticker / Yahoo company name."""
    c = norm_name(company)
    if not c:
        return False
    base = norm_name(symbol.split(".")[0])
    if c == base:
        return True
    if yahoo_name:
        y = norm_name(yahoo_name)
        if y == c or (len(c) >= 4 and y.startswith(c)):
            return True
    return False
