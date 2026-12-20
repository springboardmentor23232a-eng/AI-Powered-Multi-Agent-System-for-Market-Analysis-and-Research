"""Chart pattern analysis (architecture diagram, Technical agent): support / resistance, breakouts, swing structure,
double tops / bottoms and 52-week proximity.

Everything here describes HISTORICAL price shape with fixed, documented rules. A pattern is a description of what prices
did, never a prediction that they will do it again. Needs at least MIN_BARS daily bars."""
MIN_BARS = 60
PIVOT_WINDOW = 5          # a swing high/low is the extreme of the 5 bars either side
CLUSTER_TOL = 0.015       # swing levels within 1.5% of each other count as one support/resistance level
DOUBLE_TOL = 0.03         # the two tops (or bottoms) of a double pattern are within 3%
DOUBLE_DEPTH = 0.05       # the valley between double tops is at least 5% below them (peak between double bottoms 5% above)
BREAKOUT_DAYS = 20


def pivots(values: list[float], kind: str, w: int = PIVOT_WINDOW) -> list[tuple[int, float]]:
    """Swing highs (kind='high') or lows (kind='low') as (index, value). The last `w` bars cannot be confirmed yet."""
    out: list[tuple[int, float]] = []
    pick = max if kind == "high" else min
    for i in range(w, len(values) - w):
        if values[i] == pick(values[i - w:i + w + 1]) and (not out or i - out[-1][0] >= w):
            out.append((i, values[i]))
    return out


def _levels(points: list[float]) -> list[tuple[float, int]]:
    """Merge nearby swing prices into (level, touches); a level needs at least two touches."""
    groups: list[list[float]] = []
    for p in sorted(points):
        if groups and p <= groups[-1][-1] * (1 + CLUSTER_TOL) and p <= (sum(groups[-1]) / len(groups[-1])) * (1 + CLUSTER_TOL):
            groups[-1].append(p)
        else:
            groups.append([p])
    return [(sum(g) / len(g), len(g)) for g in groups if len(g) >= 2]


def detect_patterns(dates: list[str], highs: list[float], lows: list[float], closes: list[float]) -> tuple[list[dict], list[dict]]:
    """Returns (patterns, levels). pattern = {code, bias, text}; level = {kind: support|resistance, price, touches}."""
    n = len(closes)
    patterns: list[dict] = []
    levels: list[dict] = []
    if n < MIN_BARS or not (len(highs) == len(lows) == n):
        return patterns, levels
    price = closes[-1]
    ph, pl = pivots(highs, "high"), pivots(lows, "low")

    def add(code, bias, text):
        patterns.append({"code": code, "bias": bias, "text": text})

    # support / resistance from clustered swing points
    lv = _levels([p for _, p in ph] + [p for _, p in pl])
    below = [(p, t) for p, t in lv if p < price * 0.995]
    above = [(p, t) for p, t in lv if p > price * 1.005]
    if below:
        p, t = max(below)
        levels.append({"kind": "support", "price": round(p, 2), "touches": t})
        add("support", "neutral", f"Nearest support is near {p:.2f} ({t} swing touches), {(price / p - 1) * 100:.1f}% below the latest close.")
    if above:
        p, t = min(above)
        levels.append({"kind": "resistance", "price": round(p, 2), "touches": t})
        add("resistance", "neutral", f"Nearest resistance is near {p:.2f} ({t} swing touches), {(p / price - 1) * 100:.1f}% above the latest close.")

    # breakout / breakdown against the previous 20 sessions (checked for the last 3 sessions)
    for k in range(1, 4):
        i = n - k
        if i - BREAKOUT_DAYS < 0:
            break
        prev = closes[i - BREAKOUT_DAYS:i]
        when = "on the latest session" if k == 1 else f"{k - 1} session(s) ago"
        if closes[i] > max(prev):
            add("breakout_20d", "bullish", f"Close broke above its {BREAKOUT_DAYS}-day high ({max(prev):.2f}) {when}.")
            break
        if closes[i] < min(prev):
            add("breakdown_20d", "bearish", f"Close broke below its {BREAKOUT_DAYS}-day low ({min(prev):.2f}) {when}.")
            break

    # 52-week range proximity
    yr = closes[-252:]
    if len(yr) >= 200:
        hi, lo = max(yr), min(yr)
        if price >= hi * 0.98:
            add("near_52w_high", "neutral", f"Price is within 2% of its 52-week high ({hi:.2f}).")
        elif price <= lo * 1.02:
            add("near_52w_low", "neutral", f"Price is within 2% of its 52-week low ({lo:.2f}).")

    # swing structure: three rising / falling highs and lows
    if len(ph) >= 3 and len(pl) >= 3:
        h3, l3 = [v for _, v in ph[-3:]], [v for _, v in pl[-3:]]
        if h3[0] < h3[1] < h3[2] and l3[0] < l3[1] < l3[2]:
            add("higher_highs_lows", "bullish", "The last three swing highs and swing lows are each higher than the one before (rising structure).")
        elif h3[0] > h3[1] > h3[2] and l3[0] > l3[1] > l3[2]:
            add("lower_highs_lows", "bearish", "The last three swing highs and swing lows are each lower than the one before (falling structure).")

    # double top / double bottom from the two most recent swing highs (lows)
    if len(ph) >= 2:
        (i1, a), (i2, b) = ph[-2], ph[-1]
        valley = min(lows[i1:i2 + 1])
        if abs(a - b) / max(a, b) <= DOUBLE_TOL and i2 - i1 >= 10 and valley <= min(a, b) * (1 - DOUBLE_DEPTH) and price < min(a, b):
            add("double_top", "bearish", f"Double top: two swing highs near {(a + b) / 2:.2f} ({dates[i1]} and {dates[i2]}) with a dip to {valley:.2f} between them.")
    if len(pl) >= 2:
        (i1, a), (i2, b) = pl[-2], pl[-1]
        peak = max(highs[i1:i2 + 1])
        if abs(a - b) / max(a, b) <= DOUBLE_TOL and i2 - i1 >= 10 and peak >= max(a, b) * (1 + DOUBLE_DEPTH) and price > max(a, b):
            add("double_bottom", "bullish", f"Double bottom: two swing lows near {(a + b) / 2:.2f} ({dates[i1]} and {dates[i2]}) with a rise to {peak:.2f} between them.")
    return patterns, levels
