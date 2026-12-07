import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.dependencies import CurrentUser, get_current_user, get_db
from app.main import app
from app.services import anomaly_service, detection_service


NOW = datetime(2026, 11, 25, 12, 0, tzinfo=timezone.utc)


class ScriptedCursor:
    def __init__(self, connection):
        self.connection = connection
        self.response = None
        self.query = None
        self.params = None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def execute(self, query, params=None):
        self.query = query
        self.params = params
        if not self.connection.responses:
            raise AssertionError(f"Unexpected query: {query}")
        self.response = self.connection.responses.pop(0)
        self.connection.executed.append((query, params))

    def fetchone(self):
        return self.response

    def fetchall(self):
        return self.response


class ScriptedConnection:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.executed = []

    def cursor(self, name=None):
        return ScriptedCursor(self)


class AccessCursor:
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
            self.connection.audit_entries.append(params)

    def fetchone(self):
        return self.result


class AccessConnection:
    def __init__(self, classification):
        self.classification = classification
        self.audit_entries = []
        self.classification_lookups = 0
        self.commits = 0

    def cursor(self, name=None):
        return AccessCursor(self)

    def commit(self):
        self.commits += 1


class NetworkBehaviorTests(unittest.TestCase):
    def test_aggregates_packet_tuple_and_paginates_without_duration(self):
        connection = ScriptedConnection(
            {"total": 2},
            {"packet_count": 9, "traffic_bytes": 2304},
            [
                {
                    "source_ip": "192.0.2.1",
                    "destination_ip": "198.51.100.8",
                    "source_port": 51000,
                    "destination_port": 443,
                    "protocol": "TCP",
                    "packet_count": 9,
                    "traffic_bytes": 2304,
                    "first_seen": NOW - timedelta(minutes=2),
                    "last_seen": NOW,
                }
            ],
        )

        result = anomaly_service.get_network_behavior(
            connection,
            ip_address="192.0.2.1",
            protocol="HTTPS",
            start_time=NOW - timedelta(hours=1),
            end_time=NOW,
            sort_by="traffic_bytes",
            sort_order="desc",
            page=2,
            page_size=1,
        )

        self.assertEqual(result["total"], 2)
        self.assertEqual(result["total_packets"], 9)
        self.assertEqual(result["total_traffic_bytes"], 2304)
        self.assertEqual(result["items"][0]["protocol"], "HTTPS")
        self.assertEqual(result["items"][0]["packet_count"], 9)
        self.assertEqual(result["items"][0]["source_port"], 51000)
        self.assertIsNone(result["duration"])
        self.assertIn("LIMIT %s OFFSET %s", connection.executed[2][0])
        self.assertIn("(source_ip = %s OR destination_ip = %s)", connection.executed[0][0])

    def test_invalid_time_order_is_rejected(self):
        with self.assertRaises(HTTPException) as context:
            anomaly_service.get_network_behavior(
                ScriptedConnection(),
                start_time=NOW,
                end_time=NOW - timedelta(minutes=1),
            )
        self.assertEqual(getattr(context.exception, "status_code", None), 422)


