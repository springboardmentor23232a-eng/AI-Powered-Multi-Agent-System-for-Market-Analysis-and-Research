import csv
import importlib.util
import io
import json
import tempfile
import unittest
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd
from fastapi.testclient import TestClient

from app.dependencies import CurrentUser, get_current_user, get_db
from app.main import app
from app.services import intrusion_ml, intrusion_service


def packet_row(timestamp, source, destination, source_port, destination_port, **extra):
    return {
        "capture_id": "capture-1",
        "capture_source": "live_capture",
        "packet_timestamp": timestamp,
        "frame_number": extra.get("frame_number", 1),
        "source_ip": source,
        "destination_ip": destination,
        "source_port": source_port,
        "destination_port": destination_port,
        "protocol": extra.get("protocol", "TCP"),
        "packet_size": 1500,
    }


class IntrusionFlowFeatureTests(unittest.TestCase):
    def test_builds_bidirectional_flow_features_without_frame_size_inputs(self):
        start = datetime(2026, 1, 1, tzinfo=timezone.utc)
        rows = [
            packet_row(start, "192.0.2.1", "198.51.100.2", 51000, 443, frame_number=1),
            packet_row(start + timedelta(seconds=1), "198.51.100.2", "192.0.2.1", 443, 51000, frame_number=2),
            packet_row(start + timedelta(seconds=2), "192.0.2.1", "198.51.100.2", 51000, 443, frame_number=3),
        ]

        flows, unsupported = intrusion_ml.build_packet_flows(rows)

        self.assertEqual(unsupported, 0)
        self.assertEqual(len(flows), 1)
        self.assertEqual(flows[0]["packet_count"], 3)
        self.assertEqual(flows[0]["features"]["Protocol"], 6)
        self.assertEqual(flows[0]["features"]["Total Fwd Packets"], 2)
        self.assertEqual(flows[0]["features"]["Total Backward Packets"], 1)
        self.assertEqual(flows[0]["features"]["Flow Duration"], 2_000_000)
        self.assertEqual(flows[0]["features"]["Flow Packets/s"], 1.5)
        self.assertEqual(flows[0]["features"]["Flow IAT Mean"], 1_000_000)
        self.assertEqual(len(intrusion_ml.FEATURE_COLUMNS), 6)
        self.assertNotIn("Destination Port", intrusion_ml.FEATURE_COLUMNS)
        self.assertNotIn("packet_size", flows[0]["features"])
        self.assertEqual(flows[0]["capture_source"], "live_capture")

    def test_splits_same_tuple_after_idle_timeout(self):
        start = datetime(2026, 1, 1, tzinfo=timezone.utc)
        rows = [
            packet_row(start, "192.0.2.1", "198.51.100.2", 51000, 443, frame_number=1),
            packet_row(start + timedelta(seconds=1), "192.0.2.1", "198.51.100.2", 51000, 443, frame_number=2),
            packet_row(start + timedelta(seconds=130), "192.0.2.1", "198.51.100.2", 51000, 443, frame_number=3),
            packet_row(start + timedelta(seconds=131), "192.0.2.1", "198.51.100.2", 51000, 443, frame_number=4),
        ]

        flows, _ = intrusion_ml.build_packet_flows(rows)

        self.assertEqual(len(flows), 2)
        self.assertTrue(all(flow["packet_count"] == 2 for flow in flows))

    def test_does_not_infer_transport_protocol_from_application_name(self):
        start = datetime(2026, 1, 1, tzinfo=timezone.utc)
        rows = [
            packet_row(start, "192.0.2.1", "198.51.100.2", 53000, 53, protocol="DNS"),
            packet_row(start + timedelta(seconds=1), "192.0.2.1", "198.51.100.2", 53000, 53, protocol="DNS"),
        ]

        flows, unsupported = intrusion_ml.build_packet_flows(rows)

        self.assertEqual(flows, [])
        self.assertEqual(unsupported, 2)

    def test_capture_source_stays_bound_to_its_capture_flow(self):
        start = datetime(2026, 1, 1, tzinfo=timezone.utc)
        first = packet_row(
            start,
            "192.0.2.1",
            "198.51.100.2",
            51000,
            443,
            frame_number=1,
        )
        second = packet_row(
            start + timedelta(seconds=1),
            "192.0.2.1",
            "198.51.100.2",
            51000,
            443,
            frame_number=2,
        )
        second["capture_id"] = "capture-2"
        second["capture_source"] = "historical_import"
        rows = [first, second]
        rows.extend([
            {
                **first,
                "packet_timestamp": start + timedelta(seconds=2),
                "frame_number": 3,
            },
            {
                **first,
                "packet_timestamp": start + timedelta(seconds=3),
                "frame_number": 4,
            },
            {
                **second,
                "packet_timestamp": start + timedelta(seconds=2),
                "frame_number": 5,
            },
            {
                **second,
                "packet_timestamp": start + timedelta(seconds=3),
                "frame_number": 6,
            },
        ])

        flows, _ = intrusion_ml.build_packet_flows(rows)

        source_by_capture = {flow["capture_id"]: flow["capture_source"] for flow in flows}
        self.assertEqual(source_by_capture["capture-1"], "live_capture")
        self.assertEqual(source_by_capture["capture-2"], "historical_import")

    def test_scoring_returns_classification_and_full_set_analytics(self):
        class FakeModel:
            classes_ = np.asarray([0, 1])

            def predict_proba(self, matrix):
                attack_probability = {
                    6: 0.05,
                    1: 0.20,
                    58: 0.50,
                    17: 0.90,
                }
                return np.asarray([
                    [
                        1 - attack_probability[int(row[0])],
                        attack_probability[int(row[0])],
                    ]
                    for row in matrix
                ])

        start = datetime(2026, 1, 1, tzinfo=timezone.utc)
        rows = []
        for day, protocol, source in (
            (0, "TCP", "192.0.2.1"),
            (1, "ICMP", "192.0.2.2"),
            (2, "ICMPv6", "192.0.2.3"),
            (3, "UDP", "192.0.2.4"),
        ):
            rows.extend([
                packet_row(
                    start + timedelta(days=day),
                    source,
                    "198.51.100.2",
                    51000,
                    443,
                    frame_number=1,
                    protocol=protocol,
                ),
                packet_row(
                    start + timedelta(days=day, seconds=1),
                    source,
                    "198.51.100.2",
                    51000,
                    443,
                    frame_number=2,
                    protocol=protocol,
                ),
            ])

        with patch(
            "app.services.intrusion_ml.load_model_bundle",
            return_value=(
                {"model": FakeModel()},
                {"model_version": "test-version", "risk_threshold_status": "pending_review"},
            ),
        ):
            result = intrusion_ml.predict_packet_flows(rows, limit=4)

        self.assertEqual(result["total_flows"], 4)
        self.assertEqual(result["returned_flows"], 4)
        self.assertEqual(result["items"][0]["predicted_class"], "ATTACK")
        self.assertEqual(
            [flow["risk_score"] for flow in result["items"]],
            [9.0, 5.0, 2.0, 0.5],
        )
        self.assertFalse(result["predictions_persisted"])
        analytics = result["analytics"]
        self.assertEqual(analytics["evaluated_flow_count"], 4)
        self.assertEqual(
            analytics["predicted_class_distribution"],
            {"BENIGN": 2, "ATTACK": 2},
        )
        self.assertEqual(
            [point["evaluated_flows"] for point in analytics["prediction_trend"]],
            [1, 1, 1, 1],
        )
        self.assertEqual(
            sum(item["flow_count"] for item in analytics["probability_histogram"]),
            4,
        )
        self.assertEqual(analytics["risk_score_summary"]["mean"], 4.125)
        self.assertEqual(analytics["risk_score_summary"]["maximum"], 9.0)
        self.assertEqual(
            [bin["flow_count"] for bin in analytics["risk_score_histogram"]],
            [1, 0, 1, 0, 0, 1, 0, 0, 0, 1],
        )
        self.assertEqual(analytics["risk_category_distribution"], {})

        with patch(
            "app.services.intrusion_ml.load_model_bundle",
            return_value=(
                {"model": FakeModel()},
                {
                    "model_version": "test-version",
                    "risk_threshold_status": "owner_reviewed",
                    "risk_thresholds": {"low_max": 20, "high_min": 80},
                },
            ),
        ):
            reviewed_result = intrusion_ml.predict_packet_flows(rows, limit=4)
        self.assertEqual(
            [(flow["risk_score"], flow["risk_category"]) for flow in reviewed_result["items"]],
            [(9.0, "High"), (5.0, "Medium"), (2.0, "Low"), (0.5, "Low")],
        )


