import logging
import math
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

from . import intrusion_ml
from .capture_service import capture_manager

logger = logging.getLogger("netshield.intrusion")

PACKET_LOOKBACK_DAYS = 30
MAX_HISTORY_HOURS = 30 * 24
MIN_FORECAST_HISTORY_HOURS = 28 * 24
FORECAST_HORIZON_HOURS = 24


def get_model_status():
    dataset_name = "CICIDS2017 Kaggle Version 3"
    dataset_available = False
    try:
        dataset_available = intrusion_ml.dataset_archive_path().is_file()
    except ValueError as exc:
        logger.error("Intrusion dataset path is not usable: %s", exc)
    try:
        loaded = intrusion_ml.load_model_bundle()
    except intrusion_ml.ModelNotReadyError as exc:
        logger.error("Intrusion model is not usable: %s", exc)
        return {
            "dataset": {
                "name": dataset_name,
                "available": dataset_available,
            },
            "model": {
                "available": False,
                "reason": "artifact_invalid",
                "message": str(exc),
            },
            "probability_scope": "cicids2017_benchmark_estimate",
            "local_validation": "not_validated",
            "risk_threshold_status": "unavailable",
            "forecast": {
                "available": False,
                "reason": "model_unavailable",
            },
        }
    except ValueError as exc:
        logger.error("Intrusion model path is not usable: %s", exc)
        return {
            "dataset": {
                "name": dataset_name,
                "available": dataset_available,
            },
            "model": {"available": False, "reason": "configuration_invalid"},
            "probability_scope": "cicids2017_benchmark_estimate",
            "local_validation": "not_validated",
            "risk_threshold_status": "unavailable",
            "forecast": {"available": False, "reason": "model_unavailable"},
        }

    if loaded is None:
        return {
            "dataset": {
                "name": dataset_name,
                "available": dataset_available,
            },
            "model": {"available": False, "reason": "model_not_trained"},
            "probability_scope": "cicids2017_benchmark_estimate",
            "local_validation": "not_validated",
            "risk_threshold_status": "pending_model_training",
            "forecast": {
                "available": False,
                "reason": "model_not_trained",
            },
        }

    _, metadata = loaded
    thresholds_ready = bool(metadata.get("risk_thresholds"))
    return {
        "dataset": {
            "name": metadata.get("dataset", {}).get("name", dataset_name),
            "available": dataset_available,
            "archive_sha256": metadata.get("dataset", {}).get("archive_sha256"),
            "source": metadata.get("dataset", {}).get("source_attestation"),
        },
        "model": {
            "available": True,
            "version": metadata.get("model_version"),
            "type": metadata.get("model_type"),
            "feature_schema_version": metadata.get("feature_schema_version"),
            "trained_at": metadata.get("trained_at"),
            "evaluation": metadata.get("evaluation"),
        },
        "probability_scope": metadata.get(
            "probability_scope", "cicids2017_benchmark_estimate"
        ),
        "local_validation": metadata.get("local_validation", "not_validated"),
        "risk_threshold_status": metadata.get(
            "risk_threshold_status", "pending_review"
        ),
        "risk_threshold_candidates": metadata.get(
            "validation_threshold_candidates", []
        ),
        "forecast": {
            "available": bool(thresholds_ready),
            "reason": (
                "history_and_thresholds_not_validated"
                if not thresholds_ready
                else "history_check_required"
            ),
        },
    }


def get_model_metrics():
    loaded = intrusion_ml.load_model_bundle()
    if loaded is None:
        return None
    _, metadata = loaded
    return metadata


