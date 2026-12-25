import pandas as pd
from app.validation import validate_ohlcv


def test_validation_flags_bad_rows():
    bad = pd.DataFrame({
        "Date": pd.to_datetime(["2024-01-01", "2024-01-02", "2024-01-02", "2024-01-03", "2024-01-04"]),
        "Open": [10, 11, 11, 12, None], "High": [12, 13, 13, 9, 14], "Low": [9, 10, 10, 11, 13],
        "Close": [11, 12, 12, 12, 13], "Volume": [100] * 5,
    })
    clean, rep = validate_ohlcv(bad)
    assert rep["missing_values_dropped"] == 1
    assert rep["duplicate_dates_dropped"] == 1
    assert rep["inconsistent_rows_dropped"] == 1
    assert len(clean) == 2
