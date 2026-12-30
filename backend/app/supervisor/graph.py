"""The Supervisor Agent (Module 7) as a LangGraph state graph.

    understand_request -> plan -> dispatch -> run_step -> validate --ok--------------------> dispatch ...   (next step)
                                     ^                      |--retry--> backoff -> run_step                (transient, within limit)
                                     |                      |--unavailable--> mark_unavailable -> dispatch (permanent / retries used up)
                                     |                      '--abort--> abort_task -> finalize            (market data failed)
                                     '-- queue empty --> collect_conflicts -> report_gate -> generate_report -> finalize -> END

 1 understand_request  the request and what was understood (parsed by request_parser, stored in research_requests)
 2 plan                the ordered steps with dependencies and required / optional (planner)
 3 dispatch/run_step   each step goes to its specialised agent through the registry, with an input built from earlier outputs
 4 every status change is written to task_steps at once
 5 validate            schema, required fields, finite numbers, dates, source links, grounding, same price date (validation.py)
 6 errors              transient / permanent / incomplete (errors.py): permanent -> unavailable, incomplete -> completed_with_gaps
 7 backoff + retry     transient failures are tried again up to MAX_STEP_RETRIES, every attempt logged in attempt_log
 8 collect_conflicts   the Risk agent's disagreements plus the Supervisor's own checks (conflicts.py)
 9 report_gate         the report is generated only when every required step is finished or permanently unavailable;
                       labelled Complete or "Partial - unavailable: ..."; nothing is invented for a missing section.

`Supervisor.rerun(task_id, step)` runs the same nodes for one failed / unavailable step (one manual attempt) and rebuilds the report.
"""

import logging
import time
from datetime import datetime, timezone
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.market_data.base import MarketDataProvider, SourceInfo, content_hash
from app.market_data.markets import AnalysisPeriod, Market
from app.models import AgentResult, ResearchReport, ResearchTask, SourceDocument, TaskStatus, UserPreferences
from app.supervisor import store, summaries
from app.supervisor.conflicts import supervisor_conflicts
from app.supervisor.errors import PERMANENT, TRANSIENT, classify
from app.supervisor.planner import build_plan
from app.supervisor.registry import AGENTS, REPORT_AGENT, Context, agent_name, base_step, dump, spec_for
from app.supervisor.request_parser import from_structured
from app.supervisor.types import ParsedRequest, PlanStep, ResearchPlan, is_market_step
from app.supervisor.validation import validate, validate_report
from app.agents.report_agent import ReportGenerationAgent, ReportInput
from app.workflow.xlsx_report import build_xlsx

log = logging.getLogger(__name__)
NEWS_SOURCE_TYPES = ("news", "press_release", "third_party_release")
FEEDS_RISK = ("technical", "fundamental", "news")  # steps whose output the risk analysis reads
GOOD = ("completed", "completed_with_gaps")


def _now() -> datetime:
    return datetime.now(timezone.utc)


class SupervisorState(TypedDict, total=False):
    task_id: int
    claimed: bool  # the runner already moved the task Pending -> Processing with an atomic claim (store.claim_task)
    rerun: str | None  # a step to run again (manual retry)
    queue: list[str]  # steps still to dispatch, in plan order
    current: str | None
    error: dict | None  # {kind, type, message} of the last failed attempt
    step_ms: int
    stop: bool
    gate: str
    abort: bool  # nothing to analyse: no company had price data