class SuspiciousDetectionTests(unittest.TestCase):
    def test_new_source_ip_uses_historical_rows_and_first_seen(self):
        connection = ScriptedConnection(
            {"historical_packet_count": 12},
            [
                {
                    "source_ip": "203.0.113.17",
                    "packet_count": 4,
                    "traffic_bytes": 800,
                    "first_seen": NOW - timedelta(minutes=3),
                    "last_seen": NOW,
                }
            ],
        )
        signals, history = anomaly_service._new_source_signals(
            connection,
            (NOW - timedelta(hours=1), NOW),
        )

        self.assertTrue(history["available"])
        self.assertEqual(len(signals), 1)
        self.assertEqual(signals[0]["kind"], "new_source_ip")
        self.assertEqual(signals[0]["detected_at"], NOW - timedelta(minutes=3))
        self.assertIn("NOT EXISTS", connection.executed[1][0])

    def test_new_source_is_not_claimed_without_historical_data(self):
        connection = ScriptedConnection({"historical_packet_count": 0})
        signals, history = anomaly_service._new_source_signals(
            connection,
            (NOW - timedelta(hours=1), NOW),
        )

        self.assertEqual(signals, [])
        self.assertFalse(history["available"])
        self.assertIn("cannot be established", history["reason"])

    def test_existing_detection_alerts_are_reused(self):
        connection = ScriptedConnection(
            [
                {
                    "id": 8,
                    "rule_name": "Port Concentration",
                    "severity": "medium",
                    "status": "open",
                    "source_ip": "203.0.113.17",
                    "destination_ip": "198.51.100.9",
                    "capture_source": "live_capture",
                    "capture_id": "capture-1",
                    "observed_count": 22,
                    "threshold_value": 20,
                    "window_seconds": 60,
                    "explanation": "Existing detector explanation.",
                    "detected_at": NOW,
                }
            ]
        )
        signals, truncated = anomaly_service._existing_alert_signals(
            connection, (NOW - timedelta(hours=1), NOW)
        )

        self.assertFalse(truncated)
        self.assertEqual(signals[0]["kind"], "network_alert")
        self.assertEqual(signals[0]["reason"], "Existing detector explanation.")
        self.assertEqual(signals[0]["evidence"]["threshold_value"], 20)
        self.assertEqual(
            anomaly_service.classify_activity(signals[0])["classification"],
            "Medium",
        )

    def test_existing_alerts_respect_capture_source_filter(self):
        connection = ScriptedConnection([])
        anomaly_service._existing_alert_signals(
            connection,
            (NOW - timedelta(hours=1), NOW),
            capture_source="live_capture",
        )

        query, params = connection.executed[0]
        self.assertIn("capture_source = %s", query)
        self.assertEqual(params, [NOW - timedelta(hours=1), NOW, "live_capture", 1001])

    def test_existing_high_volume_and_port_rules_remain_in_use(self):
        connection = ScriptedConnection(
            {"latest": NOW},
            [{"source_ip": "203.0.113.17", "observed_count": 600}],
            [{"source_ip": "203.0.113.17", "observed_count": 25}],
            {"destination_ip": "198.51.100.8"},
            {"destination_ip": "198.51.100.8"},
        )
        with patch.object(
            detection_service,
            "_create_alert_if_not_recent",
            side_effect=[
                {"rule_name": "High Packet Volume"},
                {"rule_name": "Port Concentration"},
            ],
        ) as create_alert:
            result = detection_service.evaluate_packets(
                connection, capture_source="live_capture"
            )

        self.assertEqual(result["created_count"], 2)
        self.assertEqual(
            [call.args[1] for call in create_alert.call_args_list],
            ["High Packet Volume", "Port Concentration"],
        )

    def test_repeated_failed_login_detection_uses_audit_scope_and_threshold(self):
        user = CurrentUser(
            20, "admin", "", "", "active", ["administrator"], set(), "Restricted"
        )
        connection = ScriptedConnection(
            [
                {
                    "ip_address": "203.0.113.17",
                    "failed_attempts": 6,
                    "first_detected_at": NOW - timedelta(minutes=3),
                    "last_detected_at": NOW,
                }
            ]
        )
        with patch.object(anomaly_service, "_actor_scope", return_value=None):
            signals, truncated = anomaly_service._failed_login_signals(
                connection, user, (NOW - timedelta(hours=1), NOW)
            )

        self.assertFalse(truncated)
        self.assertEqual(signals[0]["kind"], "repeated_failed_login")
        self.assertEqual(
            signals[0]["evidence"]["failed_attempts_in_five_minutes"], 6
        )
        self.assertIn("action = 'auth.login'", connection.executed[0][0])
        self.assertIn("RANGE BETWEEN INTERVAL '5 minutes'", connection.executed[0][0])

    def test_failed_login_query_applies_team_actor_scope(self):
        user = CurrentUser(
            21, "lead", "", "", "active", ["team_lead"], {"audit.view"}, "Confidential"
        )
        connection = ScriptedConnection([])
        with patch.object(anomaly_service, "_actor_scope", return_value=[21, 22]):
            anomaly_service._failed_login_signals(
                connection, user, (NOW - timedelta(hours=1), NOW)
            )

        query, params = connection.executed[0]
        self.assertIn("actor_user_id = ANY(%s)", query)
        self.assertIn([21, 22], params)

    def test_clearance_denial_is_detected_from_stage_one_audit(self):
        connection = ScriptedConnection(
            [
                {
                    "id": 31,
                    "target_id": "users.administration",
                    "details": {
                        "required_classification": "Restricted",
                        "user_clearance": "Internal",
                        "reason": "insufficient_clearance",
                    },
                    "ip_address": "203.0.113.17",
                    "timestamp": NOW,
                }
            ]
        )
        user = CurrentUser(
            22, "admin", "", "", "active", ["administrator"], set(), "Restricted"
        )
        with patch.object(anomaly_service, "_actor_scope", return_value=None):
            signals, truncated = anomaly_service._clearance_violation_signals(
                connection, user, (NOW - timedelta(hours=1), NOW)
            )

        self.assertFalse(truncated)
        self.assertEqual(signals[0]["kind"], "clearance_violation")
        self.assertIn("Restricted", signals[0]["reason"])
        self.assertIn("security.clearance_access_denied", connection.executed[0][0])


