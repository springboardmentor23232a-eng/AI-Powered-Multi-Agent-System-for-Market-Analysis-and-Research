"""Feature 3b: sector risks (background knowledge) and peer-relative checks (calculated from retrieved data)."""

from statistics import median

from app.risk.types import PeerRiskCheck, SectorRisk

BACKGROUND_LABEL = "General sector risks - background knowledge, not company-specific data"

# Peer-relative thresholds
PEER_VOL_RATIO_FLAG = 1.25  # the stock is flagged if its 1Y volatility is 25% above the peer median
PEER_DE_RATIO_FLAG = 1.5  # debt-to-equity 50% above the peer median ...
PEER_DE_MIN = 0.5  # ... and above this absolute level (so tiny numbers are not flagged)
PEER_MARGIN_GAP = 0.05  # net margin 5 percentage points below the peer median

# key -> (label, elevated, risks). "elevated" marks sectors that are typically more cyclical, regulated or commodity-linked.
SECTOR_RISKS: dict[str, tuple[str, bool, list[str]]] = {
    "it_services": ("IT services", False, [
        "Revenue depends heavily on clients' technology budgets, which tend to be cut in economic slowdowns.",
        "Currency moves matter because much of the revenue is earned abroad while costs are in local currency.",
        "Pricing pressure, wage inflation and attrition of skilled staff can squeeze margins.",
        "Automation and AI may change demand for traditional outsourcing services."]),
    "banks_financials": ("Banks and financial services", True, [
        "Loan quality can worsen in a downturn, forcing higher provisions for bad loans.",
        "Interest-rate changes affect lending margins and the value of bond holdings.",
        "Banks are tightly regulated, and rule changes can alter capital needs and profits.",
        "Funding and liquidity stress can spread quickly across the sector."]),
    "energy": ("Energy, oil and gas", True, [
        "Earnings follow oil, gas and refining margins, which are volatile and set by global markets.",
        "Large capital projects carry cost overruns and long payback periods.",
        "Environmental regulation and the shift to lower-carbon energy are long-term pressures.",
        "Government policy on fuel prices and taxes can change profits."]),
    "pharma_healthcare": ("Pharma and healthcare", False, [
        "Drug approvals, trial results and inspections by regulators can change a company's prospects suddenly.",
        "Patent expiry exposes products to cheaper generic competition.",
        "Price controls and reimbursement rules limit what can be charged.",
        "Product-liability and quality-compliance problems can bring fines or import bans."]),
    "auto": ("Automobiles", True, [
        "Vehicle demand is cyclical and falls when incomes or credit conditions weaken.",
        "Input costs (steel, chips, batteries) and supply-chain disruption affect margins.",
        "The shift to electric vehicles requires heavy investment and changes who competes.",
        "Emission and safety rules can raise costs."]),
    "fmcg_consumer": ("FMCG and consumer staples", False, [
        "Raw-material and packaging costs can squeeze margins when prices cannot be passed on.",
        "Weak rural or low-income demand slows volume growth.",
        "Strong competition from local brands and private labels limits pricing.",
        "Valuations of defensive stocks can be high, so they may fall when investors rotate elsewhere."]),
    "metals": ("Metals and mining", True, [
        "Profits follow commodity prices, which swing with global growth and, for many metals, Chinese demand.",
        "High fixed costs and debt make earnings sensitive to price falls.",
        "Environmental and mining-licence regulation can raise costs or stop projects.",
        "Import duties and trade rules can shift prices quickly."]),
    "telecom": ("Telecom", False, [
        "Heavy capital spending on networks and spectrum, often funded with debt.",
        "Intense price competition limits revenue per user.",
        "Regulation and licence fees affect profits.",
        "Technology upgrades (such as new network generations) require new investment cycles."]),
    "tech_hardware": ("Technology hardware and large technology platforms", False, [
        "Product cycles are short; a weak product launch or lost customer can hit results.",
        "Supply chains are concentrated in a few regions and suppliers.",
        "Large platforms face antitrust and data-privacy regulation.",
        "Valuations often assume continued strong growth, so disappointments can cause large price falls."]),
    "generic": ("General", False, [
        "Results depend on the wider economy: slower growth, higher interest rates or weaker demand can reduce profits.",
        "Competition, input costs and regulation change over time and can affect margins.",
        "Company-specific events (management changes, legal cases, accidents) can move the share price unexpectedly."]),
}