class Supervisor:
    def __init__(self, db: Session, provider: MarketDataProvider, llm: Any):
        self.db, self.provider, self.llm = db, provider, llm
        self.task: ResearchTask
        self.ctx: Context
        self.parsed: ParsedRequest
        self.plan: ResearchPlan
        self.plan_steps: dict[str, PlanStep] = {}
        self.rows: dict[str, Any] = {}
        self.market_output: dict[str, Any] | None = None
        self.outputs_json: dict[str, dict[str, Any]] = {}
        self.seen_sources: set[tuple] = set()
        self.run_attempts: dict[str, int] = {}  # attempts made in this run (the limit applies per run)
        self.max_attempts = 1 + max(0, get_settings().max_step_retries)
        self.pending: dict[str, Any] = {}  # step -> (output, dumped, summary) waiting for validation
        self.graph = self._build_graph()

    # ------------------------------------------------------------------ graph
    def _build_graph(self):
        g = StateGraph(SupervisorState)
        for name, fn in (("understand_request", self._understand), ("prepare_rerun", self._prepare_rerun), ("plan", self._plan),
                         ("dispatch", self._dispatch), ("run_step", self._run_step), ("validate", self._validate),
                         ("backoff", self._backoff), ("mark_unavailable", self._mark_unavailable), ("abort_task", self._abort),
                         ("collect_conflicts", self._collect_conflicts), ("report_gate", self._report_gate),
                         ("generate_report", self._generate_report), ("finalize", self._finalize)):
            g.add_node(name, fn)
        g.add_conditional_edges(START, lambda s: "rerun" if s.get("rerun") else "new", {"rerun": "prepare_rerun", "new": "understand_request"})
        g.add_conditional_edges("understand_request", lambda s: "stop" if s.get("stop") else "go", {"stop": END, "go": "plan"})
        g.add_edge("plan", "dispatch")
        g.add_edge("prepare_rerun", "dispatch")
        g.add_conditional_edges("dispatch", lambda s: "abort" if s.get("abort") else "run" if s.get("current") else "done",
                                {"run": "run_step", "done": "collect_conflicts", "abort": "abort_task"})
        g.add_edge("run_step", "validate")
        g.add_conditional_edges("validate", self._after_validate,
                                {"next": "dispatch", "retry": "backoff", "unavailable": "mark_unavailable", "abort": "abort_task"})
        g.add_edge("backoff", "run_step")
        g.add_edge("mark_unavailable", "dispatch")
        g.add_edge("abort_task", "finalize")
        g.add_edge("collect_conflicts", "report_gate")
        g.add_conditional_edges("report_gate", lambda s: s["gate"], {"ready": "generate_report", "hold": "finalize"})
        g.add_edge("generate_report", "finalize")
        g.add_edge("finalize", END)
        return g.compile()

    # ------------------------------------------------------------------ persistence helpers
    def _beat(self) -> None:
        """Heartbeat: the run is alive (a run whose heartbeat stops moving can be claimed again, see store.claim_task)."""
        task = getattr(self, "task", None)
        if task is not None:
            task.heartbeat_at = _now()

    def _update(self, row, **fields) -> None:
        for k, v in fields.items():
            setattr(row, k, v)
        self._beat()
        self.db.commit()  # written immediately, so the UI sees every change

    def _add_source(self, src: SourceInfo) -> None:
        key = (src.source_type, src.url, src.title)
        if key in self.seen_sources:
            return
        self.seen_sources.add(key)
        self.db.add(SourceDocument(
            task_id=self.task.task_id, source_type=src.source_type, title=src.title[:500], source_url=src.url,
            published_at=src.published_at, data_as_of=src.data_as_of, retrieved_at=src.retrieved_at,
            content_hash=src.content_hash or content_hash(src.model_dump(mode="json"))))

    def _agent_result(self, agent: str, status: str, output: dict | None = None, error: str | None = None) -> None:
        self.db.execute(delete(AgentResult).where(AgentResult.task_id == self.task.task_id, AgentResult.agent_name == agent))
        self.db.add(AgentResult(task_id=self.task.task_id, agent_name=agent, status=status, output_json=output, error_message=error))

    def _log_attempt(self, row, **entry) -> None:
        """Append to (or finish the last entry of) the step's attempt_log."""
        log_ = list(row.attempt_log or [])
        if entry.pop("_finish", False):
            log_[-1] = {**log_[-1], **entry}
        else:
            log_.append(entry)
        self._update(row, attempt_log=log_)

    # ------------------------------------------------------------------ nodes
    def _load_context(self, task: ResearchTask) -> None:
        self.task = task
        self.parsed = ParsedRequest.model_validate(task.request.parsed)
        simulate = self.parsed.simulate if get_settings().demo_faults_enabled else {}  # ignored unless demo mode is on
        plan = ResearchPlan.model_validate(task.request.plan)
        self.ctx = Context(provider=self.provider, llm=self.llm, ticker=task.ticker, market=Market(task.market),
                           period=AnalysisPeriod(task.requested_period), company_name=task.company_name, peers=task.peers, simulate=simulate,
                           focus=list(plan.focus), companies=[c.model_dump() for c in plan.companies] if plan.mode == "comparison" else [])

    def _understand(self, state: SupervisorState) -> dict:
        """Feature 1: load what the user asked for (or build it from the task's own fields)."""
        task = self.db.get(ResearchTask, state["task_id"])
        claimed = state.get("claimed") and task is not None and task.status == TaskStatus.PROCESSING
        if task is None or (task.status != TaskStatus.PENDING and not claimed):
            return {"stop": True}
        task.status = TaskStatus.PROCESSING
        task.started_at = task.heartbeat_at = _now()
        self.db.commit()
        if task.request is None:  # a task created without the router (older callers)
            prefs = self.db.get(UserPreferences, task.user_id)
            parsed = from_structured(task.ticker, Market(task.market), AnalysisPeriod(task.requested_period), task.peers, None,
                                     prefs.experience_level if prefs else "beginner", company_name=task.company_name)
            store.create_request_and_steps(self.db, task, parsed, build_plan(parsed, self.provider))
            self.db.commit()
            self.db.refresh(task)
        self._load_context(task)
        return {}

    def _plan(self, state: SupervisorState) -> dict:
        """Feature 2: the stored plan; steps (task_steps rows) are created if the task came without them."""
        self.plan = ResearchPlan.model_validate(self.task.request.plan)
        self.plan_steps = {s.step: s for s in self.plan.steps}
        self.rows = store.load_steps(self.db, self.task.task_id)
        if not self.rows:
            for ps in self.plan.steps:
                self.db.add(store.TaskStep(task_id=self.task.task_id, step=ps.step, agent=ps.agent, required=ps.required,
                                           status="pending" if ps.needed else "not_needed", attempts=0))
            self.db.commit()
            self.rows = store.load_steps(self.db, self.task.task_id)
        # only the steps this request needs are queued; a not-needed step stays in the plan (and the timeline) but is never run
        return {"queue": [s.step for s in self.plan.steps if s.step != "report" and s.needed], "current": None, "error": None}

    def _prepare_rerun(self, state: SupervisorState) -> dict:
        """Manual retry: rebuild what the earlier steps produced from the stored results, then queue the step again."""
        task = self.db.get(ResearchTask, state["task_id"])
        self._load_context(task)
        self.plan = ResearchPlan.model_validate(task.request.plan)
        self.plan_steps = {s.step: s for s in self.plan.steps}
        self.rows = store.load_steps(self.db, task.task_id)
        step = state["rerun"]
        results = {r.agent_name: r for r in self.db.scalars(select(AgentResult).where(AgentResult.task_id == task.task_id)) if r.status == "completed"}
        runnable = [st for st, ps in self.plan_steps.items() if st != "report" and ps.needed]
        for st in runnable:
            spec = spec_for(st)
            r = results.get(agent_name(st))
            if r is not None and r.output_json is not None and st != step:
                self.outputs_json[st] = r.output_json
                self.ctx.outputs[st] = spec.output_model.model_validate(r.output_json) if spec.output_model else r.output_json
        self.market_output = self.outputs_json.get("market_data")
        for st in runnable:
            row = self.rows[st]
            if row.status == "unavailable" and st != step:
                self.ctx.failures[agent_name(st)] = row.error_message or "unavailable"
        for src in self.db.scalars(select(SourceDocument).where(SourceDocument.task_id == task.task_id)):
            self.seen_sources.add((src.source_type, src.source_url, src.title))
        self.ctx.company_name = task.company_name
        queue = [step] + (["risk"] if step in FEEDS_RISK and self.rows["risk"].status in GOOD + ("unavailable",) else [])
        if is_market_step(step) and "comparison" in self.rows and self.rows["comparison"].status in GOOD + ("unavailable",):
            queue.append("comparison")  # the comparison reads every company's prices
        self.max_attempts = 1  # one manual attempt, beyond the automatic limit
        self.db.execute(delete(ResearchReport).where(ResearchReport.task_id == task.task_id))
        task.status = TaskStatus.PROCESSING
        task.completed_at = None
        task.heartbeat_at = _now()
        self.db.commit()
        self.db.refresh(task)
        for st in queue:  # the step itself is queued again; a planned-unavailable step is run for real this time
            self.plan_steps[st] = self.plan_steps[st].model_copy(update={"availability": "planned"})
            self.ctx.failures.pop(agent_name(st), None)
        return {"queue": queue, "current": None, "error": None}

    def _dispatch(self, state: SupervisorState) -> dict:
        """Pick the next step. Steps the data source cannot provide were planned as unavailable and are recorded here, not run."""
        queue = list(state.get("queue", []))
        while queue:
            step = queue.pop(0)
            ps = self.plan_steps[step]
            if step == "comparison" and not any(self.rows[st].status in GOOD for st in self.rows if is_market_step(st)):
                why = "; ".join(f"{st}: {self.rows[st].error_message}" for st in self.rows if is_market_step(st) and self.rows[st].error_message)
                return {"queue": [], "current": None, "abort": True,
                        "error": {"kind": PERMANENT, "type": "NoMarketData", "message": f"no company had price data ({why or 'none fetched'})"}}
            if ps.availability == "unavailable":
                self._record_unavailable(step, ps.reason.replace("Planned as ", "").rstrip("."), planned=True)
                continue
            return {"queue": queue, "current": step, "error": None}
        return {"queue": [], "current": None, "error": None}

    def _run_step(self, state: SupervisorState) -> dict:
        """Feature 3: build the agent's input from the plan and the earlier outputs, hand the task over, keep the output.
        One attempt only: the outcome goes to `validate`, which decides between accept, retry and unavailable."""
        step = state["current"]
        spec, row = spec_for(step), self.rows[step]
        self.run_attempts[step] = self.run_attempts.get(step, 0) + 1
        self.ctx.subject = self.plan_steps[step].subject if is_market_step(step) else None  # which company this step is about
        inp = spec.build_input(self.ctx)
        if self.run_attempts[step] == 1:
            self._update(row, input_summary=f"{spec.agent}: {spec.describe_input(inp)}")  # assigned
        self._update(row, status="running", started_at=_now() if self.run_attempts[step] == 1 else row.started_at,
                     finished_at=None, attempts=row.attempts + 1, error_message=None,
                     **({"output_summary": None, "validation": None} if self.run_attempts[step] == 1 else {}))
        self._log_attempt(row, n=row.attempts, started=_now().isoformat(), ended=None, outcome="running", error_type=None, error=None)
        self.ctx.attempt = row.attempts
        log.info("task=%s step=%s agent=%s attempt=%s started", self.task.task_id, step, spec.agent, row.attempts)
        t0 = time.monotonic()
        try:
            out = spec.run(self.ctx, inp)
            dumped = dump(out)
            summary = spec.summarize(out)
        except Exception as exc:
            c = classify(exc)
            if c.error_type == "Exception" or c.message.startswith("Unexpected error"):
                log.exception("%s step crashed for task %s", step, self.task.task_id)
            return {"error": {"kind": c.kind, "type": c.error_type, "message": c.message}, "step_ms": int((time.monotonic() - t0) * 1000)}
        self.pending[step] = (out, dumped, summary)
        return {"error": None, "step_ms": int((time.monotonic() - t0) * 1000)}

    def _validate(self, state: SupervisorState) -> dict:
        """Feature 5: validate the structured result. An invalid result counts as a failed attempt; gaps are accepted and listed."""
        step, row, spec = state["current"], self.rows[state["current"]], spec_for(state["current"])
        ms = state.get("step_ms")
        if state.get("error"):
            e = state["error"]
            log.warning("task=%s step=%s attempt=%s error type=%s kind=%s duration_ms=%s", self.task.task_id, step, row.attempts,
                        e["type"], e["kind"], ms)
            self._log_attempt(row, _finish=True, ended=_now().isoformat(), outcome="error", error_type=e["type"], error=e["message"], kind=e["kind"])
            return {}
        out, dumped, summary = self.pending.pop(step)
        md = self.market_output
        price_date = (md["summary"].get("last_date") if md and not is_market_step(step) and step != "comparison" else None)
        result = validate(base_step(step), out, dumped, spec.output_model, price_date=price_date,
                          sources=spec.sources(out) if step in ("news", "risk") else None)
        self._update(row, validation=result)
        if result["status"] == "invalid":
            detail = "; ".join(i["detail"] for i in result["issues"] if i["severity"] == "error")
            err = {"kind": TRANSIENT, "type": "ValidationFailed", "message": f"Invalid result: {detail}"}
            self._log_attempt(row, _finish=True, ended=_now().isoformat(), outcome="invalid", error_type="ValidationFailed", error=err["message"], kind=TRANSIENT)
            return {"error": err}
        gaps = result["status"] == "valid_with_gaps"
        self.ctx.outputs[step] = out
        self.outputs_json[step] = dumped
        if step == "market_data":
            self.market_output = dumped
        self._agent_result(agent_name(step), "completed", dumped)
        for src in spec.sources(out):
            self._add_source(src)
        if step == "fundamental":
            self.task.company_name = out.company_name
            self.ctx.company_name = out.company_name
        self.ctx.failures.pop(agent_name(step), None)
        self.db.commit()
        self._log_attempt(row, _finish=True, ended=_now().isoformat(), outcome="gaps" if gaps else "ok", error_type=None, error=None)
        text = summary + (f" (gaps: {'; '.join(i['detail'] for i in result['issues'][:2])})" if gaps else "")
        self._update(row, status="completed_with_gaps" if gaps else "completed", finished_at=_now(), duration_ms=ms, output_summary=text, error_message=None)
        log.info("task=%s step=%s attempt=%s status=%s duration_ms=%s", self.task.task_id, step, row.attempts, row.status, ms)
        return {"error": None}

    def _after_validate(self, state: SupervisorState) -> str:
        """Features 6-7: transient errors are retried within the limit; permanent ones (or used-up retries) end as unavailable."""
        err, step = state.get("error"), state["current"]
        if not err:
            return "next"
        if err["kind"] == TRANSIENT and self.run_attempts.get(step, 0) < self.max_attempts:
            return "retry"
        # a failed subject market data step ends a single-company task; in a comparison the company is just shown as unavailable
        # (the dispatcher ends the task when no company at all had prices)
        return "abort" if step == "market_data" and not self.ctx.companies else "unavailable"

    def _backoff(self, state: SupervisorState) -> dict:
        step, row = state["current"], self.rows[state["current"]]
        wait = get_settings().retry_backoff_seconds * (2 ** (self.run_attempts[step] - 1))
        self._update(row, status="retrying", error_message=state["error"]["message"])
        if wait > 0:
            time.sleep(wait)
        return {}

    def _record_unavailable(self, step: str, reason: str, planned: bool = False, ms: int | None = None, error_type: str | None = None) -> None:
        row = self.rows[step]
        now = _now()
        self._agent_result(agent_name(step), "failed", None, reason)
        self.ctx.failures[agent_name(step)] = reason
        self._update(row, status="unavailable", error_message=reason, finished_at=now,
                     started_at=row.started_at or (None if planned else now), duration_ms=ms,
                     output_summary=f"Not available: {reason}" if planned else None)

    def _mark_unavailable(self, state: SupervisorState) -> dict:
        """A step failed for good: it is marked unavailable with the reason and the others carry on. Nothing is invented for it."""
        e = state["error"]
        step = state["current"]
        tries = self.rows[step].attempts
        reason = e["message"] + (f" (gave up after {tries} attempts)" if e["kind"] == TRANSIENT and tries > 1 else "")
        log.warning("task=%s step=%s status=unavailable attempts=%s type=%s", self.task.task_id, step, tries, e["type"])
        self._record_unavailable(step, reason, ms=state.get("step_ms"), error_type=e["type"])
        return {"error": None}

    def _abort(self, state: SupervisorState) -> dict:
        """No market data means nothing can be analysed: the task fails and no report is made."""
        reason = state["error"]["message"]
        row = self.rows["market_data"]
        self._agent_result("market_data", "failed", None, reason)
        self._update(row, status="failed", error_message=reason, finished_at=_now(), duration_ms=state.get("step_ms"))
        for r in self.rows.values():
            if r.status == "pending":
                self._update(r, status="skipped", error_message="Skipped: market data was not available")
        self.task.status = TaskStatus.FAILED
        self.task.error_message = f"Market data unavailable for {self.task.ticker} on {self.task.market}: {reason}"
        self.task.completed_at = _now()
        self.db.commit()
        log.warning("task=%s step=market_data status=failed: task failed, no market data", self.task.task_id)
        return {}

    def _step_info(self) -> dict[str, dict]:
        return {st: {"status": r.status, "validation": r.validation, "error": r.error_message} for st, r in self.rows.items()}

    def _collect_conflicts(self, state: SupervisorState) -> dict:
        """Feature 8: the Supervisor's own checks (price dates, currencies, missing dependencies, gaps) are stored with the request;
        the Risk agent's disagreements are added in the report and marked as found by the Risk agent."""
        found = supervisor_conflicts({**{k: v for k, v in self.outputs_json.items()}}, self._step_info())
        self.task.request.supervisor_conflicts = found
        self.db.commit()
        return {}

    def _report_gate(self, state: SupervisorState) -> dict:
        """Feature 9: trigger the report only when every required step is finished (completed, with gaps, or permanently unavailable)."""
        # a not-needed step is never waited for: only requested, supporting and always-on steps count
        waiting = [st for st, r in self.rows.items() if st != "report" and self.plan_steps[st].needed and r.status not in GOOD + ("unavailable",)]
        req = self.task.request
        if waiting:
            req.report_status, req.report_note = None, f"Report held: waiting for {', '.join(waiting)}"
            self.db.commit()
            return {"gate": "hold"}
        missing = [self.plan_steps[st].label for st, r in self.rows.items() if st != "report" and r.status == "unavailable"]
        gaps = [self.plan_steps[st].label for st, r in self.rows.items() if st != "report" and r.status == "completed_with_gaps"]
        req.report_status = "Partial" if missing else "Complete"
        req.report_note = (f"Partial - unavailable: {', '.join(missing)}" if missing else "Complete") + (f" (gaps in: {', '.join(gaps)})" if gaps else "")
        req.report_triggered_at = _now()
        self.db.commit()
        return {"gate": "ready"}

    def _process_info(self) -> dict[str, Any]:
        self.db.refresh(self.task)
        req = self.task.request
        steps = []
        for ps in self.plan.steps:
            r = self.rows[ps.step]
            steps.append({"step": ps.step, "label": ps.label, "agent": ps.agent, "required": ps.required, "reason": ps.reason,
                          "role": ps.role, "needed": ps.needed, "subject": ps.subject,
                          "depends_on": ps.depends_on, "status": r.status, "duration_ms": r.duration_ms,
                          "summary": r.output_summary, "error": r.error_message, "attempts": r.attempts,
                          "attempt_log": r.attempt_log or [], "validation": r.validation})
        return {"request_text": self.parsed.request_text, "source": self.parsed.source, "understood": self.parsed.understood,
                "assumptions": self.parsed.assumptions, "not_understood": self.parsed.not_understood, "plan_note": self.plan.note,
                "data_source": self.plan.data_source, "steps": steps, "report_status": req.report_status, "report_note": req.report_note,
                "simulated": {k: v for k, v in self.ctx.simulate.items()}, "max_retries": self.max_attempts - 1,
                "mode": self.plan.mode, "scope": self.plan.scope, "focus": self.plan.focus,
                "companies": [c.model_dump() for c in self.plan.companies]}

    def _generate_report(self, state: SupervisorState) -> dict:
        """Feature 8: the Report Generation Agent (Module 8) builds the report from every step's output; the Supervisor stores it."""
        row = self.rows["report"]
        self._update(row, input_summary=f"{REPORT_AGENT}: combines the outputs of the steps above, with numbered sources and content labels",
                     status="running", started_at=_now(), attempts=row.attempts + 1)
        t0 = time.monotonic()
        task, o = self.task, self.outputs_json
        self.db.refresh(task)
        sources = [{"source_type": s.source_type, "title": s.title, "url": s.source_url, "published_at": s.published_at,
                    "data_as_of": s.data_as_of, "retrieved_at": s.retrieved_at, "content_hash": s.content_hash} for s in task.source_documents]
        results = {a.agent_name: a.output_json for a in task.agent_results if a.status == "completed"}
        failures = {a.agent_name: a.error_message for a in task.agent_results if a.status == "failed" and a.error_message}
        agent = ReportGenerationAgent(render_xlsx=lambda out: build_xlsx(task, results, failures, report=out.model_dump(mode="json")))
        out = agent.run(ReportInput(
            ticker=task.ticker, market=task.market, period=task.requested_period, company_name=task.company_name,
            market_data=self.market_output, fundamental=o.get("fundamental"), technical=o.get("technical"), news=o.get("news"),
            risk=o.get("risk"), comparison=o.get("comparison"), company_markets={st: out for st, out in o.items() if is_market_step(st)},
            failures=dict(self.ctx.failures), sources=sources, process=self._process_info(),
            supervisor_conflicts=task.request.supervisor_conflicts or [], report_status=task.request.report_status,
            report_note=task.request.report_note, task_id=task.task_id))
        v = validate_report(out.markdown, len(out.sources))
        if out.completeness.uncited_blocks:
            v = {"status": "invalid", "issues": v["issues"] + [{"check": "citations", "severity": "warning",
                                                               "detail": f"{len(out.completeness.uncited_blocks)} block(s) without a citation"}]}
        self.db.add(ResearchReport(task_id=task.task_id, report_content=out.markdown, summary=out.summary,
                                   limitations="\n".join(f"- {x}" for x in out.limitations)))
        self._agent_result(REPORT_AGENT, "completed", out.model_dump(mode="json", exclude={"markdown"}))
        self.db.commit()
        status = "completed" if v["status"] == "valid" else "completed_with_gaps"
        present = len(out.completeness.present)
        self._update(row, status=status, validation=v, finished_at=_now(), duration_ms=int((time.monotonic() - t0) * 1000),
                     output_summary=f"{out.report_status} report: {present} section(s) present, {len(out.sources)} numbered sources, "
                                    f"{out.completeness.blocks} labelled blocks")
        log.info("task=%s step=report status=%s report=%s duration_ms=%s", self.task.task_id, status, out.report_status, row.duration_ms)
        return {}

    def _finalize(self, state: SupervisorState) -> dict:
        task = self.task
        if task.status != TaskStatus.FAILED:  # failed tasks were closed by _abort
            task.status = TaskStatus.COMPLETED if state.get("gate") != "hold" else TaskStatus.FAILED
            task.completed_at = _now()
            unavailable = {k: v for k, v in self.ctx.failures.items()}
            task.error_message = "; ".join(f"{k}: {v}" for k, v in unavailable.items()) or None
            if state.get("gate") == "hold":
                task.error_message = task.request.report_note
        self.db.commit()
        log.info("task=%s step=finalize status=%s", task.task_id, task.status)
        return {}

    def run(self, task_id: int, claimed: bool = False) -> None:
        self.graph.invoke({"task_id": task_id, "claimed": claimed})

    def rerun(self, task_id: int, step: str) -> None:
        """Run one failed / unavailable step again (one attempt) and rebuild the report."""
        self.graph.invoke({"task_id": task_id, "rerun": step})