class PatternRecognitionTests(unittest.TestCase):
    def _pattern_row(self, packet_count, traffic_bytes, active_windows=None):
        row = {
            "source_ip": "192.0.2.4",
            "destination_ip": "198.51.100.7",
            "source_port": 50000,
            "destination_port": 443,
            "protocol": "TCP",
            "packet_count": packet_count,
            "traffic_bytes": traffic_bytes,
            "first_seen": NOW - timedelta(days=2),
            "last_seen": NOW,
        }
        if active_windows is not None:
            row["active_windows"] = active_windows
        return row

    def _chart_aggregate_responses(self):
        return [
            [
                {"protocol_family": "TCP", "packet_count": 10},
                {"protocol_family": "Other", "packet_count": 2},
            ],
            [{
                "source_ip": "192.0.2.4",
                "destination_ip": "198.51.100.7",
                "packet_count": 10,
                "protocols": "TCP",
                "first_seen": NOW - timedelta(minutes=5),
                "last_seen": NOW,
            }],
            [{"bucket": NOW, "packet_count": 10}],
            [{
                "source_ip": "192.0.2.4",
                "destination_ip": "198.51.100.7",
                "packet_count": 16,
                "current_packet_count": 10,
                "historical_packet_count": 6,
                "historical_active_windows": 3,
                "protocols": "TCP",
            }],
        ]

    def test_recurring_transfer_and_baseline_comparison(self):
        current = self._pattern_row(10, 1000)
        historical = self._pattern_row(6, 600, active_windows=3)
        connection = ScriptedConnection(
            {"observed_windows": 3},
            [current],
            [historical],
            [{"value": "192.0.2.4", "packet_count": 10, "traffic_bytes": 1000,
              "first_seen": NOW, "last_seen": NOW}],
            [{"value": "198.51.100.7", "packet_count": 10, "traffic_bytes": 1000,
              "first_seen": NOW, "last_seen": NOW}],
            [{"value": 443, "packet_count": 10, "traffic_bytes": 1000,
              "first_seen": NOW, "last_seen": NOW}],
            [{"protocol": "TCP", "source_port": 50000, "destination_port": 443,
              "packet_count": 10, "traffic_bytes": 1000}],
            *self._chart_aggregate_responses(),
        )

        result = anomaly_service.get_patterns(
            connection,
            start_time=NOW - timedelta(hours=1),
            end_time=NOW,
            history_windows=7,
            top_n=5,
        )

        self.assertEqual(result["status"], "available")
        self.assertEqual(result["patterns"][0]["historical_active_windows"], 3)
        self.assertTrue(result["patterns"][0]["recurring"])
        self.assertEqual(result["patterns"][0]["baseline_comparison"], "above_baseline")
        self.assertEqual(result["frequent_destination_ports"][0]["value"], 443)
        self.assertEqual(result["frequent_protocols"][0]["protocol"], "HTTPS")
        self.assertEqual(result["protocol_distribution"][0]["protocol"], "TCP")
        self.assertEqual(result["protocol_distribution"][0]["packet_count"], 10)
        self.assertEqual(result["protocol_distribution"][3]["packet_count"], 2)
        self.assertEqual(result["communication_flows"][0]["packet_count"], 10)
        self.assertEqual(result["packet_trend"]["items"][0]["packet_count"], 10)
        self.assertEqual(result["repeated_communications"][0]["historical_active_windows"], 3)
        self.assertIn("HAVING COUNT(*) > 1", connection.executed[-1][0])
        self.assertEqual(connection.executed[-1][1][-1], 6)

    def test_insufficient_historical_windows_are_reported(self):
        current = self._pattern_row(2, 200)
        connection = ScriptedConnection(
            {"observed_windows": 2},
            [current],
            [],
            [],
            [],
            [],
            [],
            *[[], [], [], []],
        )
        result = anomaly_service.get_patterns(
            connection,
            start_time=NOW - timedelta(hours=1),
            end_time=NOW,
            history_windows=7,
            top_n=5,
        )

        self.assertEqual(result["status"], "insufficient_history")
        self.assertFalse(result["baseline"]["available"])
        self.assertEqual(
            result["patterns"][0]["baseline_comparison"],
            "insufficient_history",
        )

    def test_no_packet_data_returns_empty_chart_series(self):
        result = anomaly_service.get_patterns(
            ScriptedConnection({"latest": None}),
            window_hours=24,
            history_windows=7,
        )

        self.assertEqual(result["status"], "no_data")
        self.assertIn("Network Traffic tab", result["reason"])
        self.assertEqual(result["communication_flows"], [])
        self.assertEqual(result["protocol_distribution"], [])
        self.assertEqual(result["packet_trend"], [])
        self.assertEqual(result["repeated_communications"], [])