def _read_packet_rows(conn):
    with conn.cursor() as cursor:
        cursor.execute(
            """
            SELECT COUNT(*) AS packet_count
            FROM public.network_packets
            WHERE packet_timestamp >= now() - (%s * interval '1 day')
            """,
            (PACKET_LOOKBACK_DAYS,),
        )
        packet_count = cursor.fetchone()["packet_count"]
        if packet_count > intrusion_ml.MAX_PACKET_ROWS:
            raise ValueError(
                f"The {PACKET_LOOKBACK_DAYS}-day window contains {packet_count} "
                f"packets, above the safe processing limit of "
                f"{intrusion_ml.MAX_PACKET_ROWS}. Narrow the capture window before "
                "requesting predictions."
            )
        cursor.execute(
            """
            SELECT capture_id, capture_source, packet_timestamp, frame_number,
                   source_ip, destination_ip, source_port, destination_port, protocol
            FROM public.network_packets
            WHERE packet_timestamp >= now() - (%s * interval '1 day')
            ORDER BY capture_id, packet_timestamp, frame_number NULLS LAST, id
            LIMIT %s
            """,
            (PACKET_LOOKBACK_DAYS, intrusion_ml.MAX_PACKET_ROWS + 1),
        )
        rows = cursor.fetchall()
        if len(rows) > intrusion_ml.MAX_PACKET_ROWS:
            raise ValueError(
                f"The {PACKET_LOOKBACK_DAYS}-day window exceeded the safe "
                f"processing limit of {intrusion_ml.MAX_PACKET_ROWS} packets."
            )
        return rows


def get_scored_flows(conn, limit=100):
    loaded = intrusion_ml.load_model_bundle()
    if loaded is None:
        raise intrusion_ml.ModelNotReadyError(
            "No compatible CICIDS2017 schema-v2 baseline is trained. Place the "
            "approved dataset archive outside the repository and run the documented "
            "training command."
        )
    packet_rows = _read_packet_rows(conn)
    if not packet_rows:
        return {
            "items": [],
            "total_flows": 0,
            "model_version": loaded[1].get("model_version"),
            "unsupported_packets": 0,
            "probability_scope": "cicids2017_benchmark_estimate",
            "local_validation": "not_validated",
            "risk_threshold_status": "pending_review",
        }
    return intrusion_ml.predict_packet_flows(
        packet_rows,
        limit=limit,
    )


def _to_utc(value):
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _recent_packet_traffic(conn):
    if conn is None:
        return {
            "window_days": PACKET_LOOKBACK_DAYS,
            "bucket": "day",
            "items": [],
        }
    with conn.cursor() as cursor:
        cursor.execute(
            """
            SELECT
                date_trunc(
                    'day',
                    packet_timestamp AT TIME ZONE 'UTC'
                ) AT TIME ZONE 'UTC' AS timestamp,
                COUNT(*) AS packet_count,
                COUNT(*) FILTER (
                    WHERE capture_source = 'live_capture'
                ) AS live_packet_count,
                COUNT(*) FILTER (
                    WHERE capture_source = 'historical_import'
                ) AS historical_packet_count,
                COUNT(*) FILTER (
                    WHERE capture_source IS NULL
                       OR capture_source NOT IN ('live_capture', 'historical_import')
                ) AS other_packet_count
            FROM public.network_packets
            WHERE packet_timestamp >= now() - (%s * interval '1 day')
              AND packet_timestamp IS NOT NULL
            GROUP BY 1
            ORDER BY 1
            """,
            (PACKET_LOOKBACK_DAYS,),
        )
        rows = cursor.fetchall()
    return {
        "window_days": PACKET_LOOKBACK_DAYS,
        "bucket": "day",
        "items": [
            {
                "timestamp": _to_utc(row["timestamp"]).isoformat(),
                "packet_count": row["packet_count"],
                "live_packet_count": row["live_packet_count"],
                "historical_packet_count": row["historical_packet_count"],
                "other_packet_count": row["other_packet_count"],
            }
            for row in rows
        ],
    }


