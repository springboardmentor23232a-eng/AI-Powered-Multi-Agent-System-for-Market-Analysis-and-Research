
import io
import time
import threading

import pandas as pd
import requests


# =====================================================
# CONFIGURATION
# =====================================================

NSE_URL = (
    "https://archives.nseindia.com/content/equities/EQUITY_L.csv"
)

NASDAQ_URL = (
    "https://www.nasdaqtrader.com/dynamic/SymDir/nasdaqlisted.txt"
)

CACHE_DURATION = 24 * 60 * 60

REQUEST_TIMEOUT = 30

HEADERS = {
    "User-Agent": "Mozilla/5.0"
}

EXPECTED_COLUMNS = [
    "symbol",
    "company_name",
    "exchange",
]


# =====================================================
# IN-MEMORY CACHE
# =====================================================

_CACHE = {}
_CACHE_TIMESTAMPS = {}

_CACHE_LOCK = threading.Lock()


# =====================================================
# DOWNLOAD CSV
# =====================================================

def download_csv(url: str) -> str:
    """
    Download a CSV or pipe-delimited listing file.
    """

    response = requests.get(
        url,
        headers=HEADERS,
        timeout=REQUEST_TIMEOUT,
    )

    response.raise_for_status()

    if not response.text.strip():
        raise ValueError(
            f"Downloaded file is empty: {url}"
        )

    return response.text


# =====================================================
# STANDARDIZE COMPANY DATA
# =====================================================

def standardize_company_dataframe(
    dataframe: pd.DataFrame,
    exchange: str,
) -> pd.DataFrame:
    """
    Standardize the company universe structure.
    """

    dataframe = dataframe.copy()

    dataframe["symbol"] = (
        dataframe["symbol"]
        .astype("string")
        .str.strip()
        .str.upper()
    )

    dataframe["company_name"] = (
        dataframe["company_name"]
        .astype("string")
        .str.strip()
    )

    dataframe["exchange"] = exchange

    dataframe = dataframe.dropna(
        subset=["symbol", "company_name"]
    )

    dataframe = dataframe[
        (dataframe["symbol"] != "")
        & (dataframe["company_name"] != "")
    ]

    return (
        dataframe[EXPECTED_COLUMNS]
        .drop_duplicates(subset=["symbol"])
        .sort_values("symbol")
        .reset_index(drop=True)
    )


# =====================================================
# NSE COMPANY UNIVERSE
# =====================================================

def get_nse_companies() -> pd.DataFrame:
    """
    Retrieve NSE-listed equity companies.

    Source:
    NSE official equity listing CSV.
    """

    content = download_csv(NSE_URL)

    dataframe = pd.read_csv(
        io.StringIO(content)
    )

    # Fix whitespace in NSE column headers.
    dataframe.columns = (
        dataframe.columns
        .astype(str)
        .str.strip()
        .str.upper()
    )

    required_columns = {
        "SYMBOL",
        "NAME OF COMPANY",
        "SERIES",
    }

    missing_columns = (
        required_columns - set(dataframe.columns)
    )

    if missing_columns:
        raise ValueError(
            "NSE listing is missing required columns: "
            f"{sorted(missing_columns)}"
        )

    # Keep ordinary equity listings only.
    dataframe["SERIES"] = (
        dataframe["SERIES"]
        .astype("string")
        .str.strip()
        .str.upper()
    )

    dataframe = dataframe[
        dataframe["SERIES"] == "EQ"
    ].copy()

    dataframe["symbol"] = (
        dataframe["SYMBOL"]
        .astype("string")
        .str.strip()
        .str.upper()
        + ".NS"
    )

    dataframe["company_name"] = (
        dataframe["NAME OF COMPANY"]
        .astype("string")
        .str.strip()
    )

    dataframe["exchange"] = "NSE"

    result = standardize_company_dataframe(
        dataframe,
        "NSE",
    )

    if result.empty:
        raise ValueError(
            "NSE listing returned no valid equity companies."
        )

    return result


# =====================================================
# NASDAQ COMPANY UNIVERSE
# =====================================================

def get_nasdaq_companies() -> pd.DataFrame:
    """
    Retrieve NASDAQ-listed companies.

    Excludes:
    - Test securities
    - ETFs
    - Symbols containing special characters
    """

    content = download_csv(NASDAQ_URL)

    dataframe = pd.read_csv(
        io.StringIO(content),
        sep="|",
        dtype=str,
    )

    # Normalize source column headers.
    dataframe.columns = (
        dataframe.columns
        .astype(str)
        .str.strip()
    )

    required_columns = {
        "Symbol",
        "Security Name",
        "Test Issue",
        "ETF",
    }

    missing_columns = (
        required_columns - set(dataframe.columns)
    )

    if missing_columns:
        raise ValueError(
            "NASDAQ listing is missing required columns: "
            f"{sorted(missing_columns)}"
        )

    # Normalize source values.
    for column in required_columns:
        dataframe[column] = (
            dataframe[column]
            .astype("string")
            .str.strip()
        )

    # Keep active, non-test, non-ETF securities.
    dataframe = dataframe[
        (dataframe["Test Issue"] == "N")
        & (dataframe["ETF"] == "N")
    ].copy()

    # Exclude special symbol formats.
    dataframe = dataframe[
        ~dataframe["Symbol"].str.contains(
            r"\$|\^",
            regex=True,
            na=False,
        )
    ]

    dataframe["symbol"] = (
        dataframe["Symbol"]
        .astype("string")
        .str.strip()
        .str.upper()
    )

    dataframe["company_name"] = (
        dataframe["Security Name"]
        .astype("string")
        .str.strip()
    )

    dataframe["exchange"] = "NASDAQ"

    result = standardize_company_dataframe(
        dataframe,
        "NASDAQ",
    )

    if result.empty:
        raise ValueError(
            "NASDAQ listing returned no valid companies."
        )

    return result


# =====================================================
# CACHED COMPANY UNIVERSE
# =====================================================

def get_company_universe(
    exchange: str,
    force_refresh: bool = False,
) -> pd.DataFrame:
    """
    Return the company universe for an exchange.

    Results are cached in memory for 24 hours.
    """

    if not isinstance(exchange, str) or not exchange.strip():
        raise ValueError(
            "Exchange must be a non-empty string."
        )

    exchange = exchange.strip().upper()

    supported_exchanges = {
        "NSE",
        "NASDAQ",
    }

    if exchange not in supported_exchanges:
        raise ValueError(
            f"Unsupported exchange: {exchange}. "
            f"Supported exchanges: {sorted(supported_exchanges)}"
        )

    current_time = time.time()

    with _CACHE_LOCK:

        cache_exists = exchange in _CACHE

        cache_valid = (
            cache_exists
            and current_time
            - _CACHE_TIMESTAMPS.get(exchange, 0)
            < CACHE_DURATION
        )

        if cache_valid and not force_refresh:
            return _CACHE[exchange].copy()

        if exchange == "NSE":
            dataframe = get_nse_companies()

        else:
            dataframe = get_nasdaq_companies()

        if dataframe.empty:
            raise ValueError(
                f"No companies found for {exchange}."
            )

        # Update cache only after successful retrieval.
        _CACHE[exchange] = dataframe.copy()

        _CACHE_TIMESTAMPS[exchange] = time.time()

        return dataframe.copy()