class IntrusionTrafficHistoryTests(unittest.TestCase):
    def test_recent_packet_history_uses_database_timestamps_and_counts(self):
        timestamp = datetime(2026, 12, 3, tzinfo=timezone.utc)

        class Cursor:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def execute(self, query, params):
                self.query = query
                self.params = params

            def fetchall(self):
                return [{
                    "timestamp": timestamp,
                    "packet_count": 12,
                    "live_packet_count": 7,
                    "historical_packet_count": 5,
                    "other_packet_count": 0,
                }]

        class Connection:
            def cursor(self):
                self.last_cursor = Cursor()
                return self.last_cursor

        connection = Connection()
        history = intrusion_service._recent_packet_traffic(connection)

        self.assertIn("public.network_packets", connection.last_cursor.query)
        self.assertIn("packet_timestamp", connection.last_cursor.query)
        self.assertEqual(connection.last_cursor.params, (30,))
        self.assertEqual(history["items"][0]["timestamp"], timestamp.isoformat())
        self.assertEqual(history["items"][0]["packet_count"], 12)
        self.assertEqual(history["items"][0]["live_packet_count"], 7)
        self.assertEqual(history["items"][0]["historical_packet_count"], 5)
        self.assertEqual(history["items"][0]["other_packet_count"], 0)

    def test_forecast_endpoint_preserves_actual_traffic_when_forecast_is_blocked(self):
        timestamp = datetime(2026, 12, 3, tzinfo=timezone.utc)

        class Cursor:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def execute(self, query, params):
                self.query = query

            def fetchall(self):
                return [{
                    "timestamp": timestamp,
                    "packet_count": 12,
                    "live_packet_count": 7,
                    "historical_packet_count": 5,
                    "other_packet_count": 0,
                }]

        class Connection:
            def cursor(self):
                return Cursor()

        loaded_model = (
            {"model": object()},
            {"risk_thresholds": None, "risk_threshold_status": "pending_review"},
        )
        with patch(
            "app.services.intrusion_service.intrusion_ml.load_model_bundle",
            return_value=loaded_model,
        ):
            payload = intrusion_service.get_intrusion_forecast(Connection())

        self.assertFalse(payload["available"])
        self.assertEqual(payload["reason"], "risk_thresholds_pending_review")
        self.assertEqual(payload["forecast"], [])
        self.assertEqual(payload["traffic_history"]["items"][0]["packet_count"], 12)


