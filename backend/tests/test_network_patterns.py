import unittest
from datetime import datetime, timezone
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.dependencies import CurrentUser, get_current_user, get_db
from app.main import app
from app.services import network_service


class FakePatternCursor:
    def __init__(self, summary, query_rows):
        self.summary = summary
        self.query_rows = query_rows
        self.executions = []
        self.fetchall_index = 0

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def execute(self, query, params=None):
        self.executions.append((query, params))

    def fetchone(self):
        return self.summary

    def fetchall(self):
        rows = self.query_rows[self.fetchall_index]
        self.fetchall_index += 1
        return rows


class FakePatternConnection:
    def __init__(self, summary, query_rows):
        self.cursor_instance = FakePatternCursor(summary, query_rows)

    def cursor(self):
        return self.cursor_instance


class FakeClearanceCursor:
    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def execute(self, *_):
        pass

    def fetchone(self):
        return {"classification": "Internal"}


class FakeClearanceConnection:
    def cursor(self):
        return FakeClearanceCursor()

    def commit(self):
        pass


def pattern_rows():
    return [
        [
            {"protocol": "TCP", "packet_count": 3, "total_bytes": 2048},
            {"protocol": "ICMP", "packet_count": 1, "total_bytes": 64},
        ],
        [
            {"ip": "192.0.2.10", "source_packets": 3, "destination_packets": 1, "packet_count": 4},
        ],
        [
            {
                "timestamp": datetime(2025, 1, 2, 3, tzinfo=timezone.utc),
                "packet_count": 4,
                "traffic_bytes": 2112,
            },
        ],
        [
            {
                "source_ip": "192.0.2.10",
                "destination_ip": "198.51.100.8",
                "packet_count": 3,
                "total_bytes": 2048,
                "protocols": ["TCP"],
                "last_seen": datetime(2025, 1, 2, 3, tzinfo=timezone.utc),
            },
        ],
        [
            {
                "source_ip": "192.0.2.10",
                "destination_ip": "198.51.100.8",
                "packet_count": 3,
                "total_bytes": 2048,
                "protocols": ["TCP"],
                "last_seen": datetime(2025, 1, 2, 3, tzinfo=timezone.utc),
            },
        ],
    ]


class CommunicationPatternServiceTests(unittest.TestCase):
    def test_patterns_aggregate_stored_packet_metadata_and_bind_time_range(self):
        connection = FakePatternConnection(
            {"total_packets": 4, "total_bytes": 2112},
            pattern_rows(),
        )

        payload = network_service.get_communication_patterns(connection, 168, "hour")

        self.assertEqual(payload["data_source"], "public.network_packets")
        self.assertEqual(payload["total_packets"], 4)
        self.assertEqual(payload["total_bytes"], 2112)
        self.assertEqual(payload["protocols"][0]["packet_percentage"], 75)
        self.assertEqual(payload["top_ips"][0]["ip"], "192.0.2.10")
        self.assertEqual(payload["traffic_trend"][0]["packet_count"], 4)
        self.assertEqual(payload["flows"][0]["source_ip"], "192.0.2.10")
        self.assertEqual(payload["repeated_pairs"][0]["packet_count"], 3)

        for query, params in connection.cursor_instance.executions:
            self.assertIn("public.network_packets", query)
            self.assertNotIn("payload", query.lower())
            self.assertIsNotNone(params)
        protocol_query = connection.cursor_instance.executions[1][0]
        self.assertIn("LIKE 'ARP%%'", protocol_query)
        self.assertIn("LIKE 'TCP%%'", protocol_query)
        self.assertEqual(connection.cursor_instance.executions[0][1], [168])
        self.assertEqual(connection.cursor_instance.executions[3][1], ["hour", 168])
        self.assertEqual(connection.cursor_instance.executions[4][1], [168])
        self.assertIn("WHERE packet_count > 1", connection.cursor_instance.executions[5][0])

    def test_all_history_uses_real_aggregates_and_handles_empty_data(self):
        connection = FakePatternConnection(
            {"total_packets": 0, "total_bytes": 0},
            [[], [], [], [], []],
        )

        payload = network_service.get_communication_patterns(connection, None, "day")

        self.assertEqual(payload["window_hours"], None)
        self.assertEqual(payload["total_packets"], 0)
        self.assertEqual(payload["protocols"], [])
        self.assertEqual(payload["top_ips"], [])
        self.assertEqual(payload["traffic_trend"], [])
        self.assertEqual(payload["flows"], [])
        self.assertEqual(payload["repeated_pairs"], [])
        self.assertIsNone(connection.cursor_instance.executions[0][1])
        self.assertEqual(connection.cursor_instance.executions[3][1], ["day"])
        self.assertIsNone(connection.cursor_instance.executions[5][1])


class CommunicationPatternRouteTests(unittest.TestCase):
    def tearDown(self):
        app.dependency_overrides.clear()

    def test_patterns_route_allows_network_view_with_sufficient_clearance(self):
        user = CurrentUser(
            2,
            "lead",
            "",
            "",
            "active",
            ["team_lead"],
            {"network.view"},
            "Internal",
        )
        app.dependency_overrides[get_current_user] = lambda: user
        connection = FakeClearanceConnection()
        app.dependency_overrides[get_db] = lambda: connection
        expected = {
            "data_source": "public.network_packets",
            "window_hours": None,
            "total_packets": 0,
            "total_bytes": 0,
            "protocols": [],
            "top_ips": [],
            "traffic_trend": [],
            "flows": [],
            "repeated_pairs": [],
        }
        with patch(
            "app.routers.network.network_service.get_communication_patterns",
            return_value=expected,
        ) as service:
            response = TestClient(app).get("/api/v1/network/patterns")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), expected)
        service.assert_called_once_with(connection, None, "hour")

    def test_patterns_route_denies_user_without_view_permission(self):
        user = CurrentUser(
            3,
            "lead",
            "",
            "",
            "active",
            ["team_lead"],
            set(),
            "Internal",
        )
        app.dependency_overrides[get_current_user] = lambda: user
        app.dependency_overrides[get_db] = FakeClearanceConnection

        response = TestClient(app).get("/api/v1/network/patterns")

        self.assertEqual(response.status_code, 403)


if __name__ == "__main__":
    unittest.main()
