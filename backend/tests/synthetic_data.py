"""A custom training dataset laid out exactly like the features the agent uses.

It is generated, not observed. Each company has fixed traits (quality, growth, leverage,
valuation, size) that drive its yearly ratios, and the 12-month forward return depends on
those ratios plus a large random part, as in real markets. The label says whether the
company beat the median return of that fiscal year. A model trained on this data learns
the relationships built into the generator, so it demonstrates the pipeline and is not
evidence about real markets. Retrain on real data with scripts/build_training_data.py.
"""
import numpy as np
import pandas as pd

from app.ml.features import FEATURES


def _z(x):
    x = np.asarray(x, float)
    return (x - x.mean()) / (x.std() or 1)


def generate(n_companies=400, years=range(2016, 2026), seed=7) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    q, g, l, v, s = (rng.normal(size=n_companies) for _ in range(5))   # fixed traits per company
    rows = []
    for y in years:
        n = n_companies
        rg = np.clip(0.07 + 0.05 * g + rng.normal(0, 0.06, n), -0.5, 1.5)
        eg = np.clip(0.08 + 0.6 * (rg - 0.07) + 0.04 * q + rng.normal(0, 0.18, n), -3, 3)
        gm = np.clip(0.40 + 0.08 * q + rng.normal(0, 0.03, n), 0.05, 0.9)
        om = np.clip(gm - 0.22 + 0.04 * q + rng.normal(0, 0.03, n), -0.3, 0.6)
        nm = np.clip(om * 0.72 + rng.normal(0, 0.02, n), -0.4, 0.45)
        roe = np.clip(nm * np.exp(0.9 + 0.25 * l) + rng.normal(0, 0.02, n), -0.8, 1.0)
        roa = np.clip(nm * 0.8 + rng.normal(0, 0.01, n), -0.4, 0.5)
        de = np.clip(np.exp(-0.4 + 0.6 * l + rng.normal(0, 0.25, n)), 0, 8)
        ic = np.clip(np.exp(2.2 - 0.5 * l + 0.4 * q + rng.normal(0, 0.5, n)), 0.2, 100)
        cr = np.clip(np.exp(0.35 - 0.2 * l + rng.normal(0, 0.3, n)), 0.2, 8)
        cc = np.clip(1.1 + 0.15 * q + rng.normal(0, 0.3, n), -1, 4)
        pe = np.clip(np.exp(2.9 + 0.25 * g + 0.2 * q - 0.2 * v + rng.normal(0, 0.25, n)), 3, 200)
        pb = np.clip(pe * np.maximum(roe, 0.01), 0.3, 50)
        lr = 23 + 1.5 * s + rng.normal(0, 0.05, n)
        score = (0.28 * _z(roe) + 0.22 * _z(eg) + 0.15 * _z(nm) - 0.25 * _z(np.log(pe)) - 0.12 * _z(de) + 0.08 * _z(rg))
        fwd = rng.normal(0.08, 0.12) + 0.18 * score + rng.normal(0, 0.20, n)   # a market-wide shift plus the company part
        df = pd.DataFrame({"company_id": [f"S{i:04d}" for i in range(n)], "fiscal_year": y, "revenue_growth": rg,
                           "earnings_growth": eg, "gross_margin": gm, "operating_margin": om, "net_margin": nm, "roe": roe,
                           "roa": roa, "debt_to_equity": de, "interest_coverage": ic, "current_ratio": cr, "cash_conversion": cc,
                           "pe": pe, "pb": pb, "log_revenue": lr})
        df.loc[nm < 0, ["pe", "pb"]] = np.nan                                # no P/E for loss-making companies
        for col in ("interest_coverage", "current_ratio", "cash_conversion"):  # occasional gaps, as in real statements
            df.loc[rng.random(n) < 0.04, col] = np.nan
        df["forward_return"] = fwd
        df["outperform"] = (fwd > np.median(fwd)).astype(int)
        rows.append(df)
    return pd.concat(rows, ignore_index=True)[["company_id", "fiscal_year"] + FEATURES + ["forward_return", "outperform"]]
