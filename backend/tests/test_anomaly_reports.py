import unittest
from datetime import datetime, timezone
from unittest.mock import patch

from fastapi import HTTPException
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.dependencies import CurrentUser, get_current_user, get_db
from app.main import app
from app.models.schemas import (
    ReportDismiss,
    SuspiciousActivityReportCreate,
)
from app.services import anomaly_report_service


NOW = datetime(2026, 11, 25, 12, 0, tzinfo=timezone.utc)


def report_row(**overrides):
    row = {
        "id": 71,
        "title": "Unusual outbound traffic",
        "description": "Review repeated transfers to an unfamiliar destination.",
        "source_ip": "10.1.2.3",
        "destination_ip": "198.51.100.22",
        "related_anomaly_id": "new-source:10.1.2.3",
        "related_alert_id": None,
        "severity": "Medium",
        "status": "submitted",
        "reported_by": 12,
        "reporter_username": "analyst",
        "reporter_full_name": "Security Analyst",
        "team_id": 5,
        "team_name": "Blue Team",
        "reported_at": NOW,
        "updated_at": NOW,
        "decision_id": None,
        "decision": None,
        "decision_note": None,
        "decided_at": None,
        "reviewer_user_id": None,
        "reviewer_username": None,
        "reviewer_full_name": None,
    }
    row.update(overrides)
    return row


def analyst_user(permissions=None):
    return CurrentUser(
        12,
        "analyst",
        "analyst@example.test",
        "Security Analyst",
        "active",
        ["security_analyst"],
        set(
            permissions
            if permissions is not None
            else {"anomaly.reports.submit", "anomaly.reports.view"}
        ),
        "Confidential",
    )


def lead_user(permissions=None):
    return CurrentUser(
        23,
        "lead",
        "lead@example.test",
        "Team Lead",
        "active",
        ["team_lead"],
        set(
            permissions
            if permissions is not None
            else {"anomaly.reports.view", "anomaly.reports.review"}
        ),
        "Confidential",
    )


