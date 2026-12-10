from app.agents.base import AgentContext, ClaimBuilder, pct
from app.agents.contradictions import detect_contradictions
from app.schemas.agents import AgentResult, AgentStatus, RiskOutput
from app.services import market_data as md
from app.services.llm import safe_llm_summarize

MAX_HISTORY = 520


class RiskAgent:
    name = "risk"

    def run(self, ctx: AgentContext, upstream: dict[str, AgentResult]) -> AgentResult:
        prices = md.get_prices(ctx.db, ctx.market, ctx.ticker, ctx.market_code, ctx.period, ctx.as_of,
                               task_id=ctx.task_id, now=ctx.now)
        limitations = []
        stale = [i.message for i in prices.validation.issues]
        for name in ("fundamental", "technical", "news"):
            r = upstream.get(name)
            if r is None or r.status != AgentStatus.success:
                stale.append(f"{name.capitalize()} analysis unavailable")
        if not prices.validation.is_usable:
            return AgentResult(agent=self.name, status=AgentStatus.unavailable,
                               limitations=stale or ["Insufficient price history for risk metrics"])
        closes = [float(r["close"]) for r in prices.rows[-MAX_HISTORY:]]
        dates = [r["date"] for r in prices.rows[-MAX_HISTORY:]]
        b, risks = ClaimBuilder(self.name), []
        vol = b.calc(f"Annualised volatility over the last {len(closes)} sessions", "historical_volatility",
                     {"values": closes}, "volatility")
        mdd = b.calc(f"Maximum drawdown over the last {len(closes)} sessions", "max_drawdown",
                     {"values": closes}, "max_drawdown")
        dd_detail = b.calc(
            f"Drawdown peak, trough, and recovery over the last {len(closes)} sessions",
            "max_drawdown_detail",
            {"values": closes, "dates": dates},
            "max_drawdown_detail",
            methodology="peak-to-trough decline with post-trough recovery check",
            reporting_period=f"{len(closes)}d",
        )

        def up(agent, key):  # claim id of an upstream metric, if present
            r = upstream.get(agent)
            return ((r.data.get("claim_ids") or {}).get(key) if r and r.status == AgentStatus.success else None)

        def risk(text, *support_ids):
            ids = [i for i in support_ids if i]
            if ids and b.interpret(text, ids):
                risks.append(text)

        if vol is not None and vol > 0.25:
            risk("Volatility is high" if vol > 0.40 else "Volatility is elevated", b.index.get("volatility"))
        if mdd is not None and mdd <= -0.30:
            risk("A drawdown of 30% or more occurred in the period", b.index.get("max_drawdown"))
        fund = upstream.get("fundamental")
        fm = (fund.data.get("metrics") or {}) if fund and fund.status == AgentStatus.success else {}
        sector = fund.data.get("sector") if fund and fund.status == AgentStatus.success else None
        financial_services = isinstance(sector, str) and sector.strip().casefold() == "financial services"
        if not financial_services and fm.get("debt_to_equity") is not None and fm["debt_to_equity"] > 1.5:
            risk("Leverage is high (debt to equity above 1.5)", up("fundamental", "debt_to_equity"))
        if fm.get("net_margin") is not None and fm["net_margin"] < 0:
            risk("The company reported a net loss", up("fundamental", "net_margin"))
        if fm.get("revenue_growth") is not None and fm["revenue_growth"] < 0:
            risk("Revenue declined year over year", up("fundamental", "revenue_growth"))
        news = upstream.get("news")
        if news and news.status == AgentStatus.success and news.data.get("signal") == "bearish":
            news_ids = [c.claim_id for c in news.claims if c.type.value == "FACT"][:3]
            risk("Recent news flow is predominantly negative", *news_ids)
        if news and news.status == AgentStatus.success:
            reg_events = [e for e in (news.data.get("corporate_events") or []) if e.get("event_type") == "regulatory"]
            if reg_events:
                reg_ids = [e.get("claim_id") for e in reg_events if e.get("claim_id")][:2]
                risk("Regulatory developments cited in recent news require monitoring", *reg_ids)
            if any(it.get("published_at") is None for it in (news.data.get("items") or [])):
                stale.append("Some news articles lack publication dates")

        if fund and fund.status == AgentStatus.success:
            if not sector:
                stale.append("Company sector unavailable; sector-specific risk checks limited")
            elif financial_services:
                sec_cid = up("fundamental", "overview_sector") or up("fundamental", "net_margin")
                risk("Financial Services exposure: earnings are sensitive to interest-rate cycles and credit quality", sec_cid)
            elif vol is not None and vol > 0.25:
                sec_cid = up("fundamental", "overview_sector")
                if sec_cid:
                    risk(f"Sector ({sector}) exposure coincides with elevated historical price volatility", sec_cid, b.index.get("volatility"))

        contradictions = detect_contradictions(upstream)

        # Stage 3: Hidden Risk Intelligence (evidence-backed combinations)
        hidden_risks: list[dict] = []
        obs_ts = (ctx.now or prices.source.retrieved_at).isoformat() if getattr(prices, "source", None) else None
        health_signals = (fund.data.get("health_signals") or []) if fund and fund.status == AgentStatus.success else []
        hs_cats = {hs.get("category"): hs for hs in health_signals}
        tech = upstream.get("technical")
        vol_regime = (
            ((tech.data.get("market_behaviour") or {}).get("volatility_regime") or {}).get("regime")
            if tech and tech.status == AgentStatus.success
            else None
        )

        def _add_hidden_risk(category: str, description: str, severity: str, sup_ids: list[str], rationale: str):
            clean_ids = [sid for sid in sup_ids if sid]
            if not clean_ids:
                return
            b.interpret(description, clean_ids)
            hidden_risks.append({
                "category": category,
                "description": description,
                "severity": severity,
                "supporting_claim_ids": clean_ids,
                "rationale": rationale,
                "observation_timestamp": obs_ts,
                "limitations": "Deterministic pattern check; does not imply future price decline.",
            })

        if "cash_flow_divergence" in hs_cats and "margin_deterioration" in hs_cats:
            sup = (
                list(hs_cats["cash_flow_divergence"].get("supporting_claim_ids", []))
                + list(hs_cats["margin_deterioration"].get("supporting_claim_ids", []))
            )
            _add_hidden_risk(
                "cash_flow_margin_deterioration",
                "Weakening operating cash flow combined with contracting net margin.",
                "high",
                sup,
                "Both cash conversion (< 0.70x or negative OCF) and YoY net margin contraction (> 200 bps) triggered.",
            )
        if "debt_liquidity_warning" in hs_cats:
            _add_hidden_risk(
                "leverage_coverage_stress",
                "Rising leverage combined with weak interest coverage.",
                "high",
                list(hs_cats["debt_liquidity_warning"].get("supporting_claim_ids", [])),
                "Debt-to-equity increased YoY while interest coverage remained below 3.0x.",
            )
        if news and news.status == AgentStatus.success and news.data.get("signal") == "bearish" and vol_regime in ("elevated", "high"):
            news_ids = [c.claim_id for c in news.claims if c.type.value == "FACT"][:2]
            _add_hidden_risk(
                "negative_news_high_volatility",
                f"Negative news flow paired with {vol_regime} volatility regime.",
                "high" if vol_regime == "high" else "medium",
                news_ids + ([b.index["volatility"]] if "volatility" in b.index else []),
                "Bearish news sentiment coincides with elevated/high trailing 20-session volatility.",
            )
        if tech and tech.status == AgentStatus.success and tech.data.get("signal") == "bullish" and health_signals:
            _add_hidden_risk(
                "momentum_vs_fundamental_health",
                "Positive price momentum alongside deteriorating financial health signals.",
                "medium",
                [up("technical", "sma50")] + list(health_signals[0].get("supporting_claim_ids", [])),
                "Bullish technical trend conflicts with fundamental health warning(s).",
            )

        scenarios = []
        for c in contradictions:
            scenarios.append(f"If the {c.agent_a} view proves right, the {c.agent_b} concern may be priced in; "
                             f"if the {c.agent_b} view proves right, the {c.agent_a} signal may reverse.")
        if news and news.status == AgentStatus.success and any(e.get("is_speculative") for e in (news.data.get("corporate_events") or [])):
            scenarios.append(
                "Assumption: speculative corporate-event reports remain unconfirmed; confirmed official filings would validate or invalidate the associated event risk."
            )
        if fm.get("net_margin") is not None and fm.get("net_margin_prev") is not None and fm["net_margin"] < fm["net_margin_prev"]:
            scenarios.append(
                "Assumption: margin contraction persists into subsequent filings; margin stabilization or recovery in upcoming results would invalidate this stress scenario."
            )
        scenarios.append("If recent volatility persists, short-term price swings could exceed what trend indicators imply.")
        if "volatility" in b.index:
            for s in scenarios:
                b.interpret(s, [b.index["volatility"]])

        if len(closes) < 60:
            limitations.append(
                f"Short lookback window: annualised volatility and maximum drawdown estimated from only {len(closes)} trading sessions; short sample sizes increase statistical variance"
            )

        for name in ("fundamental", "technical", "news"):
            r = upstream.get(name)
            if r is not None:
                limitations += [f"{name}: {l}" for l in r.limitations[:3]]
        limitations.append("Risk metrics describe past behaviour and do not forecast future losses")
        summary, has_llm_summary = safe_llm_summarize(
            ctx.llm,
            self.name,
            {"volatility": pct(vol), "max drawdown": pct(mdd),
             "risk flags": str(len(risks)), "contradictions": str(len(contradictions))},
            limitations,
        )
        if has_llm_summary:
            b.interpret(summary, key="summary")
        from app.algorithms.live_ml import risk_ml_insights

        risk_ml = risk_ml_insights(closes)

        out = RiskOutput(volatility_annualized=vol, max_drawdown=mdd, risks=risks, scenarios=scenarios,
                         stale_or_missing=stale, contradictions=contradictions, summary=summary,
                         drawdown_detail=dd_detail, hidden_risks=hidden_risks,
                         model_insights=risk_ml)
        return AgentResult(agent=self.name, status=AgentStatus.success,
                           data={**out.model_dump(mode="json"), "claim_ids": b.index}, claims=b.claims,
                           limitations=limitations)
