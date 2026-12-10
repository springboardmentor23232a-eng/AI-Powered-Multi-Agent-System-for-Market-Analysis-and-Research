"""Flag reports that disagree with each other. Pure functions over analysed items."""

from itertools import combinations

from app.news.events import EVENT_LABELS
from app.news.relevance import names_stock
from app.news.summary import link_for
from app.news.types import AnalyzedNewsItem, KeyFigures, NewsConflict

CONFLICT_WINDOW_DAYS = 7
FIGURE_EVENTS = {"earnings", "acquisition", "deal_partnership"}


def _close(a: AnalyzedNewsItem, b: AnalyzedNewsItem) -> bool:
    """Within the window. Items with no publication date are never compared (no guessing)."""
    if not (a.published_at and b.published_at):
        return False
    return abs((a.published_at - b.published_at).total_seconds()) <= CONFLICT_WINDOW_DAYS * 86400


def _disjoint(a: list[float], b: list[float]) -> bool:
    """Both sides quote figures of this kind and none of them match (within 1%)."""
    return bool(a) and bool(b) and not any(abs(x - y) <= 0.01 * max(abs(x), abs(y), 1e-9) for x in a for y in b)


def _values(figs: KeyFigures, kind: str) -> list[float]:
    return [f.value for f in getattr(figs, kind) if f.value is not None]


def detect_conflicts(
    items: list[AnalyzedNewsItem], ticker: str | None = None, company_name: str | None = None
) -> list[NewsConflict]:
    """Conflicts between reports about the stock. If ticker/company are given, only items whose headline
    names the stock are compared, so two stories about different companies are never called a conflict."""
    if ticker:
        items = [i for i in items if names_stock(i.title, ticker, company_name)]
    conflicts: list[NewsConflict] = []
    seen: set[tuple] = set()

    def add(kind, event, a, b, description):
        key = (kind, event, frozenset((a.id, b.id)))
        if key not in seen:
            seen.add(key)
            conflicts.append(NewsConflict(kind=kind, event=event, item_ids=[a.id, b.id],
                                          items=[link_for(a), link_for(b)], description=description))

    for a, b in combinations(items, 2):
        if not _close(a, b):
            continue
        for event in (e for e in a.events if e in b.events):
            label = EVENT_LABELS[event].lower()
            if {a.sentiment.label, b.sentiment.label} == {"positive", "negative"}:
                pos, neg = (a, b) if a.sentiment.label == "positive" else (b, a)
                add("opposite_sentiment", event, a, b,
                    f"Reports on {label} within {CONFLICT_WINDOW_DAYS} days read differently: "
                    f"\"{pos.title}\" ({pos.publisher or 'unknown'}, positive) vs "
                    f"\"{neg.title}\" ({neg.publisher or 'unknown'}, negative).")
            if event in FIGURE_EVENTS:
                for kind, name in (("money", "amounts"), ("percentages", "percentages"), ("eps", "EPS figures")):
                    if _disjoint(_values(a.figures, kind), _values(b.figures, kind)):
                        add("different_figures", event, a, b,
                            f"Reports on {label} quote different {name}: "
                            f"\"{a.title}\" ({a.publisher or 'unknown'}) vs \"{b.title}\" ({b.publisher or 'unknown'}). "
                            "They may describe different events, or one may be wrong.")
                        break
    return conflicts