class ReportServiceTests(unittest.TestCase):
    def setUp(self):
        self.conn = type(
            "Connection",
            (),
            {"commits": 0, "commit": lambda conn: setattr(conn, "commits", conn.commits + 1)},
        )()
        self.audit = patch.object(anomaly_report_service.audit_service, "log")
        self.audit_log = self.audit.start()
        self.addCleanup(self.audit.stop)

    def tearDown(self):
        app.dependency_overrides.clear()

    def test_successful_analyst_submission_records_report_and_audit(self):
        payload = SuspiciousActivityReportCreate(
            title="  Unusual outbound traffic ",
            description=" Review repeated transfers to an unfamiliar destination. ",
            team_id=5,
            source_ip="10.1.2.3",
            destination_ip="198.51.100.22",
            related_anomaly_id="new-source:10.1.2.3",
            severity="Medium",
        )
        with (
            patch.object(
                anomaly_report_service.team_repo,
                "get_team",
                return_value={"id": 5, "team_name": "Blue Team"},
            ),
            patch.object(anomaly_report_service.team_repo, "is_member", return_value=True),
            patch.object(
                anomaly_report_service.anomaly_report_repo,
                "create_report",
                return_value=report_row(),
            ) as create_report,
        ):
            result = anomaly_report_service.submit_report(
                self.conn, payload, analyst_user(), "192.0.2.10"
            )

        self.assertEqual(result["status"], "submitted")
        self.assertEqual(result["team_id"], 5)
        self.assertEqual(result["reported_by_id"], 12)
        self.assertEqual(create_report.call_args.args[1]["title"], "Unusual outbound traffic")
        self.assertEqual(self.audit_log.call_args.kwargs["action"], "anomaly.report.submitted")
        self.assertEqual(self.audit_log.call_args.kwargs["target_id"], 71)
        self.assertEqual(self.conn.commits, 1)

    def test_analyst_cannot_submit_for_nonmember_team(self):
        payload = SuspiciousActivityReportCreate(
            title="Suspicious connection",
            description="Investigate the connection.",
            team_id=8,
            severity="Low",
        )
        with (
            patch.object(
                anomaly_report_service.team_repo,
                "get_team",
                return_value={"id": 8, "team_name": "Red Team"},
            ),
            patch.object(anomaly_report_service.team_repo, "is_member", return_value=False),
            patch.object(anomaly_report_service.anomaly_report_repo, "create_report") as create_report,
        ):
            with self.assertRaises(HTTPException) as context:
                anomaly_report_service.submit_report(
                    self.conn, payload, analyst_user(), "192.0.2.10"
                )

        self.assertEqual(context.exception.status_code, 403)
        self.assertEqual(
            self.audit_log.call_args.kwargs["action"],
            "anomaly.report.submission_denied",
        )
        self.assertEqual(self.audit_log.call_args.kwargs["details"]["team_id"], 8)
        create_report.assert_not_called()

    def test_submit_requires_the_explicit_analyst_permission(self):
        payload = SuspiciousActivityReportCreate(
            title="Suspicious connection",
            description="Investigate the connection.",
            team_id=5,
            severity="Low",
        )
        with self.assertRaises(HTTPException) as context:
            anomaly_report_service.submit_report(
                self.conn, payload, analyst_user(permissions=[]), None
            )
        self.assertEqual(context.exception.status_code, 403)
        self.assertEqual(self.audit_log.call_args.kwargs["details"]["team_id"], 5)

    def test_team_lead_cannot_list_reports_for_unled_team(self):
        with patch.object(
            anomaly_report_service.team_repo,
            "get_team",
            return_value={"id": 8, "lead_user_id": 99},
        ):
            with self.assertRaises(HTTPException) as context:
                anomaly_report_service.list_reports(
                    self.conn, lead_user(), 8, None, 1, 50, None
                )
        self.assertEqual(context.exception.status_code, 403)
        self.assertEqual(
            self.audit_log.call_args.kwargs["details"]["team_id"], 8
        )

    def test_analyst_listing_is_scoped_to_their_own_submissions(self):
        with patch.object(
            anomaly_report_service.anomaly_report_repo,
            "list_reports_for_reporter",
            return_value=([report_row()], 1),
        ) as list_reports:
            result = anomaly_report_service.list_reports(
                self.conn, analyst_user(), None, None, 1, 50, None
            )

        self.assertEqual(result["total"], 1)
        self.assertEqual(result["items"][0]["reported_by_id"], 12)
        self.assertEqual(list_reports.call_args.args[1], 12)

    def test_team_lead_listing_is_scoped_to_teams_they_lead(self):
        with patch.object(
            anomaly_report_service.anomaly_report_repo,
            "list_reports_for_team_lead",
            return_value=([report_row()], 1),
        ) as list_reports:
            result = anomaly_report_service.list_reports(
                self.conn, lead_user(), None, "submitted", 1, 50, None
            )

        self.assertEqual(result["total"], 1)
        self.assertEqual(list_reports.call_args.args[1], 23)

    def test_take_action_records_decision_and_both_audit_events(self):
        updated = report_row(
            status="action_required",
            decision_id=91,
            decision="take_action",
            decision_note="Contain after validation.",
            decided_at=NOW,
            reviewer_user_id=23,
            reviewer_username="lead",
            reviewer_full_name="Team Lead",
        )
        with (
            patch.object(
                anomaly_report_service.anomaly_report_repo,
                "get_report",
                return_value=report_row(),
            ),
            patch.object(
                anomaly_report_service.anomaly_report_repo,
                "get_report_for_update",
                return_value=report_row(),
            ),
            patch.object(
                anomaly_report_service.team_repo,
                "get_team_for_update",
                return_value={"id": 5, "lead_user_id": 23, "team_name": "Blue Team"},
            ),
            patch.object(
                anomaly_report_service.anomaly_report_repo,
                "record_decision",
                return_value=updated,
            ) as record_decision,
        ):
            result = anomaly_report_service.decide_report(
                self.conn,
                71,
                "take_action",
                "Contain after validation.",
                lead_user(),
                "192.0.2.11",
            )

        self.assertEqual(result["status"], "action_required")
        self.assertEqual(result["decision"], "take_action")
        self.assertEqual(record_decision.call_args.args[1:3], (71, 5))
        self.assertEqual(self.audit_log.call_count, 2)
        self.assertEqual(
            [call.kwargs["action"] for call in self.audit_log.call_args_list],
            ["anomaly.report.reviewed", "anomaly.report.take_action"],
        )
        self.assertEqual(self.conn.commits, 1)

    def test_dismiss_requires_reason_and_records_decision(self):
        with self.assertRaises(ValidationError):
            ReportDismiss(reason="   ")

        updated = report_row(
            status="dismissed",
            decision_id=92,
            decision="dismiss",
            decision_note="Expected scanner activity.",
            decided_at=NOW,
            reviewer_user_id=23,
            reviewer_username="lead",
            reviewer_full_name="Team Lead",
        )
        with (
            patch.object(
                anomaly_report_service.anomaly_report_repo,
                "get_report",
                return_value=report_row(),
            ),
            patch.object(
                anomaly_report_service.anomaly_report_repo,
                "get_report_for_update",
                return_value=report_row(),
            ),
            patch.object(
                anomaly_report_service.team_repo,
                "get_team_for_update",
                return_value={"id": 5, "lead_user_id": 23, "team_name": "Blue Team"},
            ),
            patch.object(
                anomaly_report_service.anomaly_report_repo,
                "record_decision",
                return_value=updated,
            ) as record_decision,
        ):
            result = anomaly_report_service.decide_report(
                self.conn,
                71,
                "dismiss",
                " Expected scanner activity. ",
                lead_user(),
                None,
            )

        self.assertEqual(result["status"], "dismissed")
        self.assertEqual(result["decision"], "dismiss")
        self.assertEqual(
            record_decision.call_args.args[-1], "Expected scanner activity."
        )
        self.assertEqual(
            self.audit_log.call_args_list[-1].kwargs["action"],
            "anomaly.report.dismiss",
        )

    def test_only_responsible_lead_can_decide_report(self):
        with (
            patch.object(
                anomaly_report_service.anomaly_report_repo,
                "get_report",
                return_value=report_row(),
            ),
            patch.object(
                anomaly_report_service.anomaly_report_repo,
                "get_report_for_update",
                return_value=report_row(),
            ),
            patch.object(
                anomaly_report_service.team_repo,
                "get_team_for_update",
                return_value={"id": 5, "lead_user_id": 99},
            ),
            patch.object(anomaly_report_service.anomaly_report_repo, "record_decision") as record_decision,
        ):
            with self.assertRaises(HTTPException) as context:
                anomaly_report_service.decide_report(
                    self.conn, 71, "take_action", None, lead_user(), None
                )

        self.assertEqual(context.exception.status_code, 403)
        self.assertEqual(
            self.audit_log.call_args.kwargs["action"],
            "anomaly.report.decision_denied",
        )
        self.assertEqual(self.audit_log.call_args.kwargs["details"]["report_id"], 71)
        record_decision.assert_not_called()

    def test_unauthorized_report_access_is_audited_without_disclosure(self):
        with (
            patch.object(
                anomaly_report_service.anomaly_report_repo,
                "get_report",
                return_value=report_row(reported_by=99),
            ),
            patch.object(anomaly_report_service.team_repo, "get_team") as get_team,
        ):
            with self.assertRaises(HTTPException) as context:
                anomaly_report_service.get_report(
                    self.conn, 71, analyst_user(), "192.0.2.12"
                )

        self.assertEqual(context.exception.status_code, 404)
        self.assertEqual(
            self.audit_log.call_args.kwargs["action"],
            "anomaly.report.access_denied",
        )
        self.assertEqual(self.audit_log.call_args.kwargs["details"]["report_id"], 71)
        get_team.assert_not_called()

    def test_conflicting_decision_is_rejected_and_audited(self):
        with (
            patch.object(
                anomaly_report_service.anomaly_report_repo,
                "get_report",
                return_value=report_row(status="dismissed"),
            ),
            patch.object(
                anomaly_report_service.anomaly_report_repo,
                "get_report_for_update",
                return_value=report_row(status="dismissed"),
            ),
            patch.object(
                anomaly_report_service.team_repo,
                "get_team_for_update",
                return_value={"id": 5, "lead_user_id": 23},
            ),
            patch.object(anomaly_report_service.anomaly_report_repo, "record_decision") as record_decision,
        ):
            with self.assertRaises(HTTPException) as context:
                anomaly_report_service.decide_report(
                    self.conn, 71, "take_action", None, lead_user(), None
                )

        self.assertEqual(context.exception.status_code, 409)
        self.assertEqual(
            self.audit_log.call_args.kwargs["action"],
            "anomaly.report.decision_conflict",
        )
        record_decision.assert_not_called()

    def test_admin_requires_explicit_oversight_permission(self):
        admin = CurrentUser(
            1, "admin", "", "", "active", ["administrator"], set(), "Restricted"
        )
        with self.assertRaises(HTTPException) as context:
            anomaly_report_service.list_reports(
                self.conn, admin, None, None, 1, 50, None
            )
        self.assertEqual(context.exception.status_code, 403)
        self.assertEqual(
            self.audit_log.call_args.kwargs["details"]["reason"],
            "missing_report_view_permission",
        )

    def test_explicit_admin_oversight_is_read_only(self):
        admin = CurrentUser(
            1,
            "admin",
            "",
            "",
            "active",
            ["administrator"],
            {"anomaly.reports.oversight"},
            "Restricted",
        )
        with patch.object(
            anomaly_report_service.anomaly_report_repo,
            "list_all_reports",
            return_value=([report_row()], 1),
        ):
            result = anomaly_report_service.list_reports(
                self.conn, admin, None, None, 1, 50, None
            )
        self.assertEqual(result["total"], 1)

        with self.assertRaises(HTTPException) as context:
            anomaly_report_service.decide_report(
                self.conn, 71, "take_action", None, admin, None
            )
        self.assertEqual(context.exception.status_code, 403)

    def test_report_schema_rejects_invalid_ip_and_blank_text(self):
        with self.assertRaises(ValidationError):
            SuspiciousActivityReportCreate(
                title=" ",
                description="description",
                team_id=5,
                source_ip="not-an-ip",
                severity="Low",
            )