class ClassificationTests(unittest.TestCase):
    def _signal(self, kind, **values):
        signal = {
            "kind": kind,
            "source_ip": "203.0.113.50",
            "detected_at": NOW,
            "evidence": {},
        }
        signal.update(values)
        return signal

    def test_all_five_classes_have_reasons_actions_and_false_positive_notes(self):
        cases = [
            (
                self._signal(
                    "network_alert",
                    severity="high",
                    rule_name="High Packet Volume",
                ),
                [],
                "High",
            ),
            (
                self._signal(
                    "network_alert",
                    severity="medium",
                    rule_name="Port Concentration",
                ),
                [],
                "Medium",
            ),
            (
                self._signal(
                    "new_source_ip",
                    source_ip="8.8.8.8",
                ),
                [],
                "Low",
            ),
            (
                self._signal(
                    "new_source_ip",
                    source_ip="192.168.10.5",
                ),
                [],
                "Benign",
            ),
            (
                self._signal(
                    "network_alert",
                    severity="high",
                    rule_name="High Packet Volume",
                ),
                [
                    self._signal(
                        "network_alert",
                        severity="medium",
                        rule_name="Port Concentration",
                    ),
                    self._signal("clearance_violation"),
                ],
                "Critical",
            ),
        ]
        for signal, related, expected in cases:
            with self.subTest(classification=expected):
                result = anomaly_service.classify_activity(
                    signal, [signal] + related if related else [signal]
                )
                self.assertEqual(result["classification"], expected)
                self.assertTrue(result["classification_reason"])
                self.assertTrue(result["recommended_action"])
                self.assertTrue(result["possible_false_positive"])
                self.assertTrue(result["false_positive_note"])
                self.assertIn("not a confirmed attack", result["interpretation"])

    def test_failed_login_and_clearance_repeat_rules_have_distinct_levels(self):
        login = self._signal(
            "repeated_failed_login",
            evidence={"failed_attempts_in_five_minutes": 10},
        )
        self.assertEqual(
            anomaly_service.classify_activity(login)["classification"], "High"
        )

        denial = self._signal("clearance_violation")
        related = [denial] * anomaly_service.HIGH_CLEARANCE_DENIAL_THRESHOLD
        self.assertEqual(
            anomaly_service.classify_activity(denial, related)["classification"],
            "High",
        )

    def test_benign_new_ip_requires_private_address_and_no_corroboration(self):
        internal = self._signal("new_source_ip", source_ip="10.0.0.4")
        documentation_range = self._signal(
            "new_source_ip", source_ip="203.0.113.50"
        )
        alert = self._signal(
            "network_alert",
            source_ip="10.0.0.4",
            severity="informational",
            rule_name="Informational Activity",
        )
        self.assertEqual(
            anomaly_service.classify_activity(internal, [internal])["classification"],
            "Benign",
        )
        self.assertEqual(
            anomaly_service.classify_activity(
                documentation_range, [documentation_range]
            )["classification"],
            "Low",
        )
        self.assertEqual(
            anomaly_service.classify_activity(internal, [internal, alert])["classification"],
            "Low",
        )


