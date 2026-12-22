
# --------------------------------------------------
# SECTOR RISK DATABASE
# --------------------------------------------------

SECTOR_RISK_DATABASE = {

    # --------------------------------------------------
    # INFORMATION TECHNOLOGY
    # --------------------------------------------------

    "information technology": [
        {
            "risk": "AI and Automation Disruption",
            "description": (
                "Artificial intelligence and automation "
                "may change traditional IT service demand."
            ),
            "severity": "Medium"
        },
        {
            "risk": "Reduced Technology Spending",
            "description": (
                "Economic uncertainty may cause clients "
                "to reduce technology budgets."
            ),
            "severity": "Medium"
        },
        {
            "risk": "Cybersecurity Threats",
            "description": (
                "Cyberattacks and data breaches may "
                "affect business operations."
            ),
            "severity": "High"
        },
        {
            "risk": "Global Competition",
            "description": (
                "Competition from global IT companies "
                "may affect pricing and market share."
            ),
            "severity": "Medium"
        },
        {
            "risk": "Foreign Exchange Risk",
            "description": (
                "Currency fluctuations may affect "
                "international revenue and profitability."
            ),
            "severity": "Medium"
        }
    ],

    # --------------------------------------------------
    # BANKING
    # --------------------------------------------------

    "banking": [
        {
            "risk": "Credit Risk",
            "description": (
                "Borrowers may fail to repay loans."
            ),
            "severity": "High"
        },
        {
            "risk": "Interest Rate Risk",
            "description": (
                "Changes in interest rates may affect "
                "lending margins and asset values."
            ),
            "severity": "Medium"
        },
        {
            "risk": "Regulatory Risk",
            "description": (
                "Changes in banking regulations may "
                "increase compliance costs."
            ),
            "severity": "Medium"
        },
        {
            "risk": "Liquidity Risk",
            "description": (
                "Banks may face difficulty meeting "
                "short-term funding requirements."
            ),
            "severity": "High"
        }
    ],

    # --------------------------------------------------
    # AUTOMOBILE
    # --------------------------------------------------

    "automobile": [
        {
            "risk": "Raw Material Cost Risk",
            "description": (
                "Increasing steel, aluminium and "
                "other material costs may reduce margins."
            ),
            "severity": "Medium"
        },
        {
            "risk": "Demand Risk",
            "description": (
                "Weak consumer demand may reduce vehicle sales."
            ),
            "severity": "Medium"
        },
        {
            "risk": "Regulatory Risk",
            "description": (
                "Emission and safety regulations may "
                "increase manufacturing costs."
            ),
            "severity": "Medium"
        },
        {
            "risk": "Technology Transition Risk",
            "description": (
                "The transition to electric vehicles "
                "may require significant investment."
            ),
            "severity": "Medium"
        }
    ],

    # --------------------------------------------------
    # PHARMACEUTICALS
    # --------------------------------------------------

    "pharmaceuticals": [
        {
            "risk": "Regulatory Approval Risk",
            "description": (
                "Delays or rejection of drug approvals "
                "may affect business operations."
            ),
            "severity": "High"
        },
        {
            "risk": "Research and Development Risk",
            "description": (
                "Drug development failures may result "
                "in significant financial losses."
            ),
            "severity": "Medium"
        },
        {
            "risk": "Patent Expiry Risk",
            "description": (
                "Patent expiration may increase "
                "competition from generic medicines."
            ),
            "severity": "Medium"
        },
        {
            "risk": "Product Quality Risk",
            "description": (
                "Manufacturing quality issues may "
                "lead to recalls or regulatory action."
            ),
            "severity": "High"
        }
    ],

    # --------------------------------------------------
    # ENERGY
    # --------------------------------------------------

    "energy": [
        {
            "risk": "Commodity Price Risk",
            "description": (
                "Oil, gas and other commodity price "
                "changes may affect profitability."
            ),
            "severity": "High"
        },
        {
            "risk": "Environmental Regulation Risk",
            "description": (
                "Environmental requirements may "
                "increase operating costs."
            ),
            "severity": "Medium"
        },
        {
            "risk": "Geopolitical Risk",
            "description": (
                "Geopolitical events may disrupt "
                "energy supply chains."
            ),
            "severity": "High"
        }
    ],

    # --------------------------------------------------
    # REAL ESTATE
    # --------------------------------------------------

    "real estate": [
        {
            "risk": "Interest Rate and Financing Risk",
            "description": (
                "Higher interest rates and tighter "
                "credit conditions may increase borrowing "
                "costs and refinancing pressure."
            ),
            "severity": "High"
        },
        {
            "risk": "Property Valuation Risk",
            "description": (
                "Changes in property prices, market "
                "demand and capitalization rates may "
                "reduce property valuations."
            ),
            "severity": "High"
        },
        {
            "risk": "Liquidity and Cash Flow Risk",
            "description": (
                "Real estate assets may take time to sell, "
                "while rental income and operating cash "
                "flows may fluctuate."
            ),
            "severity": "Medium"
        },
        {
            "risk": "Regulatory and Zoning Risk",
            "description": (
                "Changes in land-use regulations, zoning "
                "requirements, building approvals and "
                "property laws may affect development."
            ),
            "severity": "Medium"
        },
        {
            "risk": "Construction Cost Risk",
            "description": (
                "Increasing construction material, labour "
                "and development costs may reduce project "
                "profitability."
            ),
            "severity": "Medium"
        },
        {
            "risk": "Tenant and Vacancy Risk",
            "description": (
                "Tenant defaults, lease expirations and "
                "higher vacancy rates may reduce rental "
                "income."
            ),
            "severity": "Medium"
        }
    ],

    # --------------------------------------------------
    # FINANCIAL SERVICES - NEW CATEGORY
    # --------------------------------------------------

    "financial services": [
        {
            "risk": "Credit and Counterparty Risk",
            "description": (
                "Customers or counterparties may fail "
                "to meet their financial obligations."
            ),
            "severity": "High"
        },
        {
            "risk": "Interest Rate and Market Risk",
            "description": (
                "Changes in interest rates, equity prices "
                "and other market variables may affect "
                "financial performance."
            ),
            "severity": "High"
        },
        {
            "risk": "Liquidity and Funding Risk",
            "description": (
                "Difficulty accessing funding or converting "
                "assets into cash may affect operations."
            ),
            "severity": "High"
        },
        {
            "risk": "Regulatory and Compliance Risk",
            "description": (
                "Changes in financial regulations and "
                "compliance requirements may increase "
                "operating costs."
            ),
            "severity": "Medium"
        },
        {
            "risk": "Cybersecurity and Operational Risk",
            "description": (
                "Cyberattacks, fraud and technology "
                "disruptions may affect financial services."
            ),
            "severity": "High"
        },
        {
            "risk": "Competition and Margin Pressure",
            "description": (
                "Competition and pricing pressure may "
                "reduce revenue and profitability."
            ),
            "severity": "Medium"
        }
    ]
}


