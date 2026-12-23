"""Report Generation Agent: content, labels, citations, summary checks, Markdown, PDF and API."""

import io
import json
import re
from contextlib import contextmanager

import pytest
from pypdf import PdfReader

from app.agents.report import build_report, render_markdown, render_pdf
from app.agents.report.summary import problems_in, write_summary
from app.agents.supervisor import Supervisor
from app.models import ResearchReport
from app.models.enums import AgentStatus, AnalysisPeriod, Market
from app.schemas.research import ALL_AGENTS, ResolvedRequest
from app.services import llm
from app.services.market_data import MarketDataService
from tests.conftest import API, auth_headers_for
from tests.fake_market import FakeFilings, FakeMarketProvider, story

SECTIONS = ["overview", "fundamental", "technical", "news", "risk", "conflicts"]


def final_state(provider=None, agents=ALL_AGENTS, ticker="INFY", model=None):
    service = MarketDataService(provider or FakeMarketProvider(), cache_seconds=0)
    supervisor = Supervisor(service, FakeFilings(), max_attempts=1, retry_seconds=0, language_model=model)
    request = ResolvedRequest(ticker=ticker, market=Market.NSE, period=AnalysisPeriod.ONE_YEAR, agents=list(agents))
    return list(supervisor.stream(request))[-1]


@pytest.fixture(scope="module")
def state():
    return final_state()


@pytest.fixture(scope="module")
def report(state):
    return state["report"]


def section(report, key):
    return next(s for s in report.sections if s.key == key)


# ---------- content ----------


def test_all_required_sections_are_present(report):
    assert [s.key for s in report.sections] == SECTIONS
    assert all(s.status == "complete" for s in report.sections)
    assert report.quality.sections_complete == report.quality.sections_required == 6
    assert report.company_name == "Infosys Limited" and report.disclaimer and report.limitations


def test_every_fact_and_calculation_is_cited(report):
    ids = {s.id for s in report.sources}
    for s in report.sections:
        for item in [*s.claims, *s.tables]:
            assert set(item.sources) <= ids
            if item.kind != "interpretation":
                assert item.sources, item
    assert report.quality.citation_coverage == 1.0
    assert [s.id for s in report.sources] == list(range(1, len(report.sources) + 1))
    assert all(s.url and s.retrieved_at for s in report.sources)


def test_all_three_kinds_of_statement_are_used(report):
    kinds = {i.kind for s in report.sections for i in [*s.claims, *s.tables]}
    assert kinds == {"fact", "calculated", "interpretation"}


def test_numbers_come_unchanged_from_the_agents(state, report):
    fundamental, risk = state["results"]["fundamental"], state["results"]["risk"]
    ratios = {row[0]: row[1] for row in section(report, "fundamental").tables[0].rows}
    margin = next(m for m in fundamental.metrics if m.key == "net_margin")
    assert ratios[margin.label] == f"{margin.value * 100:.1f}%" == "12.0%"
    assert section(report, "risk").claims[0].text == f"The risk score is {risk.risk_score} of 100 ({risk.risk_level})."
    parts = section(report, "risk").tables[1].rows
    assert len(parts) == len(risk.components)


def test_risk_factors_cite_the_agent_that_found_them(state, report):
    news_risk = next(c for c in section(report, "risk").claims if c.text.startswith("Unconfirmed reports"))
    cited = {s.url for s in report.sources if s.id in news_risk.sources}
    assert cited == {s.url for s in state["results"]["news"].sources}


def test_analyses_agree_on_price_and_return(state):
    technical, risk = state["results"]["technical"], state["results"]["risk"]
    period_return = next(m.value for m in risk.metrics if m.key == "period_return")
    assert risk.price == technical.price and risk.as_of == technical.as_of
    assert period_return == pytest.approx(technical.period_return)
    assert risk.chart.dates == technical.chart.dates


def test_each_news_story_cites_its_own_article(report):
    table = section(report, "news").tables[0]
    urls = {s.id: s for s in report.sources}
    for row in table.rows:
        source = urls[int(re.search(r"\[(\d+)\]", row[1]).group(1))]
        assert source.kind == "news" and row[1].startswith(source.title) and source.published_at


