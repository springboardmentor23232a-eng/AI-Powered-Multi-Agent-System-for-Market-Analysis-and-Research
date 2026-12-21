"""Step 1 of the Supervisor: understand the user's research request (rule based, no guessing beyond what the text says)."""
import re

AGENTS = ("Fundamental", "Technical", "News", "Risk")
KEYWORDS = {
    "Fundamental": r"fundamental|financial|financials|earnings|revenue|profit|balance sheet|valuation|p/?e\b|roe\b|debt|margin|income statement|cash flow",
    "Technical": r"technical|chart|trend|rsi\b|macd|moving average|sma\b|ema\b|momentum|support|resistance|bollinger|indicator",
    "News": r"news|sentiment|headline|announcement|press release|filing|8-?k|acquisition|rumou?r",
    "Risk": r"risk|volatil|drawdown|downside|scenario|reliab|uncertain|conflict|stress|var\b",
}
FULL = r"full|complete|comprehensive|everything|overall|due diligence|research report|report on|should i (buy|invest|sell)|worth (buying|investing)|analy[sz]e|research|overview|deep dive"
STOP = set("""A I AN THE AND OR FOR OF TO IN ON IS IT ME MY DO DOES NSE BSE NYSE NASDAQ US USA AI PE EPS ROE RSI MACD SMA EMA ETF IPO CEO CFO SEC FULL RISK NEWS BUY SELL HOLD STOCK STOCKS SHARE
SHARES PLEASE ANALYSE ANALYZE ANALYSIS REPORT CAN YOU GIVE TELL ABOUT WITH WHAT HOW ARE WILL ALL ALSO NOT ONLY THIS THAT FROM LAST NEXT YEAR YEARS MONTH MONTHS TECHNICAL FUNDAMENTAL SENTIMENT
VAR USD INR EUR GBP PLUS THEN AFTER BEFORE OVER UNDER INTO WITHOUT SHOULD COULD WOULD WANT NEED RUN CHECK SHOW GET MAKE LOOK AT BY IF BE AS WE""".split())
PERIODS = [(r"\b(5|five)\s*(years?|yrs?)\b", "5Y"), (r"\b(1|one|12)\s*(years?|yrs?|months?)\b|\bannual\b|\bpast year\b|\blast year\b", "1Y"), (r"\b(6|six)\s*months?\b|\bhalf[- ]year\b", "6M"),
           (r"\b(3|three)\s*months?\b|\bquarter\b", "3M"), (r"\b(1|one)\s*month\b|\bmonthly\b|\bpast month\b", "1M")]


def understand(request: str, ticker: str | None = None, market: str | None = None, default_market: str = "NASDAQ") -> dict:
    text = (request or "").strip()
    low = text.lower()
    notes = []
    t, m = (ticker or "").strip().upper() or None, market
    if t is None:
        cand = re.search(r"\$([A-Za-z][A-Za-z0-9&\-]{0,14}(?:\.(?:NS|BO))?)", text) or re.search(r"\b([A-Z][A-Z0-9&\-]{0,14}\.(?:NS|BO))\b", text)
        if cand:
            t = cand.group(1).upper()
        else:
            for w in re.findall(r"\b[A-Z][A-Z0-9&\-]{1,14}\b", text):
                if w not in STOP:
                    t = w
                    break
        if t is None and re.fullmatch(r"[A-Za-z][A-Za-z0-9&\-\.]{0,14}", text):
            t = text.upper()
    if t is None:
        raise ValueError("I could not find a ticker symbol in the request. Add one, for example “Full research on AAPL” or “RELIANCE news and risk”, or fill in the ticker box.")
    if t.endswith(".NS"):
        t, m = t[:-3], m or "NSE"
    elif t.endswith(".BO"):
        t, m = t[:-3], m or "BSE"
    if not m:
        m = "NSE" if re.search(r"\bnse\b|nifty|india", low) else "BSE" if re.search(r"\bbse\b|sensex", low) else "NYSE" if re.search(r"\bnyse\b", low) else "NASDAQ" if re.search(r"\bnasdaq\b", low) else default_market
        if m == default_market and not re.search(r"\b(nse|bse|nyse|nasdaq)\b|nifty|sensex|india", low):
            notes.append(f"No market was named, so {default_market} was assumed.")
    period = next((p for rx, p in PERIODS if re.search(rx, low)), "1Y")
    asked = [a for a, rx in KEYWORDS.items() if re.search(rx, low)]
    explicit_full = bool(re.search(FULL, low))
    if not asked or (explicit_full and len(asked) < 2 and not re.search(r"\bonly\b|\bjust\b", low)):
        requested, why = list(AGENTS), "a full research report"
        if asked and explicit_full:
            why = "a full research report (the request asks broadly, so all analyses are included)"
    else:
        requested, why = [a for a in AGENTS if a in asked], "only the analyses named in the request"
    interp = f"Research {t} on {m} with {', '.join(requested)} analysis ({why}); price period {period}."
    return {"request": text, "ticker": t, "market": m, "period": period, "requested": requested, "interpretation": interp, "notes": notes}
