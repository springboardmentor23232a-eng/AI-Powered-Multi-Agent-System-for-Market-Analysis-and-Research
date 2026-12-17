"""Small wording helpers."""


def plural(n: int, singular: str, many: str | None = None) -> str:
    """plural(1, 'penalty point') -> '1 penalty point'; plural(2, 'penalty point') -> '2 penalty points'."""
    return f"{n} {singular if n == 1 else (many or singular + 's')}"
