from fastapi import HTTPException, status

from ..dependencies import CurrentUser
from ..repositories import anomaly_report_repo, team_repo
from . import audit_service

REPORT_SUBMIT_PERMISSION = "anomaly.reports.submit"
REPORT_VIEW_PERMISSION = "anomaly.reports.view"
REPORT_REVIEW_PERMISSION = "anomaly.reports.review"
REPORT_OVERSIGHT_PERMISSION = "anomaly.reports.oversight"


def _serialize_report(row) -> dict:
    return {
        "id": row["id"],
        "title": row["title"],
        "description": row["description"],
        "source_ip": row["source_ip"],
        "destination_ip": row["destination_ip"],
        "related_anomaly_id": row["related_anomaly_id"],
        "related_alert_id": row["related_alert_id"],
        "severity": row["severity"],
        "status": row["status"],
        "reported_at": row["reported_at"].isoformat() if row["reported_at"] else None,
        "updated_at": row["updated_at"].isoformat() if row["updated_at"] else None,
        "reported_by_id": row["reported_by"],
        "reporter_username": row["reporter_username"],
        "reporter_full_name": row["reporter_full_name"],
        "team_id": row["team_id"],
        "team_name": row["team_name"],
        "decision": row["decision"],
        "decision_id": row["decision_id"],
        "decision_note": row["decision_note"],
        "decided_at": row["decided_at"].isoformat() if row["decided_at"] else None,
        "reviewer_user_id": row["reviewer_user_id"],
        "reviewer_username": row["reviewer_username"],
        "reviewer_full_name": row["reviewer_full_name"],
    }


def _audit_denial(
    conn,
    actor: CurrentUser,
    action: str,
    ip_address: str | None,
    report_id: int | None = None,
    team_id: int | None = None,
    reason: str = "not_authorized",
):
    audit_service.log(
        conn,
        actor_user_id=actor.id,
        action=action,
        target_type="anomaly_report",
        target_id=report_id if report_id is not None else team_id,
        status="failure",
        details={
            "report_id": report_id,
            "team_id": team_id,
            "reason": reason,
        },
        ip_address=ip_address,
    )
    conn.commit()


def _raise_denied(
    conn,
    actor: CurrentUser,
    action: str,
    ip_address: str | None,
    report_id: int | None = None,
    team_id: int | None = None,
    reason: str = "not_authorized",
    http_status: int = status.HTTP_404_NOT_FOUND,
    detail: str = "Report not found",
):
    _audit_denial(
        conn, actor, action, ip_address, report_id, team_id, reason
    )
    raise HTTPException(status_code=http_status, detail=detail)


def submit_report(conn, payload, actor: CurrentUser, ip_address: str | None):
    if (
        "security_analyst" not in actor.roles
        or REPORT_SUBMIT_PERMISSION not in actor.permissions
    ):
        _raise_denied(
            conn,
            actor,
            "anomaly.report.submission_denied",
            ip_address,
            team_id=payload.team_id,
            reason="missing_analyst_report_permission",
            http_status=status.HTTP_403_FORBIDDEN,
            detail="Only authorized Security Analysts may submit reports",
        )

    team = team_repo.get_team(conn, payload.team_id)
    if team is None:
        _raise_denied(
            conn,
            actor,
            "anomaly.report.submission_denied",
            ip_address,
            team_id=payload.team_id,
            reason="team_not_found",
            http_status=status.HTTP_404_NOT_FOUND,
            detail="Team not found",
        )
    if not team_repo.is_member(conn, payload.team_id, actor.id):
        _raise_denied(
            conn,
            actor,
            "anomaly.report.submission_denied",
            ip_address,
            team_id=payload.team_id,
            reason="analyst_not_team_member",
            http_status=status.HTTP_403_FORBIDDEN,
            detail="You may submit reports only for teams you belong to",
        )

    fields = payload.model_dump()
    alert_id = fields.get("related_alert_id")
    if alert_id is not None and not anomaly_report_repo.alert_exists(conn, alert_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Related alert not found",
        )

    row = anomaly_report_repo.create_report(conn, fields, actor, payload.team_id)
    if row is None:
        _raise_denied(
            conn,
            actor,
            "anomaly.report.submission_denied",
            ip_address,
            team_id=payload.team_id,
            reason="membership_changed_during_submission",
            http_status=status.HTTP_403_FORBIDDEN,
            detail="You may submit reports only for teams you belong to",
        )

    audit_service.log(
        conn,
        actor_user_id=actor.id,
        action="anomaly.report.submitted",
        target_type="anomaly_report",
        target_id=row["id"],
        details={
            "report_id": row["id"],
            "team_id": row["team_id"],
            "severity": row["severity"],
            "related_anomaly_id": row["related_anomaly_id"],
            "related_alert_id": row["related_alert_id"],
        },
        ip_address=ip_address,
    )
    conn.commit()
    return _serialize_report(row)


