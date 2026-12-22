
from bisect import bisect_left
from typing import Any

from services.company_universe_service import get_company_universe

from services.company_profile_service import (
    get_company_profile,
    get_cached_company_profiles,
    are_profiles_compatible,
)


# =====================================================
# CONFIGURATION
# =====================================================

MAX_NEW_PROFILE_LOOKUPS = 100

MINIMUM_PEER_COUNT = 3


# =====================================================
# EXCHANGE DETECTION
# =====================================================

def get_exchange_from_ticker(ticker: str) -> str | None:
    """
    Identify the exchange from a stock ticker.
    """

    if not isinstance(ticker, str):
        return None

    ticker = ticker.strip().upper()

    if ticker.endswith(".NS"):
        return "NSE"

    if ticker.endswith(".BO"):
        return "BSE"

    return None


# =====================================================
# NORMALIZE TICKERS
# =====================================================

def normalize_nse_ticker(symbol: Any) -> str | None:
    """
    Convert an NSE universe symbol into a Yahoo Finance ticker.
    """

    if symbol is None:
        return None

    symbol = str(symbol).strip().upper()

    if not symbol:
        return None

    if symbol.endswith(".NS"):
        return symbol

    return f"{symbol}.NS"


# =====================================================
# BIDIRECTIONAL CANDIDATE ORDERING
# =====================================================

def order_candidate_tickers(
    universe,
    target_ticker: str,
) -> list[str]:
    """
    Order candidate tickers by alternating between symbols
    before and after the target ticker alphabetically.

    This avoids scanning only one side of the universe
    before reaching the lookup limit.
    """

    if universe is None:
        return []

    if not hasattr(universe, "columns"):
        return []

    if "symbol" not in universe.columns:
        return []

    target_ticker = str(target_ticker).strip().upper()

    symbols = (
        universe["symbol"]
        .dropna()
        .astype(str)
        .str.strip()
        .str.upper()
    )

    symbols = sorted({
        symbol
        for symbol in symbols
        if symbol
    })

    candidates = []

    for symbol in symbols:

        candidate = normalize_nse_ticker(symbol)

        if candidate is None:
            continue

        if candidate == target_ticker:
            continue

        candidates.append(candidate)

    candidates = sorted(set(candidates))

    if not candidates:
        return []

    insertion_index = bisect_left(
        candidates,
        target_ticker,
    )

    left_index = insertion_index - 1
    right_index = insertion_index

    ordered_candidates = []

    while (
        left_index >= 0
        or right_index < len(candidates)
    ):

        if right_index < len(candidates):

            ordered_candidates.append(
                candidates[right_index]
            )

            right_index += 1

        if left_index >= 0:

            ordered_candidates.append(
                candidates[left_index]
            )

            left_index -= 1

    return ordered_candidates


# =====================================================
# STANDARD UNAVAILABLE RESPONSE
# =====================================================

def build_unavailable_response(
    ticker: str,
    exchange: str | None,
    message: str,
    target_profile: dict | None = None,
) -> dict[str, Any]:
    """
    Build a consistent unavailable response.
    """

    target_profile = target_profile or {}

    return {
        "available": False,
        "ticker": ticker,
        "target_profile": target_profile or None,
        "industry": target_profile.get("industry"),
        "sector": target_profile.get("sector"),
        "exchange": target_profile.get("exchange") or exchange,
        "currency": target_profile.get("currency"),
        "new_profiles_checked": 0,
        "cached_profiles_available": 0,
        "peer_count": 0,
        "peers": [],
        "message": message,
    }


# =====================================================
# INDEX CACHED PROFILES
# =====================================================

def index_cached_profiles(
    cached_profiles: list,
    candidate_set: set[str],
) -> dict[str, dict]:
    """
    Index valid cached profiles by ticker.

    Only profiles belonging to the current NSE candidate
    universe are included.

    This avoids repeated linear scans during peer discovery.
    """

    profiles_by_ticker = {}

    if not isinstance(cached_profiles, list):
        return profiles_by_ticker

    for profile in cached_profiles:

        if not isinstance(profile, dict):
            continue

        candidate_ticker = str(
            profile.get("ticker", "")
        ).strip().upper()

        if not candidate_ticker:
            continue

        if candidate_ticker not in candidate_set:
            continue

        profiles_by_ticker[candidate_ticker] = profile

    return profiles_by_ticker


# =====================================================
# DISCOVER COMPATIBLE PEERS
# =====================================================

