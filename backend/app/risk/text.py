"""Small wording helpers."""


def plural(n: int, singular: str, many: str | None = None) -> str:
    """plural(1, 'penalty point') -> '1 penalty point'; plural(2, 'penalty point') -> '2 penalty points'."""
    return f"{n} {singular if n == 1 else (many or singular + 's')}"


def disagreement_text(agents: int, supervisor: int = 0) -> str:
    """The one wording for the disagreement count, used by the executive summary, the risk section, the reliability reason,
    the top risks and the conflicts section: '6 disagreements between agents', plus '+ 1 Supervisor check' when the
    Supervisor's own consistency checks found something (those are counted separately, never added to the agents' count)."""
    text = plural(agents, "disagreement") + " between agents" if agents else "No disagreements between agents"
    if supervisor:
        text += f" + {plural(supervisor, 'Supervisor check')}"
    return text