def test_missing_analysis_is_a_visible_gap():
    provider = FakeMarketProvider()
    provider.statements = lambda symbol: (_ for _ in ()).throw(ZeroDivisionError())
    state = final_state(provider)
    report = state["report"]
    assert section(report, "fundamental").status == "unavailable"
    assert any(g.startswith("Fundamental analysis: Unexpected ZeroDivisionError") for g in report.gaps)
    assert "Missing in this report: fundamental analysis" in report.summary.text
    assert report.quality.sections_complete == 5
    assert "Not available in this report" in render_markdown(report)
    assert render_pdf(report).startswith(b"%PDF")


def test_partial_request():
    report = final_state(agents=["technical"])["report"]
    assert section(report, "news").claims[0].text == "This analysis was not requested."
    assert section(report, "conflicts").status == "unavailable"


def test_no_report_without_any_analysis():
    state = final_state(ticker="NOSUCHCO")
    assert state["report"] is None and state["events"][-1].message == "0 of 4 analyses are available."


def test_report_error_keeps_the_analyses(monkeypatch):
    monkeypatch.setattr("app.agents.supervisor.graph.build_report", lambda *a: 1 / 0)
    state = final_state()
    assert state["report"] is None and state["runs"]["risk"].status == AgentStatus.SUCCESS
    assert any("could not be written" in e.message for e in state["events"])


# ---------- the summary and its checks ----------

FINDINGS = ["Infosys closed at 1,151.80 INR, a change of -12.5% over 1Y.", "The risk score is 37 of 100 (moderate)."]
GOOD_TEXT = "Infosys ended the period at 1,151.80 INR, down 12.5% over 1Y, and its risk score of 37 of 100 is moderate overall."


class FakeModel:
    name = "test-model"

    def __init__(self, *answers):
        self.answers, self.prompts = list(answers), []

    def complete(self, system, user):
        self.prompts.append(user)
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


def test_rules_write_the_summary_without_a_model():
    summary = write_summary(FINDINGS, None)
    assert summary.method == "rules" and summary.text == " ".join(FINDINGS)


def test_checked_model_text_is_used():
    summary = write_summary(FINDINGS, FakeModel(GOOD_TEXT))
    assert summary.method == "language_model" and summary.model == "test-model" and summary.text == GOOD_TEXT


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        (GOOD_TEXT.replace("12.5%", "15%"), "not in the findings: 15"),
        (GOOD_TEXT + " Revenue reached 20 billion.", "not in the findings: 20"),
        (GOOD_TEXT + " You should buy this stock.", "gives advice"),
        (GOOD_TEXT + " The price will certainly recover.", "gives advice or a promise"),
        ("Too short.", "characters"),
    ],
)
def test_invented_numbers_and_advice_are_rejected(text, reason):
    assert reason in " ".join(problems_in(text, FINDINGS))
    summary = write_summary(FINDINGS, FakeModel(text, text))
    assert summary.method == "rules" and reason in summary.note


def test_model_gets_one_chance_to_correct_itself():
    model = FakeModel(GOOD_TEXT.replace("37", "99"), GOOD_TEXT)
    assert write_summary(FINDINGS, model).method == "language_model"
    assert "99" in model.prompts[1] and "rejected" in model.prompts[1]


def test_model_outage_falls_back_to_rules():
    summary = write_summary(FINDINGS, FakeModel(llm.LanguageModelError("The language model did not answer")))
    assert summary.method == "rules" and "did not answer" in summary.note


def test_language_model_request_and_errors(monkeypatch):
    sent = {}

    @contextmanager
    def fake_open(request, timeout):
        sent.update(url=request.full_url, auth=request.get_header("Authorization"), body=json.loads(request.data))
        yield io.BytesIO(json.dumps({"choices": [{"message": {"content": " hello "}}]}).encode())

    monkeypatch.setattr(llm.urllib.request, "urlopen", fake_open)
    model = llm.ChatCompletionsModel("http://localhost:1234/v1/", "small", "secret")
    assert model.complete("sys", "user") == "hello"
    assert sent["url"] == "http://localhost:1234/v1/chat/completions" and sent["auth"] == "Bearer secret"
    assert [m["role"] for m in sent["body"]["messages"]] == ["system", "user"]

    monkeypatch.setattr(llm.urllib.request, "urlopen", lambda *a, **k: 1 / 0)
    with pytest.raises(llm.LanguageModelError) as error:
        model.complete("sys", "user")
    assert "secret" not in str(error.value)