def _completed_coverage_hours(sessions, end_time):
    hour = end_time.replace(minute=0, second=0, microsecond=0)
    latest = hour
    earliest = latest - timedelta(hours=MAX_HISTORY_HOURS)
    covered = []
    current = earliest
    while current < latest:
        next_hour = current + timedelta(hours=1)
        is_covered = any(
            session["started_at"] <= current
            and session["stopped_at"] is not None
            and session["stopped_at"] >= next_hour
            for session in sessions
        )
        covered.append((current, is_covered))
        current = next_hour
    return covered


def _hourly_count_features(counts, index):
    return [
        float(counts[index - 1]),
        float(counts[index - 24]),
        float(counts[index - 168]),
    ]


def _poisson_forecast(counts):
    from sklearn.linear_model import PoissonRegressor
    from sklearn.metrics import mean_absolute_error, mean_poisson_deviance, mean_squared_error

    if len(counts) < MIN_FORECAST_HISTORY_HOURS:
        return None
    validation_start = len(counts) - 24
    if validation_start <= 168:
        return None
    train_features = np.asarray(
        [_hourly_count_features(counts, i) for i in range(168, validation_start)],
        dtype=np.float64,
    )
    train_target = np.asarray(counts[168:validation_start], dtype=np.float64)
    model = PoissonRegressor(alpha=1.0, max_iter=500)
    model.fit(train_features, train_target)

    backtest_history = list(counts[:validation_start])
    backtest_predictions = []
    for _ in range(24):
        index = len(backtest_history)
        prediction = max(
            0.0,
            float(model.predict(np.asarray([_hourly_count_features(backtest_history, index)]))[0]),
        )
        backtest_predictions.append(prediction)
        backtest_history.append(prediction)
    actual = np.asarray(counts[validation_start:], dtype=np.float64)
    predicted = np.asarray(backtest_predictions, dtype=np.float64)
    deviance = (
        float(mean_poisson_deviance(actual, np.maximum(predicted, 1e-9)))
        if np.any(actual)
        else None
    )

    final_features = np.asarray(
        [_hourly_count_features(counts, i) for i in range(168, len(counts))],
        dtype=np.float64,
    )
    final_target = np.asarray(counts[168:], dtype=np.float64)
    final_model = PoissonRegressor(alpha=1.0, max_iter=500)
    final_model.fit(final_features, final_target)
    forecast_history = list(counts)
    forecast = []
    for _ in range(FORECAST_HORIZON_HOURS):
        index = len(forecast_history)
        prediction = max(
            0.0,
            float(final_model.predict(np.asarray([_hourly_count_features(forecast_history, index)]))[0]),
        )
        forecast.append(prediction)
        forecast_history.append(prediction)
    return {
        "values": forecast,
        "backtest": {
            "horizon_hours": 24,
            "mae": float(mean_absolute_error(actual, predicted)),
            "rmse": float(math.sqrt(mean_squared_error(actual, predicted))),
            "poisson_deviance": deviance,
            "validation_hours": 24,
        },
    }


