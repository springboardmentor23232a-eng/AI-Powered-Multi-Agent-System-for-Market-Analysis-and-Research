from datetime import date, timedelta

from fundamental import get_agent
from fundamental_agent.errors import AnalysisError
from historical_analysis import consecutive_years


def research_evidence(prices, financials, financial, quality, sector, media, official, latest_news, now, *, annual_records):
    issues = []

    def issue(kind, source, message):
        issues.append({"kind": kind, "source": source, "message": message})

    price_date = date.fromisoformat(prices["as_of"]) if prices else None
    price_stale = price_date is not None and (now.date() - price_date).days > 7
    if price_date is None:
        issue("Missing", "Technical", "Adjusted closing price history is unavailable.")
    elif price_stale:
        issue("Outdated", "Technical", f"The latest close was {price_date}, more than 7 calendar days ago.")
    if prices and prices["sessions"] < 60:
        issue("Limited", "Technical", "Fewer than 60 trading sessions are available.")

    period = financial["period"]
    financial_age = (now.date() - date.fromisoformat(period)).days if period and not quality["error_count"] else None
    if financial_age is None:
        issue("Missing" if not period else "Limited", "Fundamental", "A usable annual reporting date is unavailable.")
    elif financial_age > 550:
        issue("Outdated", "Fundamental", f"The latest annual period ended {period}, more than 550 days ago.")
    elif financial_age < 0:
        issue("Limited", "Fundamental", f"The reported annual period end {period} is in the future.")
    for finding in quality["issues"]:
        issue("Missing" if finding["category"] == "missing_data" else "Limited", "Fundamental", finding["message"])
    for check in financial["checks"]:
        if check["status"] == "unavailable":
            issue("Missing", "Financial risk", f"{check['name']} could not be calculated for {period}.")
    if not sector:
        issue("Missing", "Sector", "The company profile did not supply a sector.")

    if latest_news is None:
        issue("Missing", "News", "No news has been saved for this stock.")
    elif latest_news < now - timedelta(days=7):
        issue("Outdated", "News", f"The last saved retrieval was {latest_news.date()}, more than 7 days ago.")
    elif not media and not official:
        issue("Missing", "News", "No dated reports or official updates within the last 30 days qualify for review.")
    if latest_news and not official:
        issue("Missing", "News", "No recent official announcements are available as supporting evidence.")

    fundamental = None
    if financial_age is not None and 0 <= financial_age <= 550:
        try:
            fundamental = get_agent().analyze_from_yahoo(financials)["classification"]
        except AnalysisError as exc:
            issue("Limited", "Fundamental", exc.to_dict().get("message") or "The model could not classify the available statements.")
        except (OSError, ValueError, RuntimeError):
            issue("Missing", "Fundamental", "The fundamental model could not produce a classification.")

    technical_return = prices["return_21_pct"] if prices and not price_stale else None
    technical = ("Upward" if technical_return > 0 else "Downward" if technical_return < 0 else "Flat") if technical_return is not None else None
    # Match the news window to the same dates as the technical return.
    window_start = prices["return_21_start"] if technical_return is not None else None
    window_end = price_date if window_start else now.date()
    start_date = date.fromisoformat(window_start) if window_start else (now - timedelta(days=30)).date()
    dated_media = [
        article for article in media if article.published_at
        and start_date <= article.published_at.date() <= window_end
    ]
    counts = {label: sum(article.analysis.get("sentiment") == label for article in dated_media)
              for label in ("positive", "negative", "neutral")}
    total = sum(counts.values())
    news = next((label for label, count in counts.items() if count > total / 2), "Mixed") if total >= 3 else None
    if news is None:
        issue("Limited", "News", "Fewer than three dated, classified media reports qualify for a directional comparison.")

    signals = [
        ("Fundamental", fundamental, {"Strong": 1, "Weak": -1}.get(fundamental)),
        ("Technical", technical, {"Upward": 1, "Downward": -1}.get(technical)),
        ("News", news, {"positive": 1, "negative": -1}.get(news)),
    ]
    comparisons = []
    for index, (left, first, first_direction) in enumerate(signals):
        for right, second, second_direction in signals[index + 1:]:
            comparisons.append({
                "agents": [left, right], "findings": [first, second],
                "status": "insufficient" if first_direction is None or second_direction is None
                else "divergent" if first_direction != second_direction else "aligned",
            })

    if technical == "Upward" and financial_age is not None and 0 <= financial_age <= 550 and len(annual_records) >= 2:
        previous, current = annual_records[-2:]
        previous_margin, current_margin = previous["net_margin"], current["net_margin"]
        if (
            previous_margin is not None and current_margin is not None
            and current_margin < previous_margin
            and consecutive_years(previous["period"], current["period"])
        ):
            comparisons.append({
                "agents": ["Technical", "Fundamental"],
                "findings": [
                    f"21-session price return of {technical_return:+.2f}%",
                    f"Annual net margin fell from {previous_margin:.2f}% ({previous['period']}) "
                    f"to {current_margin:.2f}% ({current['period']})",
                ],
                "status": "divergent",
            })

    return {
        "issues": issues, "comparisons": comparisons, "technical_return_pct": technical_return,
        "news_article_count": total, "news_window_start": start_date.isoformat(),
        "news_window_end": window_end.isoformat(),
        "limitations": [
            "A divergence flags opposing signals. Annual financial health, historical price direction, and headline sentiment measure different things and can legitimately disagree.",
            "The fundamental classifier depends on the available annual figures and its training sample. News sentiment comes from headlines and depends on feed coverage.",
            "Price and financial evidence share Yahoo Finance as a provider. A source outage or delayed update can affect multiple agents.",
            "Historical price behavior and simulated shocks do not establish the likelihood of future outcomes.",
        ],
    }