class ReportRouteAccessTests(unittest.TestCase):
    def tearDown(self):
        app.dependency_overrides.clear()

    def test_report_api_requires_clearance_and_audits_denial(self):
        user = analyst_user()
        user.clearance_level = "Internal"
        connection = RouteAccessConnection("Confidential")
        app.dependency_overrides[get_current_user] = lambda: user
        app.dependency_overrides[get_db] = lambda: connection

        response = TestClient(app).get("/api/v1/network/suspicious-reports")

        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            connection.audit_actions,
            [
                "security.clearance_access_denied",
                "anomaly.report.access_denied",
            ],
        )

    def test_report_api_enforces_stage_three_rbac(self):
        user = analyst_user(permissions=[])
        connection = RouteAccessConnection("Confidential")
        app.dependency_overrides[get_current_user] = lambda: user
        app.dependency_overrides[get_db] = lambda: connection

        response = TestClient(app).post(
            "/api/v1/network/suspicious-reports",
            json={
                "title": "Suspicious activity",
                "description": "Please review this connection.",
                "team_id": 5,
                "severity": "Low",
            },
        )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            connection.audit_actions,
            ["anomaly.report.submission_denied"],
        )
        self.assertEqual(connection.classification_lookups, 0)


class RouteAccessCursor:
    def __init__(self, connection):
        self.connection = connection
        self.result = None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def execute(self, query, params=None):
        if "FROM security_resource_classifications" in query:
            self.connection.classification_lookups += 1
            self.result = {"classification": self.connection.classification}
        elif "INSERT INTO audit_logs" in query:
            self.connection.audit_actions.append(params[1])

    def fetchone(self):
        return self.result


class RouteAccessConnection:
    def __init__(self, classification):
        self.classification = classification
        self.audit_actions = []
        self.classification_lookups = 0
        self.commits = 0

    def cursor(self, name=None):
        return RouteAccessCursor(self)

    def commit(self):
        self.commits += 1


if __name__ == "__main__":
    unittest.main()