# (key, words that must appear in the lower-cased "sector | industry" text); first match wins
_RULES: list[tuple[str, tuple[str, ...]]] = [
    ("it_services", ("information technology services", "it services", "software - services")),
    ("banks_financials", ("financial", "bank", "insurance")),
    ("energy", ("energy", "oil", "gas")),
    ("pharma_healthcare", ("healthcare", "pharma", "drug", "biotech")),
    ("auto", ("auto",)),
    ("fmcg_consumer", ("consumer defensive", "packaged", "beverage", "tobacco", "household", "fmcg")),
    ("metals", ("basic materials", "steel", "metal", "mining", "aluminum", "copper")),
    ("telecom", ("telecom",)),
    ("tech_hardware", ("consumer electronics", "semiconductor", "hardware", "software - infrastructure", "internet", "technology")),
]


def lookup_sector_risk(sector: str | None, industry: str | None) -> SectorRisk:
    text = f"{sector or ''} | {industry or ''}".lower()
    if (industry or "").strip().lower() == "it":  # the NIFTY-50 dataset's name for IT services
        text += " it services"
    for key, words in _RULES:
        if any(w in text for w in words):
            label, elevated, risks = SECTOR_RISKS[key]
            return SectorRisk(key=key, sector_label=label, matched_on=f"{sector or 'unknown sector'} / {industry or 'unknown industry'}",
                              risks=risks, elevated=elevated, label=BACKGROUND_LABEL)
    label, elevated, risks = SECTOR_RISKS["generic"]
    return SectorRisk(key="generic", sector_label=label, matched_on=f"{sector or 'unknown sector'} / {industry or 'unknown industry'}",
                      risks=risks, elevated=elevated, label=BACKGROUND_LABEL)


def peer_relative_checks(company_de: float | None, company_margin: float | None, company_vol: float | None,
                         peer_des: list[float], peer_margins: list[float], peer_vols: list[float]) -> list[PeerRiskCheck]:
    """Compare the company with the median of its peers. Peers with missing data are left out, never filled in."""
    out: list[PeerRiskCheck] = []

    def build(id_, metric, mine, values, flag_fn, fmt, flag_note, ok_note):
        med = median(values) if values else None
        if mine is None or med is None:
            out.append(PeerRiskCheck(id=id_, metric=metric, company_value=mine, peer_median=med, peers_with_data=len(values), flagged=False,
                                     note="Not checked: the company or its peers have no value for this metric."))
            return
        flagged = flag_fn(mine, med)
        out.append(PeerRiskCheck(id=id_, metric=metric, company_value=mine, peer_median=med, peers_with_data=len(values), flagged=flagged,
                                 note=(flag_note if flagged else ok_note).format(mine=fmt(mine), med=fmt(med), n=len(values))))

    build("peer_debt_to_equity", "Debt-to-equity", company_de, peer_des,
          lambda a, b: a > PEER_DE_MIN and b > 0 and a > b * PEER_DE_RATIO_FLAG, lambda x: f"{x:.2f}",
          "Debt-to-equity {mine} is well above the peer median {med} ({n} peers).", "Debt-to-equity {mine} vs peer median {med} ({n} peers): not unusually high.")
    build("peer_net_margin", "Net margin", company_margin, peer_margins,
          lambda a, b: a < b - PEER_MARGIN_GAP, lambda x: f"{x * 100:.1f}%",
          "Net margin {mine} is well below the peer median {med} ({n} peers).", "Net margin {mine} vs peer median {med} ({n} peers): not unusually low.")
    build("peer_volatility", "1-year volatility", company_vol, peer_vols,
          lambda a, b: b > 0 and a > b * PEER_VOL_RATIO_FLAG, lambda x: f"{x * 100:.1f}%",
          "1-year volatility {mine} is well above the peer median {med} ({n} peers).", "1-year volatility {mine} vs peer median {med} ({n} peers): not unusually high.")
    return out