class IntrusionTrainingPipelineTests(unittest.TestCase):
    def _csv_bytes(self, rows):
        columns = [*intrusion_ml.FEATURE_COLUMNS, intrusion_ml.LABEL_COLUMN]
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(columns)
        writer.writerows(rows)
        return output.getvalue()

    def test_loader_preserves_raw_labels_and_removes_cross_day_duplicates(self):
        with tempfile.TemporaryDirectory() as temporary:
            archive_path = Path(temporary) / "dataset.zip"
            row_features = [6, 1_000_000, 3, 2, 5.0, 100_000.0]
            conflict_features = [6, 2_000_000, 2, 1, 1.5, 200_000.0]
            same_day_duplicate = [17, 3_000_000, 1, 1, 1.0, 300_000.0]
            weekday_rows = {
                "Monday": [
                    [*row_features, "BENIGN"],
                    [*row_features, "BENIGN"],
                    [*conflict_features, "Bot"],
                    [*same_day_duplicate, "BENIGN"],
                    [*same_day_duplicate, "BENIGN"],
                    [6, 4_000_000, 1, 1, 1.0, 400_000.0, "BENIGN"],
                ],
                "Tuesday": [
                    [*row_features, "BENIGN"],
                    [*conflict_features, "DDoS"],
                    [6, 5_000_000, 1, 1, 1.0, 500_000.0, "Bot"],
                ],
                "Wednesday": [
                    [6, 6_000_000, 1, 1, 1.0, 600_000.0, "BENIGN"],
                    [6, 7_000_000, 1, 1, 1.0, 700_000.0, "Bot"],
                ],
                "Thursday": [
                    [6, 8_000_000, 1, 1, 1.0, 800_000.0, "BENIGN"],
                    [6, 9_000_000, 1, 1, 1.0, 900_000.0, "Bot"],
                ],
                "Friday": [
                    [6, 10_000_000, 1, 1, 1.0, 1_000_000.0, "BENIGN"],
                    [6, 11_000_000, 1, 1, 1.0, 1_100_000.0, "Bot"],
                ],
            }
            with zipfile.ZipFile(archive_path, "w", zipfile.ZIP_DEFLATED) as archive:
                for day, rows in weekday_rows.items():
                    archive.writestr(f"sample-{day}.csv", self._csv_bytes(rows))

            features, target, raw_labels, groups, group_names, data_quality = (
                intrusion_ml.load_cicids_archive(archive_path)
            )

        self.assertEqual(features.shape, (11, 6))
        self.assertEqual(len(target), len(raw_labels))
        self.assertEqual(target.tolist().count(0), 7)
        self.assertEqual(target.tolist().count(1), 4)
        self.assertEqual(raw_labels.tolist().count("BENIGN"), 7)
        self.assertEqual(raw_labels.tolist().count("Bot"), 4)
        self.assertEqual(set(group_names), set(weekday_rows))
        self.assertEqual(set(np.unique(groups)), set(range(5)))
        self.assertEqual(
            data_quality["weekday_group_row_counts"],
            {
                "Friday": 2,
                "Monday": 4,
                "Thursday": 2,
                "Tuesday": 1,
                "Wednesday": 2,
            },
        )
        self.assertEqual(
            data_quality["raw_label_counts"],
            {"BENIGN": 9, "Bot": 5, "DDoS": 1},
        )
        self.assertEqual(
            data_quality["retained_raw_label_counts"],
            {"BENIGN": 7, "Bot": 4},
        )
        self.assertEqual(
            data_quality["duplicate_grouping"],
            {
                "duplicate_feature_groups": 3,
                "duplicate_model_feature_rows": 4,
                "cross_day_duplicate_feature_groups": 2,
                "cross_day_duplicate_feature_rows": 5,
                "cross_day_duplicate_rows_removed": 4,
                "conflicting_duplicate_feature_groups": 1,
                "conflicting_duplicate_feature_rows_excluded": 2,
                "same_day_duplicate_feature_groups": 1,
                "same_day_duplicate_model_feature_rows": 1,
            },
        )

    def test_numeric_feature_types_normalize_to_float64(self):
        narrow_types = pd.DataFrame({
            "Protocol": pd.Series([6], dtype="int8"),
            "Flow Duration": pd.Series([1_000_000], dtype="int32"),
            "Total Fwd Packets": pd.Series([3], dtype="int16"),
            "Total Backward Packets": pd.Series([2], dtype="int32"),
            "Flow Packets/s": pd.Series([5.0], dtype="float64"),
            "Flow IAT Mean": pd.Series([100_000.0], dtype="float32"),
        })
        wider_types = pd.DataFrame({
            "Protocol": pd.Series([6], dtype="int64"),
            "Flow Duration": pd.Series([1_000_000], dtype="int64"),
            "Total Fwd Packets": pd.Series([3], dtype="int32"),
            "Total Backward Packets": pd.Series([2], dtype="int64"),
            "Flow Packets/s": pd.Series([5.0], dtype="float64"),
            "Flow IAT Mean": pd.Series([100_000.0], dtype="float32"),
        })

        narrow = intrusion_ml._normalize_feature_values(narrow_types)
        wider = intrusion_ml._normalize_feature_values(wider_types)

        self.assertEqual(narrow.dtype, np.float64)
        self.assertEqual(wider.dtype, np.float64)
        np.testing.assert_array_equal(narrow, wider)

    @unittest.skipUnless(
        importlib.util.find_spec("pyarrow"),
        "Parquet dependency is not installed in this environment.",
    )
    def test_reads_parquet_batches_for_multiple_day_files(self):
        import pyarrow as arrow
        import pyarrow.parquet as parquet

        with tempfile.TemporaryDirectory() as temporary:
            archive_path = Path(temporary) / "parquet-fixture.zip"
            with zipfile.ZipFile(archive_path, "w", zipfile.ZIP_DEFLATED) as archive:
                for day, label, protocol in (
                    ("Monday", "BENIGN", 6),
                    ("Tuesday", "Bot", 17),
                ):
                    values = {
                        column: [value]
                        for column, value in zip(
                            intrusion_ml.FEATURE_COLUMNS,
                            [protocol, 1_000_000, 3, 2, 5.0, 100_000.0],
                        )
                    }
                    values[intrusion_ml.LABEL_COLUMN] = [label]
                    sink = arrow.BufferOutputStream()
                    parquet.write_table(arrow.table(values), sink)
                    archive.writestr(
                        f"sample-{day}-no-metadata.parquet",
                        sink.getvalue().to_pybytes(),
                    )

            features, target, raw_labels, groups, group_names, _ = (
                intrusion_ml.load_cicids_archive(archive_path)
            )

        self.assertEqual(features.shape, (2, 6))
        self.assertEqual(target.tolist(), [0, 1])
        self.assertEqual(raw_labels.tolist(), ["BENIGN", "Bot"])
        self.assertEqual(set(group_names), {"Monday", "Tuesday"})
        self.assertEqual(set(np.unique(groups)), {0, 1})

    def test_parquet_loader_reports_missing_dependency_explicitly(self):
        with tempfile.TemporaryDirectory() as temporary:
            archive_path = Path(temporary) / "parquet-member.zip"
            with zipfile.ZipFile(archive_path, "w") as archive:
                archive.writestr("sample-Monday.parquet", b"not-read")
            with patch.dict(
                "sys.modules",
                {"pyarrow": None, "pyarrow.parquet": None},
            ):
                with zipfile.ZipFile(archive_path) as archive:
                    with self.assertRaisesRegex(RuntimeError, "requires the declared pyarrow"):
                        list(intrusion_ml._iter_archive_batches(
                            archive,
                            "sample-Monday.parquet",
                            100,
                        ))

    def test_split_gate_requires_four_class_representative_groups(self):
        target = np.tile(np.asarray([0, 1], dtype=np.int8), 4)
        groups = np.repeat(np.arange(4), 2)
        partitions = intrusion_ml._grouped_partitions(
            np.zeros((len(target), len(intrusion_ml.FEATURE_COLUMNS))),
            target,
            groups,
        )
        self.assertEqual(len(partitions), 4)
        for indices in partitions:
            self.assertEqual(set(np.unique(target[indices])), {0, 1})
        self.assertEqual(
            sum(len(np.unique(groups[indices])) for indices in partitions),
            4,
        )

        kaggle_day_target = np.asarray([0, 0, 1, 0, 1, 0, 1, 0, 1])
        kaggle_day_groups = np.repeat(np.arange(5), [1, 2, 2, 2, 2])
        weekday_partitions = intrusion_ml._grouped_partitions(
            np.zeros((len(kaggle_day_target), len(intrusion_ml.FEATURE_COLUMNS))),
            kaggle_day_target,
            kaggle_day_groups,
        )
        self.assertEqual(len(weekday_partitions), 4)
        for indices in weekday_partitions:
            self.assertEqual(set(np.unique(kaggle_day_target[indices])), {0, 1})
        partition_groups = [
            set(kaggle_day_groups[indices]) for indices in weekday_partitions
        ]
        self.assertEqual(set.union(*partition_groups), set(range(5)))
        for index, group_set in enumerate(partition_groups):
            self.assertTrue(all(
                group_set.isdisjoint(other)
                for other in partition_groups[index + 1:]
            ))

        insufficient_attack_groups = np.asarray([0, 1, 0, 1, 0, 1, 0, 0])
        with self.assertRaisesRegex(ValueError, "both BENIGN and ATTACK"):
            intrusion_ml._grouped_partitions(
                np.zeros((8, len(intrusion_ml.FEATURE_COLUMNS))),
                insufficient_attack_groups,
                groups,
            )

    def test_legacy_model_artifacts_are_rejected_without_overwrite(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            artifact = directory / intrusion_ml.LEGACY_MODEL_ARTIFACT_NAME
            metadata = directory / intrusion_ml.LEGACY_MODEL_METADATA_NAME
            artifact.write_bytes(b"legacy model")
            metadata.write_bytes(b"legacy metadata")

            with self.assertRaisesRegex(
                intrusion_ml.ModelNotReadyError,
                "incompatible feature schema",
            ):
                intrusion_ml.load_model_bundle(directory)

            self.assertEqual(artifact.read_bytes(), b"legacy model")
            self.assertEqual(metadata.read_bytes(), b"legacy metadata")

    def test_model_artifact_preserves_row_aligned_raw_labels_and_splits(self):
        import joblib

        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            raw_labels = pd.Categorical([
                " BENIGN ",
                "Web Attack \ufffd XSS",
                "DoS Hulk",
                "BENIGN",
                "Bot",
                "DDoS",
                "Benign",
                "Bot",
            ])
            target = np.asarray([0, 1, 1, 0, 1, 1, 0, 1], dtype=np.int8)
            groups = np.repeat(np.arange(4), 2).astype(np.int16)
            group_names = ["Monday", "Tuesday", "Wednesday", "Thursday"]
            partitions = tuple(np.asarray([i * 2, i * 2 + 1]) for i in range(4))
            audit = intrusion_ml._build_training_data_audit(
                raw_labels,
                target,
                groups,
                group_names,
                partitions,
            )
            bundle = {
                "model": object(),
                "feature_columns": list(intrusion_ml.FEATURE_COLUMNS),
                "feature_schema_version": intrusion_ml.FEATURE_SCHEMA_VERSION,
                "model_bundle_version": intrusion_ml.MODEL_BUNDLE_VERSION,
                "training_data_audit": audit,
            }
            artifact_path = directory / intrusion_ml.MODEL_ARTIFACT_NAME
            metadata_path = directory / intrusion_ml.MODEL_METADATA_NAME
            joblib.dump(bundle, artifact_path)
            metadata_path.write_text(
                json.dumps({
                    "artifact_sha256": intrusion_ml._sha256_file(artifact_path),
                    "feature_schema_version": intrusion_ml.FEATURE_SCHEMA_VERSION,
                    "model_bundle_version": intrusion_ml.MODEL_BUNDLE_VERSION,
                }),
                encoding="utf-8",
            )

            loaded, _ = intrusion_ml.load_model_bundle(directory)

        saved_audit = loaded["training_data_audit"]
        restored_labels = pd.Categorical.from_codes(
            saved_audit["raw_label_codes"],
            categories=saved_audit["raw_label_categories"],
        )
        self.assertEqual(restored_labels.tolist(), raw_labels.tolist())
        np.testing.assert_array_equal(saved_audit["binary_target"], target)
        np.testing.assert_array_equal(saved_audit["weekday_group_ids"], groups)
        np.testing.assert_array_equal(saved_audit["split_ids"], [0, 0, 1, 1, 2, 2, 3, 3])
        self.assertEqual(saved_audit["weekday_group_names"], group_names)

    def test_rejects_risk_thresholds_without_reviewed_ordering(self):
        for low_max, high_min in ((-1, 90), (50, 50), (25, 101)):
            with self.subTest(low_max=low_max, high_min=high_min):
                with self.assertRaises(ValueError):
                    intrusion_ml.set_reviewed_risk_thresholds(low_max, high_min, Path("."))

    def test_poisson_forecast_returns_backtest_and_nonnegative_values(self):
        counts = [float((index % 24) // 6) for index in range(28 * 24)]

        result = intrusion_service._poisson_forecast(counts)

        self.assertEqual(len(result["values"]), 24)
        self.assertTrue(all(value >= 0 for value in result["values"]))
        self.assertIn("mae", result["backtest"])
        self.assertIn("rmse", result["backtest"])


class ClearanceCursor:
    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def execute(self, query, params=None):
        self.query = query
        self.params = params

    def fetchone(self):
        return {"classification": "Internal"}


class ClearanceConnection:
    def __init__(self):
        self.statements = []

    def cursor(self):
        return ClearanceCursorProxy(self)


class ClearanceCursorProxy(ClearanceCursor):
    def __init__(self, connection):
        self.connection = connection

    def execute(self, query, params=None):
        self.connection.statements.append(query)
        super().execute(query, params)


class IntrusionRouteAccessTests(unittest.TestCase):
    def tearDown(self):
        app.dependency_overrides.clear()

    def _get(self, path, user):
        connection = ClearanceConnection()
        app.dependency_overrides[get_current_user] = lambda: user
        app.dependency_overrides[get_db] = lambda: connection
        with patch("app.main.init_pool"):
            with TestClient(app) as client:
                response = client.get(path)
        return response, connection

    def test_status_is_visible_to_existing_network_view_roles(self):
        for role in ("administrator", "team_lead", "security_analyst"):
            with self.subTest(role=role):
                user = CurrentUser(
                    1,
                    role,
                    "",
                    "",
                    "active",
                    [role],
                    {"network.view"},
                    "Confidential",
                )
                with patch(
                    "app.routers.intrusion.intrusion_service.get_model_status",
                    return_value={
                        "dataset": {"available": False},
                        "model": {"available": False, "reason": "model_not_trained"},
                    },
                ):
                    response, _ = self._get("/api/v1/intrusion/status", user)
                self.assertEqual(response.status_code, 200)

    def test_team_lead_reaches_prediction_route_without_network_analyze(self):
        user = CurrentUser(
            2,
            "lead",
            "",
            "",
            "active",
            ["team_lead"],
            {"network.view"},
            "Confidential",
        )
        with patch(
            "app.services.intrusion_service.intrusion_ml.load_model_bundle",
            return_value=None,
        ):
            response, connection = self._get("/api/v1/intrusion/threats", user)

        self.assertEqual(response.status_code, 503)
        self.assertIn(
            "No compatible CICIDS2017 schema-v2 baseline is trained",
            response.json()["detail"],
        )
        self.assertEqual(len(connection.statements), 1)
        self.assertNotIn("network_alerts", connection.statements[0])

    def test_prediction_route_keeps_existing_view_access_for_each_role(self):
        prediction_payload = {
            "items": [],
            "total_flows": 0,
            "probability_scope": "cicids2017_benchmark_estimate",
            "local_validation": "not_validated",
        }
        for role in ("administrator", "team_lead", "security_analyst"):
            with self.subTest(role=role):
                user = CurrentUser(
                    3,
                    role,
                    "",
                    "",
                    "active",
                    [role],
                    {"network.view"},
                    "Confidential",
                )
                with patch(
                    "app.routers.intrusion.intrusion_service.get_scored_flows",
                    return_value=prediction_payload,
                ):
                    response, connection = self._get(
                        "/api/v1/intrusion/probabilities",
                        user,
                    )
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json(), prediction_payload)
                self.assertEqual(len(connection.statements), 1)
                self.assertNotIn("network_alerts", connection.statements[0])

    def test_forecast_reports_model_unavailable_without_database_reads(self):
        with patch(
            "app.services.intrusion_service.intrusion_ml.load_model_bundle",
            return_value=None,
        ):
            payload = intrusion_service.get_intrusion_forecast(None)

        self.assertFalse(payload["available"])
        self.assertEqual(payload["reason"], "model_not_trained")
        self.assertEqual(payload["forecast"], [])

    def test_forecast_reports_insufficient_history_instead_of_predictions(self):
        class EmptySessionCursor(ClearanceCursor):
            def execute(self, query, params=None):
                self.query = query

            def fetchall(self):
                return []

        class EmptySessionConnection:
            def cursor(self):
                return EmptySessionCursor()

        loaded_model = (
            {"model": object(), "feature_columns": list(intrusion_ml.FEATURE_COLUMNS)},
            {"risk_thresholds": {"low_max": 20, "high_min": 80}},
        )
        with patch(
            "app.services.intrusion_service.intrusion_ml.load_model_bundle",
            return_value=loaded_model,
        ):
            payload = intrusion_service.get_intrusion_forecast(EmptySessionConnection())

        self.assertFalse(payload["available"])
        self.assertEqual(payload["reason"], "insufficient_history")
        self.assertEqual(payload["forecast"], [])
        self.assertIn("28 days", payload["message"])


if __name__ == "__main__":
    unittest.main()
