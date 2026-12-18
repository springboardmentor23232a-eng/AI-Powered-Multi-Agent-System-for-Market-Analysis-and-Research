"""Markdown for the 'Research process' section (Module 7): the request, what was understood, the plan and each step's outcome."""

import re


def _cell(text) -> str:
    return re.sub(r"\s+", " ", str(text if text not in (None, "") else "-")).replace("|", "/")


def _duration(ms) -> str:
    if ms is None:
        return "-"
    return f"{ms} ms" if ms < 1000 else f"{ms / 1000:.1f} s"


STATUS_TEXT = {"completed": "Finished", "completed_with_gaps": "Finished with gaps", "unavailable": "Not available", "failed": "Failed",
               "skipped": "Skipped", "not_needed": "Not needed for this request", "running": "In progress", "retrying": "Retrying", "pending": "Waiting"}
VALIDATION_TEXT = {"valid": "valid", "valid_with_gaps": "valid with gaps", "invalid": "invalid"}
ROLE_TEXT = {"always": "always", "requested": "requested", "supporting": "supporting (used by risk)", "not_needed": "-"}
SIM_TEXT = {"fail_once": "fails once (then recovers)", "fail_always": "fails on every attempt", "incomplete": "returns an incomplete result"}


def _attempt_line(label: str, a: dict) -> str:
    if a["outcome"] == "ok":
        return f"attempt {a['n']} succeeded"
    if a["outcome"] == "gaps":
        return f"attempt {a['n']} finished with gaps"
    kind = f" ({a['kind']} error: {a['error_type']})" if a.get("kind") else ""
    return f"attempt {a['n']} failed{kind}: {a.get('error') or 'unknown'}"


def process_section(process: dict | None) -> list[str]:
    lines = ["## Research process", ""]
    if not process:
        return lines + ["The research process was not recorded for this report.", ""]
    typed = re.sub(r"[*_`]", "", process["request_text"] or "").strip()
    lines.append(f"- **Request (as typed):** \"{typed}\"" if typed else "- **Request:** entered with the structured form (no free text)")
    if process["understood"]:
        lines.append("- **Understood:** " + "; ".join(process["understood"]))
    if process["assumptions"]:
        lines.append("- **Assumed (defaults used):** " + "; ".join(process["assumptions"]))
    if process["not_understood"]:
        lines.append("- **Not understood (left out):** " + "; ".join(process["not_understood"]))
    if process.get("simulated"):
        lines.append("- **Demo mode (simulated):** " + "; ".join(f"{k} {SIM_TEXT.get(v, v)}" for k, v in process["simulated"].items()) + " - simulated (demo mode)")
    if process.get("scope"):
        lines.append(f"- **Scope:** {process['scope']}")
    if process.get("report_note"):
        lines.append(f"- **Report status: {process['report_note']}**")
    lines += [f"- **Plan:** {process['plan_note']} Steps are run in this order by the Supervisor Agent, which gives each one to a specialised agent. "
              f"A step that fails with a temporary error is retried up to {process.get('max_retries', 0)} time(s); a permanent failure marks it not available.", ""]
    lines += ["| Step | Agent | Role | Status | Attempts | Validation | Duration | Summary |", "|---|---|---|---|---|---|---|---|"]
    for s in process["steps"]:
        status = STATUS_TEXT.get(s["status"], s["status"])
        if s["status"] == "not_needed":
            summary = s["reason"]
        elif s["step"] == "report" and s["status"] in ("running", "pending"):
            status, summary = "This report", "Built from the steps above"
        elif s["status"] in ("unavailable", "failed", "skipped"):
            summary = f"Not available: {s['error']}" if s["error"] else "Not available"
        else:
            summary = s["summary"]
        v = (s.get("validation") or {}).get("status")
        lines.append("| " + " | ".join(_cell(x) for x in (s["label"], s["agent"], ROLE_TEXT.get(s.get("role"), "required" if s["required"] else "optional"), status,
                                                              s["attempts"] or "-", VALIDATION_TEXT.get(v, "-"), _duration(s["duration_ms"]), summary)) + " |")
    notable = [s for s in process["steps"] if len(s.get("attempt_log") or []) > 1 or any(a["outcome"] not in ("ok", "running") for a in (s.get("attempt_log") or []))]
    if notable:
        lines += ["", "**Attempts and problems**", ""]
        for s in notable:
            lines.append(f"- **{s['label']}:** " + "; ".join(_attempt_line(s["label"], a) for a in s["attempt_log"] if a["outcome"] != "running") + ".")
        for s in process["steps"]:
            for i in (s.get("validation") or {}).get("issues", []):
                lines.append(f"- {s['label']} validation ({i['severity']}): {i['detail']}.")
    lines += ["", "**Note:** a step that is not available is left out of the findings; nothing is estimated or invented in its place.", ""]
    return lines
