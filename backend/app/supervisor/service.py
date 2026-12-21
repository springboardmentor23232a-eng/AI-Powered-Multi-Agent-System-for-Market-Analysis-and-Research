import os

from sqlalchemy.orm import Session

from ..fundamental import service as fundamental_service
from ..marketdata.collector import collect
from ..models import SupervisorRun
from ..news import service as news_service
from ..risk import service as risk_service
from ..technical import service as technical_service
from .graph import Ctx, execute


def default_agents() -> dict:
    """The specialist agents the Supervisor can assign tasks to."""
    def market(ctx, st):
        u = st["understanding"]
        return collect(ctx.db, ctx.provider, ctx.user_id, u["ticker"], None, u["market"], "5Y")

    def fundamental(ctx, st):
        return fundamental_service.run(ctx.db, ctx.provider, ctx.user_id, collection_id=ctx.shared["col"].collection_id)

    def technical(ctx, st):
        c = ctx.shared["col"]
        return technical_service.run(ctx.db, ctx.provider, ctx.user_id, ticker=c.ticker, market=c.market, company_name=c.company_name, period=st["understanding"]["period"])

    def news(ctx, st):
        u, c = st["understanding"], ctx.shared.get("col")
        return news_service.run(ctx.db, ctx.provider, ctx.user_id, ticker=c.ticker if c else u["ticker"], market=u["market"], company_name=c.company_name if c else None)

    def risk(ctx, st):
        return risk_service.assemble(ctx.db, ctx.provider, ctx.user_id, ctx.shared["col"], st["results"], st["links"],
                                     {k: v for k, v in st["errors"].items() if k in ("Fundamental", "Technical", "News")})

    return {"Market data": market, "Fundamental": fundamental, "Technical": technical, "News": news, "Risk": risk}


def run(db: Session, provider, user_id: int, *, request: str, ticker=None, market=None, default_market="NASDAQ", agents=None, ctx_kwargs=None) -> SupervisorRun:
    ctx = Ctx(db=db, provider=provider, user_id=user_id, agents=agents or default_agents(), default_market=default_market,
              max_retries=int(os.getenv("SUPERVISOR_MAX_RETRIES", "2")), backoff=float(os.getenv("SUPERVISOR_BACKOFF_SECONDS", "1.5")), **(ctx_kwargs or {}))
    st = execute(ctx, request, ticker, market)
    col = ctx.shared.get("col")
    u = st["understanding"]
    result = {"understanding": u, "plan": st["plan"], "tasks": st["tasks"], "links": st["links"], "errors": st["errors"], "conflicts": st.get("conflicts"),
              "report": st.get("report"), "log": st["log"], "engine": st["engine"], "max_retries": ctx.max_retries}
    row = SupervisorRun(user_id=user_id, ticker=u["ticker"], market=u["market"], company_name=getattr(col, "company_name", None) or u["ticker"], request=u["request"][:1000],
                        status=st["status"], completed_tasks=sum(1 for t in st["tasks"].values() if t["status"] in ("done", "done_with_warnings")), total_tasks=len(st["tasks"]), result=result)
    db.add(row)
    db.commit()
    db.refresh(row)
    return row
