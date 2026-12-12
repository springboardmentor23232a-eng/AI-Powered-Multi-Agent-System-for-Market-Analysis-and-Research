
# --------------------------------------------------
# OFFICIAL COMPANY DOMAIN CONFIGURATION
# --------------------------------------------------

COMPANY_OFFICIAL_DOMAINS = {

    # Indian IT companies

    "TCS": [
        "tcs.com"
    ],

    "INFY": [
        "infosys.com"
    ],

    "WIPRO": [
        "wipro.com"
    ],

    "HCLTECH": [
        "hcltech.com"
    ],

    # Indian companies

    "RELIANCE": [
        "ril.com",
        "jio.com"
    ],

    "HDFCBANK": [
        "hdfcbank.com"
    ],

    "ICICIBANK": [
        "icicibank.com"
    ],

    "SBIN": [
        "sbi.co.in"
    ],

    "ITC": [
        "itcportal.com"
    ],

    # US technology companies

    "AAPL": [
        "apple.com"
    ],

    "MSFT": [
        "microsoft.com"
    ],

    "GOOGL": [
        "abc.xyz",
        "google.com"
    ],

    "NVDA": [
        "nvidia.com"
    ],

    "AMZN": [
        "aboutamazon.com",
        "amazon.com"
    ]

}


# --------------------------------------------------
# GET OFFICIAL DOMAINS FOR A COMPANY
# --------------------------------------------------

def get_official_company_domains(ticker: str) -> list[str]:

    if not isinstance(ticker, str):
        return []

    normalized_ticker = (
        ticker.strip()
        .upper()
        .replace(".NS", "")
        .replace(".BO", "")
    )

    return COMPANY_OFFICIAL_DOMAINS.get(
        normalized_ticker,
        []
    )


# --------------------------------------------------
# REGISTER OR UPDATE COMPANY DOMAINS
# --------------------------------------------------

def register_company_domains(
    ticker: str,
    domains: list[str]
) -> None:

    if not isinstance(ticker, str) or not ticker.strip():
        raise ValueError("Ticker cannot be empty.")

    if not isinstance(domains, list):
        raise TypeError("Domains must be provided as a list.")

    normalized_domains = []

    for domain in domains:

        if not isinstance(domain, str) or not domain.strip():
            raise ValueError("Every domain must be a non-empty string.")

        normalized_domains.append(domain.strip().lower())

    normalized_ticker = (
        ticker.strip()
        .upper()
        .replace(".NS", "")
        .replace(".BO", "")
    )

    COMPANY_OFFICIAL_DOMAINS[normalized_ticker] = (
        normalized_domains
    )
