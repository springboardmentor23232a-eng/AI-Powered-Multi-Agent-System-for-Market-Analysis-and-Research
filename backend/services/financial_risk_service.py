
def _get_valid_values(records, field):
    """
    Extract valid numeric values from financial records.
    """
    values = []

    if not isinstance(records, list):
        return values

    for record in records:
        if not isinstance(record, dict):
            continue

        value = record.get(field)

        try:
            if value is not None:
                number = float(value)

                if number == number and abs(number) != float("inf"):
                    values.append(number)

        except (ValueError, TypeError):
            continue

    return values


def analyze_financial_risks(fundamental_analysis):
    """
    Identify potential financial risks using the existing
    Fundamental Analysis Agent report.
    """

    if not isinstance(fundamental_analysis, dict):
        return {
            "status": "invalid_data",
            "message": "Fundamental analysis must be a dictionary.",
            "financial_risks": [],
            "risk_count": 0
        }

    financial_risks = []
    missing_data = []

    # --------------------------------------------------
    # 1. REVENUE ANALYSIS
    # --------------------------------------------------

    revenue_records = fundamental_analysis.get(
        "revenue_analysis", []
    )

    revenues = _get_valid_values(
        revenue_records, "revenue"
    )

    if len(revenues) >= 2:

        if revenues[-1] < revenues[-2]:
            financial_risks.append({
                "category": "Revenue Risk",
                "severity": "Medium",
                "message": "Revenue declined compared with the previous period.",
                "latest_value": revenues[-1],
                "previous_value": revenues[-2]
            })

    else:
        missing_data.append("Insufficient revenue history.")

    # --------------------------------------------------
    # 2. PROFITABILITY ANALYSIS
    # --------------------------------------------------

    profitability_records = fundamental_analysis.get(
        "profitability_analysis", []
    )

    net_income = _get_valid_values(
        profitability_records, "net_income"
    )

    net_profit_margins = _get_valid_values(
        profitability_records, "net_profit_margin"
    )

    if len(net_income) >= 2:

        if net_income[-1] < net_income[-2]:
            financial_risks.append({
                "category": "Profitability Risk",
                "severity": "Medium",
                "message": "Net income declined compared with the previous period.",
                "latest_value": net_income[-1],
                "previous_value": net_income[-2]
            })

    else:
        missing_data.append("Insufficient net income history.")

    if len(net_profit_margins) >= 2:

        if net_profit_margins[-1] < net_profit_margins[-2]:
            financial_risks.append({
                "category": "Profit Margin Risk",
                "severity": "Medium",
                "message": "Net profit margin decreased compared with the previous period.",
                "latest_value": net_profit_margins[-1],
                "previous_value": net_profit_margins[-2]
            })

    else:
        missing_data.append("Insufficient net profit margin history.")

    # --------------------------------------------------
    # 3. DEBT ANALYSIS
    # --------------------------------------------------

    stability_records = fundamental_analysis.get(
        "financial_stability", []
    )

    debt_ratios = _get_valid_values(
        stability_records, "debt_to_equity_ratio"
    )

    total_debts = _get_valid_values(
        stability_records, "total_debt"
    )

    if len(debt_ratios) >= 2:

        if debt_ratios[-1] > debt_ratios[-2]:
            financial_risks.append({
                "category": "Debt Risk",
                "severity": "Medium",
                "message": "Debt-to-equity ratio increased compared with the previous period.",
                "latest_value": debt_ratios[-1],
                "previous_value": debt_ratios[-2]
            })

    elif not debt_ratios:
        missing_data.append("Debt-to-equity ratio is unavailable.")

    if total_debts and total_debts[-1] < 0:
        financial_risks.append({
            "category": "Debt Data Warning",
            "severity": "Low",
            "message": "Negative total debt was reported. Verify the source data.",
            "latest_value": total_debts[-1]
        })

    # --------------------------------------------------
    # 4. LIQUIDITY ANALYSIS
    # --------------------------------------------------

    current_ratios = _get_valid_values(
        stability_records, "current_ratio"
    )

    if current_ratios:

        latest_current_ratio = current_ratios[-1]

        if latest_current_ratio < 1:
            financial_risks.append({
                "category": "Liquidity Risk",
                "severity": "High",
                "message": "Current ratio is below 1, indicating a potential short-term liquidity concern.",
                "latest_value": latest_current_ratio
            })

    else:
        missing_data.append("Current ratio is unavailable.")

    # --------------------------------------------------
    # 5. CASH FLOW ANALYSIS
    # --------------------------------------------------

    cash_flow_records = fundamental_analysis.get(
        "cash_flow_analysis", []
    )

    free_cash_flows = _get_valid_values(
        cash_flow_records, "free_cash_flow"
    )

    if free_cash_flows:

        latest_free_cash_flow = free_cash_flows[-1]

        if latest_free_cash_flow < 0:
            financial_risks.append({
                "category": "Cash Flow Risk",
                "severity": "Medium",
                "message": "The latest reported free cash flow is negative.",
                "latest_value": latest_free_cash_flow
            })

    else:
        missing_data.append("Free cash flow data is unavailable.")

    # --------------------------------------------------
    # 6. CALCULATE RISK SUMMARY
    # --------------------------------------------------

    high_risks = sum(
        1 for risk in financial_risks
        if risk["severity"] == "High"
    )

    medium_risks = sum(
        1 for risk in financial_risks
        if risk["severity"] == "Medium"
    )

    low_risks = sum(
        1 for risk in financial_risks
        if risk["severity"] == "Low"
    )

    # --------------------------------------------------
    # 7. RETURN FINANCIAL RISK REPORT
    # --------------------------------------------------

    return {
        "status": "success",
        "financial_risks": financial_risks,
        "risk_count": len(financial_risks),
        "high_risk_count": high_risks,
        "medium_risk_count": medium_risks,
        "low_risk_count": low_risks,
        "missing_data": missing_data,
        "data_completeness": (
            "Complete" if not missing_data else "Partial"
        ),
        "interpretation": (
            "Potential financial warning signs were identified. "
            "These indicators require further investigation and "
            "should not be treated as confirmed financial distress."
        )
    }
