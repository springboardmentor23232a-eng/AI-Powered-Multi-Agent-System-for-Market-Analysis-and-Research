import pandas as pd

PRICE_COLS = ["Open", "High", "Low", "Close"]


def validate_ohlcv(df: pd.DataFrame):
    """Clean OHLCV data and return (clean_df, report).

    Checks: missing values, duplicate dates, inconsistent prices/volume.
    """
    report = {
        "rows_received": int(len(df)),
        "missing_values_dropped": 0,
        "duplicate_dates_dropped": 0,
        "inconsistent_rows_dropped": 0,
        "zero_volume_days": 0,
        "rows_returned": 0,
        "warnings": [],
    }
    if df.empty:
        report["warnings"].append("No rows received.")
        return df, report

    df = df.copy()

    # 1) Missing values
    missing = df[PRICE_COLS + ["Volume"]].isna().any(axis=1)
    report["missing_values_dropped"] = int(missing.sum())
    df = df[~missing]

    # 2) Duplicate dates (keep the latest row)
    dup = df.duplicated(subset="Date", keep="last")
    report["duplicate_dates_dropped"] = int(dup.sum())
    df = df[~dup]

    # 3) Inconsistent data
    top = df[["Open", "Close"]].max(axis=1)
    bottom = df[["Open", "Close"]].min(axis=1)
    bad = (
        (df[PRICE_COLS] <= 0).any(axis=1)
        | (df["Volume"] < 0)
        | (df["High"] < df["Low"])
        | (df["High"] < top)
        | (df["Low"] > bottom)
    )
    report["inconsistent_rows_dropped"] = int(bad.sum())
    df = df[~bad]

    df = df.sort_values("Date").reset_index(drop=True)

    report["zero_volume_days"] = int((df["Volume"] == 0).sum())

    if report["missing_values_dropped"]:
        report["warnings"].append(f"{report['missing_values_dropped']} row(s) with missing values were removed.")
    if report["duplicate_dates_dropped"]:
        report["warnings"].append(f"{report['duplicate_dates_dropped']} duplicate date(s) were removed.")
    if report["inconsistent_rows_dropped"]:
        report["warnings"].append(f"{report['inconsistent_rows_dropped']} inconsistent row(s) (e.g. High < Low) were removed.")
    if len(df) < 20:
        report["warnings"].append("Fewer than 20 rows: indicators in later milestones may be unreliable.")
    if report["zero_volume_days"] > 0:
        report["warnings"].append(f"{report['zero_volume_days']} day(s) have zero volume.")

    report["rows_returned"] = int(len(df))
    return df, report