def list_reports(
    conn,
    actor: CurrentUser,
    team_id: int | None,
    status_filter: str | None,
    page: int,
    page_size: int,
    ip_address: str | None,
):
    if (
        "administrator" in actor.roles
        and REPORT_OVERSIGHT_PERMISSION in actor.permissions
    ):
        rows, total = anomaly_report_repo.list_all_reports(
            conn, team_id, status_filter, page, page_size
        )
    elif (
        "team_lead" in actor.roles
        and REPORT_VIEW_PERMISSION in actor.permissions
    ):
        if team_id is not None:
            team = team_repo.get_team(conn, team_id)
            if team is None or team["lead_user_id"] != actor.id:
                _raise_denied(
                    conn,
                    actor,
                    "anomaly.report.access_denied",
                    ip_address,
                    team_id=team_id,
                    reason="team_not_led_by_actor",
                    http_status=status.HTTP_403_FORBIDDEN,
                    detail="You may view reports only for teams you lead",
                )
        rows, total = anomaly_report_repo.list_reports_for_team_lead(
            conn, actor.id, team_id, status_filter, page, page_size
        )
    elif (
        "security_analyst" in actor.roles
        and REPORT_VIEW_PERMISSION in actor.permissions
    ):
        if team_id is not None and not team_repo.is_member(conn, team_id, actor.id):
            _raise_denied(
                conn,
                actor,
                "anomaly.report.access_denied",
                ip_address,
                team_id=team_id,
                reason="analyst_not_team_member",
                http_status=status.HTTP_403_FORBIDDEN,
                detail="You may list reports only for teams you belong to",
            )
        rows, total = anomaly_report_repo.list_reports_for_reporter(
            conn, actor.id, team_id, status_filter, page, page_size
        )
    else:
        _raise_denied(
            conn,
            actor,
            "anomaly.report.access_denied",
            ip_address,
            team_id=team_id,
            reason="missing_report_view_permission",
            http_status=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to view these reports",
        )

    return {
        "items": [_serialize_report(row) for row in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


def get_report(
    conn, report_id: int, actor: CurrentUser, ip_address: str | None
):
    row = anomaly_report_repo.get_report(conn, report_id)
    if row is None:
        _raise_denied(
            conn,
            actor,
            "anomaly.report.access_denied",
            ip_address,
            report_id=report_id,
            reason="report_not_found",
        )

    allowed = (
        "administrator" in actor.roles
        and REPORT_OVERSIGHT_PERMISSION in actor.permissions
    )
    if (
        "security_analyst" in actor.roles
        and REPORT_VIEW_PERMISSION in actor.permissions
        and row["reported_by"] == actor.id
    ):
        allowed = True
    if (
        "team_lead" in actor.roles
        and REPORT_VIEW_PERMISSION in actor.permissions
        and row["team_id"] is not None
    ):
        team = team_repo.get_team(conn, row["team_id"])
        if team is not None and team["lead_user_id"] == actor.id:
            allowed = True
    if not allowed:
        _raise_denied(
            conn,
            actor,
            "anomaly.report.access_denied",
            ip_address,
            report_id=report_id,
            team_id=row["team_id"],
            reason="report_outside_actor_scope",
        )
    return _serialize_report(row)


def decide_report(
    conn,
    report_id: int,
    decision: str,
    decision_note: str | None,
    actor: CurrentUser,
    ip_address: str | None,
):
    if decision not in {"take_action", "dismiss"}:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Unsupported report decision",
        )
    if (
        "team_lead" not in actor.roles
        or REPORT_REVIEW_PERMISSION not in actor.permissions
    ):
        _raise_denied(
            conn,
            actor,
            "anomaly.report.decision_denied",
            ip_address,
            report_id=report_id,
            reason="missing_team_lead_review_permission",
            http_status=status.HTTP_403_FORBIDDEN,
            detail="Only the responsible Team Lead may decide this report",
        )
    if decision == "dismiss" and not (decision_note and decision_note.strip()):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="A dismissal reason is required",
        )

    initial = anomaly_report_repo.get_report(conn, report_id)
    if initial is None:
        _raise_denied(
            conn,
            actor,
            "anomaly.report.decision_denied",
            ip_address,
            report_id=report_id,
            reason="report_not_found",
        )

    team = (
        team_repo.get_team_for_update(conn, initial["team_id"])
        if initial["team_id"] is not None
        else None
    )
    if team is None or team["lead_user_id"] != actor.id:
        _raise_denied(
            conn,
            actor,
            "anomaly.report.decision_denied",
            ip_address,
            report_id=report_id,
            team_id=initial["team_id"],
            reason="team_not_led_by_actor",
            http_status=status.HTTP_403_FORBIDDEN,
            detail="Only the Team Lead responsible for this report may decide it",
        )

    row = anomaly_report_repo.get_report_for_update(conn, report_id)
    if row is None:
        _raise_denied(
            conn,
            actor,
            "anomaly.report.decision_denied",
            ip_address,
            report_id=report_id,
            reason="report_not_found",
        )
    if row["team_id"] != initial["team_id"]:
        _raise_denied(
            conn,
            actor,
            "anomaly.report.decision_denied",
            ip_address,
            report_id=report_id,
            team_id=row["team_id"],
            reason="report_team_changed_during_review",
            http_status=status.HTTP_403_FORBIDDEN,
            detail="Only the Team Lead responsible for this report may decide it",
        )

    if row["status"] != "submitted":
        _audit_denial(
            conn,
            actor,
            "anomaly.report.decision_conflict",
            ip_address,
            report_id,
            row["team_id"],
            reason="report_already_decided",
        )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This report already has a decision",
        )

    updated = anomaly_report_repo.record_decision(
        conn,
        report_id,
        row["team_id"],
        row["team_name"],
        actor,
        decision,
        decision_note.strip() if decision_note else None,
    )
    if updated is None:
        _audit_denial(
            conn,
            actor,
            "anomaly.report.decision_conflict",
            ip_address,
            report_id,
            row["team_id"],
            reason="report_already_decided",
        )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This report already has a decision",
        )

    details = {
        "report_id": report_id,
        "team_id": row["team_id"],
        "decision": decision,
    }
    audit_service.log(
        conn,
        actor_user_id=actor.id,
        action="anomaly.report.reviewed",
        target_type="anomaly_report",
        target_id=report_id,
        details=details,
        ip_address=ip_address,
    )
    audit_service.log(
        conn,
        actor_user_id=actor.id,
        action=f"anomaly.report.{decision}",
        target_type="anomaly_report",
        target_id=report_id,
        details=details,
        ip_address=ip_address,
    )
    conn.commit()
    return _serialize_report(updated)
