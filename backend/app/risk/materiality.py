"""One definition of "material" for the financial-risk list (financial_risk.py) and the "Agents disagree" box (conflicts.py).

Both import from here, so the risk list can never call a margin "falling" while the disagreement box calls profitability
"steady" (or the other way round). A small wobble is reported as "stable (change of x pts)" and is not flagged.
"""

from dataclasses import dataclass

# Margins (net, operating): the latest year against the year before.
MARGIN_MOVE_POINTS = 0.02  # a move of at least 2 percentage points counts ...
MARGIN_MOVE_RELATIVE = 0.10  # ... or a move of at least 10% of the earlier margin; anything smaller is "stable"
MARGIN_DROP_HIGH_POINTS = 0.05  # a fall of 5 points or more is graded high instead of medium
# Revenue: latest year-on-year growth.
REVENUE_DROP_MIN = 0.03  # a decline of at least 3% counts as falling; growth of at least 3% counts as growing
REVENUE_DROP_HIGH = 0.10  # a decline of more than 10% is graded high
# Debt: total debt, latest year against the year before.
DEBT_RISE_MIN = 0.10  # a rise of at least 10% counts as rising debt (low); medium and high are graded in financial_risk.py


@dataclass(frozen=True)
class Move:
    direction: str  # falling | improving | stable
    points: float  # change in percentage points as a fraction (-0.021 = down 2.1 points)
    relative: float | None  # change relative to the earlier value (None when the earlier value is 0)

    @property
    def points_text(self) -> str:
        return f"{self.points * 100:+.1f} pts"


def margin_move(earlier: float, latest: float) -> Move:
    pts = latest - earlier
    rel = pts / abs(earlier) if earlier else None
    material = abs(pts) >= MARGIN_MOVE_POINTS or (rel is not None and abs(rel) >= MARGIN_MOVE_RELATIVE)
    direction = "stable" if not material or pts == 0 else "falling" if pts < 0 else "improving"
    return Move(direction, pts, rel)


def revenue_move(growth: float) -> str:
    """falling | growing | stable for the latest year-on-year revenue growth."""
    return "falling" if growth <= -REVENUE_DROP_MIN else "growing" if growth >= REVENUE_DROP_MIN else "stable"


def debt_rising(rise: float) -> bool:
    return rise >= DEBT_RISE_MIN


def _last_two(years, attr) -> tuple[tuple[str, float], tuple[str, float]] | None:
    vals = [(y.period_end, getattr(y, attr, None)) for y in years if getattr(y, attr, None) is not None]
    return (vals[-2], vals[-1]) if len(vals) >= 2 else None


def profitability_state(years) -> tuple[str, dict[str, Move]]:
    """The single definition of declining profitability: net OR operating margin falling materially.

    Returns ("declining" | "improving" | "steady" | "unavailable", {"net_margin": Move, "operating_margin": Move}).
    "improving" needs a material rise in a margin and no material fall in the other."""
    moves: dict[str, Move] = {}
    for attr in ("net_margin", "operating_margin"):
        two = _last_two(years, attr)
        if two:
            moves[attr] = margin_move(two[0][1], two[1][1])
    if not moves:
        return "unavailable", moves
    dirs = {m.direction for m in moves.values()}
    state = "declining" if "falling" in dirs else "improving" if "improving" in dirs else "steady"
    return state, moves
