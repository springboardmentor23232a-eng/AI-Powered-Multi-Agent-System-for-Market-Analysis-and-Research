"""Rule-based detection of corporate events, with a plain-language note on why each matters to investors."""
import re

EVENTS = {
    "Earnings": (r"\b(earnings|quarterly results|q[1-4]\b|results for the (quarter|year)|eps\b|net (profit|income|loss)|revenue (rose|fell|grew|declined|jumped|beats|misses)|fiscal (year|quarter)|reports results|financial results)", 
                 "Earnings show whether the business is growing and profitable, and results against expectations often move the share price."),
    "Guidance": (r"\b(guidance|outlook|forecast|raises (its )?(profit|revenue|full-year)|lowers (its )?(profit|revenue|full-year)|expects (revenue|profit|sales))",
                 "Guidance is management's own view of coming results, so a change tells investors how the company sees its near future."),
    "Acquisition / merger": (r"\b(acquire[sd]?|acquisition|takeover|merger|merge[sd]?|buyout|agrees to buy|plans to buy|to buy [^.]{0,40}\$|bid for|stake in|divest|divestiture|spin-?off|sells? (its )?unit)",
                 "Deals change the size, debt and risk of a company and usually involve a price paid above or below market value."),
    "Regulatory / legal": (r"\b(sec (probe|investigation|charges|fine|subpoena)|regulator|regulatory|antitrust|lawsuit|sued|sues|probe|investigation|fined|fine of|penalty|settlement|court|ruling|class action|fda|approval|approved by|sebi|rbi\b|compliance|subpoena|ban(ned)?\b)",
                 "Regulatory and legal outcomes can bring fines, restrictions or new permissions that directly affect profits and risk."),
    "Analyst rating": (r"\b(upgrade[sd]?|downgrade[sd]?|price target|initiates coverage|rating (of|to)|overweight|underweight|outperform|underperform|buy rating|sell rating)",
                 "Analyst changes reflect professional expectations and can move the price in the short term, but they are opinions, not facts."),
    "Dividend / buyback": (r"\b(dividend|buyback|share repurchase|repurchase program|stock split|bonus shares)",
                 "Dividends and buybacks return cash to shareholders and signal how confident management is about cash flow."),
    "Leadership": (r"\b(ceo|cfo|chairman|chief executive|chief financial|appoints|appointed|resigns|steps down|succession|board of directors|leadership)",
                 "Leadership changes can signal a shift in strategy or in confidence, and sudden exits raise uncertainty."),
    "Product / partnership": (r"\b(launch(es|ed)?|unveil(s|ed)?|partnership|partners with|collaborat|new product|contract|wins order|order win|agreement with|rollout|expands into)",
                 "New products, contracts and partners show where future revenue may come from."),
    "Restructuring / layoffs": (r"\b(layoffs?|lays off|job cuts|restructuring|cost[- ]cutting|plant closure|shut(s|ting)? down|workforce reduction)",
                 "Restructuring may cut costs over time but signals current pressure and can carry one-off charges."),
    "Financing / capital": (r"\b((public|stock|share|equity|bond|debt|secondary) offering|offering of|raises \$|raises rs|debt|bond|notes due|credit rating|downgrades? (the )?(company|debt)|loan|rights issue|qip\b|ipo\b|convertible)",
                 "Raising or repaying capital affects debt, dilution and the company's ability to fund growth."),
    "Operations / incident": (r"\b(recall|outage|breach|hack|cyber|fire at|strike|supply (chain|disruption)|shortage|accident|halts? production|data leak)",
                 "Operational problems can interrupt sales, add costs and damage trust in the brand."),
}
PRIORITY = ["Acquisition / merger", "Earnings", "Guidance", "Regulatory / legal", "Restructuring / layoffs", "Financing / capital",
            "Operations / incident", "Dividend / buyback", "Leadership", "Analyst rating", "Product / partnership"]
_COMPILED = {k: (re.compile(p, re.I), why) for k, (p, why) in EVENTS.items()}


def detect(text: str) -> list[str]:
    found = [k for k, (rx, _) in _COMPILED.items() if rx.search(text)]
    return sorted(found, key=PRIORITY.index)


def why_it_matters(event: str) -> str:
    return _COMPILED[event][1]