def get_intrusion_forecast(conn):
    traffic_history = _recent_packet_traffic(conn)
    try:
        loaded = intrusion_ml.load_model_bundle()
    except intrusion_ml.ModelNotReadyError as exc:
        return {
            "available": False,
            "reason": "model_unavailable",
            "message": str(exc),
            "traffic_history": traffic_history,
            "history": [],
            "forecast": [],
        }
    if loaded is None:
        return {
            "available": False,
            "reason": "model_not_trained",
            "message": "No CICIDS2017 baseline is available; no forecast is generated.",
            "traffic_history": traffic_history,
            "history": [],
            "forecast": [],
        }
    _, metadata = loaded
    thresholds = metadata.get("risk_thresholds")
    if not thresholds:
        return {
            "available": False,
            "reason": "risk_thresholds_pending_review",
            "message": (
                "High-risk thresholds have not been reviewed and finalized; "
                "no high-risk forecast is generated."
            ),
            "traffic_history": traffic_history,
            "history": [],
            "forecast": [],
        }

    active_capture = capture_manager.get_status()
    active_session_id = (
        active_capture.get("session", {}).get("id")
        if active_capture.get("active")
        else None
    )
    with conn.cursor() as cursor:
        cursor.execute(
            """
            SELECT id, status, started_at, stopped_at
            FROM public.network_capture_sessions
            WHERE status IN ('stopped', 'running')
              AND started_at IS NOT NULL
              AND (
                    status = 'running'
                    OR (stopped_at IS NOT NULL AND stopped_at > started_at)
              )
            ORDER BY started_at
            """
        )
        session_rows = cursor.fetchall()
    sessions = []
    now = datetime.now(timezone.utc)
    for row in session_rows:
        if row["status"] == "running" and str(row["id"]) != active_session_id:
            continue
        sessions.append({
            "id": str(row["id"]),
            "started_at": _to_utc(row["started_at"]),
            "stopped_at": _to_utc(row["stopped_at"]) or now,
        })

    coverage = _completed_coverage_hours(sessions, now)
    covered_indices = [index for index, (_, is_covered) in enumerate(coverage) if is_covered]
    required = MIN_FORECAST_HISTORY_HOURS
    if len(covered_indices) < required:
        return {
            "available": False,
            "reason": "insufficient_history",
            "message": (
                "Forecasting requires at least 28 days of continuously monitored, "
                "completed hourly capture windows. Current capture history is "
                "insufficient."
            ),
            "covered_hours": len(covered_indices),
            "required_hours": required,
            "traffic_history": traffic_history,
            "history": [],
            "forecast": [],
        }

    last_required = coverage[-required:]
    if not all(is_covered for _, is_covered in last_required):
        return {
            "available": False,
            "reason": "insufficient_continuous_history",
            "message": (
                "The latest 28-day interval contains capture gaps; no forecast "
                "is generated."
            ),
            "covered_hours": len(covered_indices),
            "required_hours": required,
            "traffic_history": traffic_history,
            "history": [],
            "forecast": [],
        }

    packet_rows = _read_packet_rows(conn)
    scored = intrusion_ml.predict_packet_flows(
        packet_rows,
        limit=intrusion_ml.MAX_PACKET_ROWS,
    )
    start = last_required[0][0]
    counts_by_hour = {hour: 0 for hour, _ in last_required}
    for flow in scored["items"]:
        if (
            flow["capture_source"] == "live_capture"
            and flow["risk_category"] == "High"
        ):
            timestamp = datetime.fromisoformat(flow["last_seen"].replace("Z", "+00:00"))
            hour = timestamp.replace(minute=0, second=0, microsecond=0)
            if hour in counts_by_hour:
                counts_by_hour[hour] += 1
    counts = [counts_by_hour[hour] for hour, _ in last_required]
    result = _poisson_forecast(counts)
    if result is None:
        return {
            "available": False,
            "reason": "insufficient_history",
            "message": "Insufficient complete history for a validated forecast.",
            "covered_hours": len(covered_indices),
            "required_hours": required,
            "traffic_history": traffic_history,
            "history": [],
            "forecast": [],
        }
    latest_hour = last_required[-1][0]
    return {
        "available": True,
        "reason": None,
        "message": (
            "Forecast of model-scored high-risk flows; this is not a forecast of "
            "confirmed attacks."
        ),
        "probability_scope": "cicids2017_benchmark_estimate",
        "model_version": metadata.get("model_version"),
        "local_validation": "not_validated",
        "coverage_start": start.isoformat(),
        "coverage_end": (latest_hour + timedelta(hours=1)).isoformat(),
        "traffic_history": traffic_history,
        "history": [
            {"timestamp": hour.isoformat(), "high_risk_flows": counts_by_hour[hour]}
            for hour, _ in last_required
        ],
        "forecast": [
            {
                "timestamp": (latest_hour + timedelta(hours=index + 1)).isoformat(),
                "expected_high_risk_flows": round(value, 3),
            }
            for index, value in enumerate(result["values"])
        ],
        "backtest": result["backtest"],
    }