class AnomalyApiAuthorizationTests(unittest.TestCase):
    def tearDown(self):
        app.dependency_overrides.clear()

    def test_behavior_api_requires_clearance_in_addition_to_rbac(self):
        user = CurrentUser(
            41,
            "analyst",
            "",
            "",
            "active",
            ["security_analyst"],
            {"network.view"},
            "Public",
        )
        connection = AccessConnection("Internal")
        app.dependency_overrides[get_current_user] = lambda: user
        app.dependency_overrides[get_db] = lambda: connection

        response = TestClient(app).get("/api/v1/network/behavior")

        self.assertEqual(response.status_code, 403)
        self.assertEqual(len(connection.audit_entries), 1)
        self.assertEqual(connection.commits, 1)

    def test_behavior_api_enforces_rbac_before_clearance_lookup(self):
        user = CurrentUser(
            43,
            "analyst",
            "",
            "",
            "active",
            ["security_analyst"],
            set(),
            "Internal",
        )
        connection = AccessConnection("Internal")
        app.dependency_overrides[get_current_user] = lambda: user
        app.dependency_overrides[get_db] = lambda: connection

        response = TestClient(app).get("/api/v1/network/behavior")

        self.assertEqual(response.status_code, 403)
        self.assertEqual(len(connection.audit_entries), 1)
        self.assertEqual(connection.classification_lookups, 0)
        self.assertEqual(connection.commits, 1)

    def test_suspicious_activity_admin_is_restricted_for_full_audit_data(self):
        user = CurrentUser(
            42,
            "admin",
            "",
            "",
            "active",
            ["administrator"],
            set(),
            "Confidential",
        )
        connection = AccessConnection("Restricted")
        app.dependency_overrides[get_current_user] = lambda: user
        app.dependency_overrides[get_db] = lambda: connection

        response = TestClient(app).get("/api/v1/network/suspicious-activity")

        self.assertEqual(response.status_code, 403)
        self.assertEqual(len(connection.audit_entries), 1)
        self.assertEqual(connection.commits, 1)


if __name__ == "__main__":
    unittest.main()