# ---------- files ----------


def test_markdown_has_every_part(report):
    text = render_markdown(report)
    for heading in ["Executive summary", "Company overview", "Fundamental analysis", "Technical analysis", "News and sentiment",
                    "Risk assessment", "Conflicting findings", "Data limitations and uncertainty", "Sources"]:
        assert f"\n## {heading}\n" in text
    assert "**FACT**" in text and "**CALCULATED**" in text and "**INTERPRETATION**" in text
    tables = [line for line in text.splitlines() if line.startswith("|")]
    assert tables and all(line.endswith("|") for line in tables)


HOSTILE = "Infosys | profit <script>alert(1)</script> [x](javascript:1) & \u20b9500 \u0939\u093f\u0928\u094d\u0926\u0940"


def test_hostile_headline_cannot_break_the_files():
    provider = FakeMarketProvider()
    provider.news_override["INFY.NS"] = [story(HOSTILE, 0)]
    report = final_state(provider)["report"]
    text = render_markdown(report)
    row = next(line for line in text.splitlines() if "alert" in line and line.startswith("|"))
    assert len(re.findall(r"(?<!\\)\|", row)) == 5  # four cells
    assert "<script>" not in text.replace("\\<", "") and "[x](" not in text
    pdf_text = "".join(p.extract_text() for p in PdfReader(io.BytesIO(render_pdf(report))).pages)
    assert "INR 500" in pdf_text


def test_pdf_can_be_read_back(report):
    reader = PdfReader(io.BytesIO(render_pdf(report)))
    text = " ".join(" ".join(p.extract_text() for p in reader.pages).split())
    for part in ["Infosys Limited (INFY, NSE): research report", "Executive summary", "Risk assessment", "Sources", "Page 1",
                 "not investment advice", "50-day average"]:
        assert part in text, part
    assert len(reader.pages) >= 3
    links = [a.get_object()["/A"]["/URI"] for p in reader.pages for a in p.get("/Annots", [])]
    assert "https://finance.yahoo.com/quote/INFY.NS" in links


# ---------- API ----------


def run_task(client, headers):
    return client.post(f"{API}/research", headers=headers, json={"ticker": "INFY", "market": "NSE"}).json()["task_id"]


def test_report_endpoints(client, auth_headers, db_session):
    task_id = run_task(client, auth_headers)
    url = f"{API}/research/{task_id}"
    assert client.get(url, headers=auth_headers).json()["has_report"] is True
    body = client.get(f"{url}/report", headers=auth_headers).json()
    assert [s["key"] for s in body["sections"]] == SECTIONS

    markdown = client.get(f"{url}/report.md", headers=auth_headers)
    assert markdown.headers["content-type"].startswith("text/markdown")
    assert re.search(r'filename="INFY_NSE_\d{4}-\d\d-\d\d_research.md"', markdown.headers["content-disposition"])
    saved = db_session.query(ResearchReport).one()
    assert markdown.text == saved.report_content and saved.summary == body["summary"]["text"] and saved.limitations

    pdf = client.get(f"{url}/report.pdf", headers=auth_headers)
    assert pdf.headers["content-type"] == "application/pdf" and pdf.content.startswith(b"%PDF")


def test_reports_are_private(client, auth_headers):
    task_id = run_task(client, auth_headers)
    bob = auth_headers_for(client, "bob@example.com")
    for ending in ("report", "report.md", "report.pdf"):
        assert client.get(f"{API}/research/{task_id}/{ending}", headers=bob).status_code == 404
        assert client.get(f"{API}/research/{task_id}/{ending}").status_code == 401


def test_failed_task_has_no_report(client, auth_headers, fake_market):
    fake_market.unavailable = True
    task_id = run_task(client, auth_headers)
    assert client.get(f"{API}/research/{task_id}", headers=auth_headers).json()["has_report"] is False
    assert client.get(f"{API}/research/{task_id}/report.pdf", headers=auth_headers).status_code == 404
