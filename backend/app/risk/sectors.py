"""Rule-based sector risk knowledge. Keys are canonical sector names; names from Yahoo Finance and from the GICS dataset map onto them."""
ALIASES = {
    "technology": "Technology", "information technology": "Technology", "financial services": "Financials", "financials": "Financials",
    "healthcare": "Health care", "health care": "Health care", "consumer cyclical": "Consumer discretionary", "consumer discretionary": "Consumer discretionary",
    "consumer defensive": "Consumer staples", "consumer staples": "Consumer staples", "energy": "Energy", "utilities": "Utilities",
    "real estate": "Real estate", "basic materials": "Materials", "materials": "Materials", "industrials": "Industrials",
    "communication services": "Communication", "telecommunications services": "Communication", "telecommunication services": "Communication",
}
RISKS = {
    "Technology": [("Rapid disruption", "Products can become obsolete quickly, and market leaders change often."), ("Valuation sensitivity", "High growth expectations make shares fall hard when growth slows or interest rates rise."), ("Regulation and trade", "Antitrust, data-privacy and export-control rules can limit products and markets.")],
    "Financials": [("Interest rates and credit losses", "Margins and loan quality depend on rates and on the economic cycle."), ("Regulation", "Capital rules and compliance actions can limit dividends and growth."), ("Market stress", "Funding and trading results can deteriorate quickly in a crisis.")],
    "Health care": [("Approval and trial risk", "Drug and device approvals can fail or be delayed, which moves share prices sharply."), ("Pricing and policy", "Government pricing and reimbursement rules can cut revenue."), ("Patent expiry", "Revenue can fall when exclusive rights end.")],
    "Consumer discretionary": [("Economic cycle", "Spending on non-essentials falls first in a downturn."), ("Changing tastes", "Brands can lose favour quickly."), ("Input costs and credit", "Costs and consumer borrowing conditions affect margins and demand.")],
    "Consumer staples": [("Margin pressure", "Raw material and wage costs are hard to pass on to price-sensitive customers."), ("Slow growth", "Mature markets limit upside and push companies into acquisitions."), ("Private-label competition", "Cheaper store brands take share.")],
    "Energy": [("Commodity prices", "Revenue and profit track oil and gas prices, which swing widely."), ("Energy transition and regulation", "Climate policy can strand assets and raise costs."), ("Geopolitics and capital intensity", "Supply shocks and large investments add uncertainty.")],
    "Utilities": [("Interest rates", "Heavy debt and bond-like dividends make shares sensitive to rate rises."), ("Regulated returns", "Regulators cap what the company can charge."), ("Climate and capital costs", "Weather events and the cost of upgrading networks can hurt cash flow.")],
    "Real estate": [("Interest rates", "Higher rates raise financing costs and lower property values."), ("Occupancy and rents", "Vacancies and weak demand reduce income."), ("Leverage and liquidity", "Properties are hard to sell quickly when cash is needed.")],
    "Materials": [("Commodity cycle", "Prices and demand are tied to global growth, especially China."), ("Input and energy costs", "Margins shrink when costs rise faster than prices."), ("Environmental liability", "Mining and chemical operations face clean-up and permit risk.")],
    "Industrials": [("Economic cycle", "Orders and capital spending fall in slowdowns."), ("Supply chains", "Component shortages and logistics costs can delay deliveries."), ("Project execution", "Cost overruns and fixed-price contracts can turn profits into losses.")],
    "Communication": [("Competition and cord-cutting", "Audiences and ad budgets move to new platforms."), ("Content and capital costs", "Spectrum, networks and content need heavy, ongoing investment."), ("Regulation", "Content, privacy and competition rules vary by country.")],
}


def canonical(sector: str | None) -> str | None:
    return ALIASES.get((sector or "").strip().casefold())