def discover_peer_candidates(
    ticker: str,
    max_new_lookups: int = MAX_NEW_PROFILE_LOOKUPS,
) -> dict[str, Any]:
    """
    Discover peer companies dynamically using:

    1. The NSE company universe.
    2. Yahoo Finance company profiles.
    3. Exact exchange matching.
    4. Exact sector matching.
    5. Exact industry matching.
    6. Exact currency matching.

    Previously cached profiles are reused to reduce
    unnecessary Yahoo Finance requests.

    No manually maintained peer ticker lists are used.
    """

    # -------------------------------------------------
    # Validate input
    # -------------------------------------------------

    if not isinstance(ticker, str) or not ticker.strip():

        raise ValueError(
            "A valid stock ticker must be provided."
        )

    ticker = ticker.strip().upper()

    if (
        isinstance(max_new_lookups, bool)
        or not isinstance(max_new_lookups, int)
        or max_new_lookups < 0
    ):

        raise ValueError(
            "max_new_lookups must be a non-negative integer."
        )

    # -------------------------------------------------
    # Check supported exchange
    # -------------------------------------------------

    exchange = get_exchange_from_ticker(ticker)

    if exchange != "NSE":

        return build_unavailable_response(
            ticker=ticker,
            exchange=exchange,
            message=(
                "Dynamic peer discovery currently "
                "supports NSE-listed companies only."
            ),
        )

    # -------------------------------------------------
    # Fetch target company profile
    # -------------------------------------------------

    try:

        target_profile = get_company_profile(ticker)

    except Exception as error:

        return build_unavailable_response(
            ticker=ticker,
            exchange=exchange,
            message=(
                "Unable to retrieve the target company profile: "
                f"{error}"
            ),
        )

    if not target_profile:

        return build_unavailable_response(
            ticker=ticker,
            exchange=exchange,
            message="Target company profile is unavailable.",
        )

    # -------------------------------------------------
    # Load NSE company universe
    # -------------------------------------------------

    try:

        universe = get_company_universe("NSE")

    except Exception as error:

        return build_unavailable_response(
            ticker=ticker,
            exchange=exchange,
            target_profile=target_profile,
            message=(
                "Unable to load the NSE company universe: "
                f"{error}"
            ),
        )

    if (
        universe is None
        or not hasattr(universe, "empty")
        or universe.empty
    ):

        return build_unavailable_response(
            ticker=ticker,
            exchange=exchange,
            target_profile=target_profile,
            message="The NSE company universe is empty.",
        )

    # -------------------------------------------------
    # Order candidates bidirectionally
    # -------------------------------------------------

    candidate_tickers = order_candidate_tickers(
        universe,
        ticker,
    )

    if not candidate_tickers:

        return build_unavailable_response(
            ticker=ticker,
            exchange=exchange,
            target_profile=target_profile,
            message=(
                "No candidate companies were found "
                "in the NSE universe."
            ),
        )

    candidate_set = set(candidate_tickers)

    # -------------------------------------------------
    # Load cached profiles
    # -------------------------------------------------

    try:

        cached_profiles = get_cached_company_profiles()

    except Exception as error:

        print(
            f"Cached company profile retrieval failed: {error}"
        )

        cached_profiles = []

    # -------------------------------------------------
    # Index cached profiles by ticker
    # -------------------------------------------------

    cached_profiles_by_ticker = index_cached_profiles(
        cached_profiles,
        candidate_set,
    )

    cached_profiles_available = len(
        cached_profiles_by_ticker
    )

    discovered_peers = {}

    # -------------------------------------------------
    # Reuse compatible cached profiles
    # -------------------------------------------------

    for candidate_ticker, profile in (
        cached_profiles_by_ticker.items()
    ):

        try:

            compatible = are_profiles_compatible(
                target_profile,
                profile,
            )

        except Exception:

            compatible = False

        if compatible:

            discovered_peers[candidate_ticker] = profile

    # -------------------------------------------------
    # Fetch new company profiles
    # -------------------------------------------------

    new_profiles_checked = 0

    for candidate_ticker in candidate_tickers:

        # Respect the new lookup limit.
        if new_profiles_checked >= max_new_lookups:
            break

        # Already discovered as a compatible cached peer.
        if candidate_ticker in discovered_peers:
            continue

        # Do not fetch cached but incompatible profiles again.
        if candidate_ticker in cached_profiles_by_ticker:
            continue

        new_profiles_checked += 1

        try:

            candidate_profile = get_company_profile(
                candidate_ticker
            )

        except Exception as error:

            print(
                f"Peer profile retrieval failed for "
                f"{candidate_ticker}: {error}"
            )

            continue

        if not isinstance(candidate_profile, dict):
            continue

        try:

            compatible = are_profiles_compatible(
                target_profile,
                candidate_profile,
            )

        except Exception:

            compatible = False

        if not compatible:
            continue

        discovered_peers[candidate_ticker] = (
            candidate_profile
        )

    # -------------------------------------------------
    # Sort peers by market capitalization
    # -------------------------------------------------

    peers = list(discovered_peers.values())

    peers.sort(
        key=lambda profile: (
            profile.get("market_cap")
            if isinstance(
                profile.get("market_cap"),
                (int, float),
            )
            and profile.get("market_cap") >= 0
            else 0
        ),
        reverse=True,
    )

    # -------------------------------------------------
    # Final availability
    # -------------------------------------------------

    peer_count = len(peers)

    available = (
        peer_count >= MINIMUM_PEER_COUNT
    )

    if available:

        message = (
            f"Successfully discovered {peer_count} "
            "compatible peer companies."
        )

    else:

        message = (
            f"Only {peer_count} compatible peer companies "
            f"were found. At least {MINIMUM_PEER_COUNT} "
            "are required."
        )

    # -------------------------------------------------
    # Return discovery results
    # -------------------------------------------------

    return {
        "available": available,
        "ticker": ticker,
        "target_profile": target_profile,
        "industry": target_profile.get("industry"),
        "sector": target_profile.get("sector"),
        "exchange": target_profile.get("exchange"),
        "currency": target_profile.get("currency"),
        "new_profiles_checked": new_profiles_checked,
        "cached_profiles_available": cached_profiles_available,
        "peer_count": peer_count,
        "peers": peers,
        "message": message,
    }