# --------------------------------------------------
# SECTOR NAME NORMALIZATION
# --------------------------------------------------

SECTOR_ALIASES = {

    # Information Technology
    "it": "information technology",
    "technology": "information technology",
    "information technology": "information technology",
    "software": "information technology",

    # Banking
    "bank": "banking",
    "banks": "banking",
    "banking": "banking",

    # Automobile
    "automotive": "automobile",
    "automobiles": "automobile",
    "auto": "automobile",
    "automobile": "automobile",

    # Pharmaceuticals
    "pharma": "pharmaceuticals",
    "pharmaceutical": "pharmaceuticals",
    "pharmaceuticals": "pharmaceuticals",

    # Energy
    "oil and gas": "energy",
    "oil & gas": "energy",
    "energy": "energy",

    # Real Estate
    "real estate": "real estate",
    "realestate": "real estate",
    "real estate development": "real estate",
    "property": "real estate",
    "property development": "real estate",
    "reit": "real estate",
    "reits": "real estate",

    # Financial Services
    "financial services": "financial services",
    "financial service": "financial services",
    "financial": "financial services"
}


# --------------------------------------------------
# MAIN SECTOR RISK ANALYSIS FUNCTION
# --------------------------------------------------

def analyze_sector_risks(sector):

    # Step 1: Validate sector
    if not isinstance(sector, str) or not sector.strip():

        return {
            "status": "invalid_data",
            "message": "A valid company sector is required.",
            "sector": None,
            "sector_risks": [],
            "risk_count": 0
        }

    # Step 2: Normalize sector name
    normalized_sector = SECTOR_ALIASES.get(
        sector.strip().lower()
    )

    # Step 3: Check whether sector exists
    if normalized_sector not in SECTOR_RISK_DATABASE:

        return {
            "status": "unsupported_sector",
            "message": (
                "Sector risk information is not available "
                "for this sector yet."
            ),
            "sector": sector,
            "sector_risks": [],
            "risk_count": 0
        }

    # Step 4: Get relevant risks
    sector_risks = SECTOR_RISK_DATABASE[
        normalized_sector
    ]

    # Step 5: Calculate risk counts
    high_risks = sum(
        1 for risk in sector_risks
        if risk["severity"] == "High"
    )

    medium_risks = sum(
        1 for risk in sector_risks
        if risk["severity"] == "Medium"
    )

    # Step 6: Return analysis
    return {

        "status": "success",

        "sector": normalized_sector,

        "sector_risks": sector_risks,

        "risk_count": len(sector_risks),

        "high_risk_count": high_risks,

        "medium_risk_count": medium_risks,

        "source_type": "Rule-based sector risk database",

        "interpretation": (
            "These are potential sector-related risk "
            "exposures. They do not confirm that these "
            "risks are currently occurring."
        )
    }
