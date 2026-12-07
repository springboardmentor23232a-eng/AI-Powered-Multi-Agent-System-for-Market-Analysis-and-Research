import ipaddress
import math
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, status

from ..dependencies import CurrentUser
from ..repositories import team_repo
from . import audit_service_query, network_service

FAILED_LOGIN_WINDOW_SECONDS = 300
FAILED_LOGIN_THRESHOLD = 5
HIGH_FAILED_LOGIN_THRESHOLD = 10
HIGH_CLEARANCE_DENIAL_THRESHOLD = 3
MAX_SIGNALS_PER_SOURCE = 1000
MIN_BASELINE_WINDOWS = 3
PRIVATE_NETWORKS = (
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.168.0.0/16"),
    ipaddress.ip_network("fc00::/7"),
)

CLASSIFICATION_ACTIONS = {
    "Critical": "Escalate for immediate human review; preserve evidence and contain only after validation.",
    "High": "Prioritize analyst review and correlate related logs before taking containment action.",
    "Medium": "Investigate the context and compare with known activity; do not treat this as a confirmed attack.",
    "Low": "Monitor and verify whether the activity is expected; do not automatically block it.",
    "Benign": "No immediate action; document as expected or low-risk and reassess if new evidence appears.",
}


def _as_utc(value: datetime | str | None) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, str):
        value = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value is not None else None


def _validate_period(start_time: datetime, end_time: datetime) -> None:
    if start_time >= end_time:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="start_time must be earlier than end_time",
        )


def _packet_filters(
    source_ip,
    destination_ip,
    ip_address,
    protocol,
    start_time,
    end_time,
    capture_source,
):
    return network_service._packet_filter_sql(
        source_ip=source_ip,
        destination_ip=destination_ip,
        ip_address=ip_address,
        protocol=protocol,
        source_port=None,
        destination_port=None,
        port=None,
        start_time=_iso(start_time),
        end_time=_iso(end_time),
        capture_source=capture_source,
    )


def get_network_behavior(
    conn,
    source_ip=None,
    destination_ip=None,
    ip_address=None,
    protocol=None,
    start_time=None,
    end_time=None,
    capture_source=None,
    sort_by="packet_count",
    sort_order="desc",
    page=1,
    page_size=50,
):
    start_time = _as_utc(start_time)
    end_time = _as_utc(end_time)
    if start_time is not None and end_time is not None:
        _validate_period(start_time, end_time)

    sort_columns = {
        "packet_count": "packet_count",
        "traffic_bytes": "traffic_bytes",
        "first_seen": "first_seen",
        "last_seen": "last_seen",
        "source_ip": "source_ip",
        "destination_ip": "destination_ip",
        "source_port": "source_port",
        "destination_port": "destination_port",
        "protocol": "protocol",
    }
    if sort_by not in sort_columns or sort_order not in {"asc", "desc"}:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Invalid behavior sort option",
        )

    where_sql, params = _packet_filters(
        source_ip,
        destination_ip,
        ip_address,
        protocol,
        start_time,
        end_time,
        capture_source,
    )
    grouped_query = f"""
        SELECT source_ip, destination_ip, source_port, destination_port, protocol,
               COUNT(*) AS packet_count,
               COALESCE(SUM(packet_size), 0) AS traffic_bytes,
               MIN(packet_timestamp) AS first_seen,
               MAX(packet_timestamp) AS last_seen
        FROM public.network_packets
        {where_sql}
        GROUP BY source_ip, destination_ip, source_port, destination_port, protocol
    """
    with conn.cursor() as cursor:
        cursor.execute(
            f"SELECT COUNT(*) AS total FROM ({grouped_query}) AS behavior_groups",
            params if params else None,
        )
        total_groups = cursor.fetchone()["total"]
        cursor.execute(
            f"""
            SELECT COUNT(*) AS packet_count,
                   COALESCE(SUM(packet_size), 0) AS traffic_bytes
            FROM public.network_packets
            {where_sql}
            """,
            params if params else None,
        )
        totals = cursor.fetchone()
        cursor.execute(
            f"""
            {grouped_query}
            ORDER BY {sort_columns[sort_by]} {sort_order.upper()} NULLS LAST,
                     source_ip ASC NULLS LAST,
                     destination_ip ASC NULLS LAST,
                     source_port ASC NULLS LAST,
                     destination_port ASC NULLS LAST
            LIMIT %s OFFSET %s
            """,
            (params or []) + [page_size, (page - 1) * page_size],
        )
        rows = cursor.fetchall()

    items = []
    for row in rows:
        protocol_name, confirmed, confidence = network_service.classify_protocol(
            row["protocol"], row["source_port"], row["destination_port"]
        )
        items.append(
            {
                "source_ip": row["source_ip"],
                "destination_ip": row["destination_ip"],
                "source_port": row["source_port"],
                "destination_port": row["destination_port"],
                "protocol": protocol_name,
                "raw_protocol": row["protocol"],
                "protocol_confirmed": confirmed,
                "protocol_confidence": confidence,
                "packet_count": int(row["packet_count"]),
                "traffic_bytes": int(row["traffic_bytes"] or 0),
                "first_seen": _iso(row["first_seen"]),
                "last_seen": _iso(row["last_seen"]),
            }
        )

    return {
        "items": items,
        "total": total_groups,
        "page": page,
        "page_size": page_size,
        "total_packets": int(totals["packet_count"]),
        "total_traffic_bytes": int(totals["traffic_bytes"] or 0),
        "duration": None,
        "duration_note": "Connection duration is unavailable; packet metadata has no reliable connection identifiers or TCP state.",
    }


def _resolve_packet_period(conn, start_time, end_time, window_hours):
    start_time = _as_utc(start_time)
    end_time = _as_utc(end_time)
    if end_time is None:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                SELECT MAX(packet_timestamp) AS latest
                FROM public.network_packets
                WHERE packet_timestamp IS NOT NULL
                """
            )
            latest = cursor.fetchone()["latest"]
        end_time = _as_utc(latest)
    if end_time is None:
        return None
    if start_time is None:
        start_time = end_time - timedelta(hours=window_hours)
    _validate_period(start_time, end_time)
    return start_time, end_time


def _resolve_event_period(start_time, end_time, window_hours):
    start_time = _as_utc(start_time)
    end_time = _as_utc(end_time) or datetime.now(timezone.utc)
    if start_time is None:
        start_time = end_time - timedelta(hours=window_hours)
    _validate_period(start_time, end_time)
    return start_time, end_time


def _new_source_signals(
    conn,
    period,
    source_ip=None,
    capture_source=None,
):
    if period is None:
        return [], {
            "available": False,
            "reason": "No timestamped packet records are available.",
            "historical_packet_count": 0,
        }

    start_time, end_time = period
    current_filter = ["p.packet_timestamp >= %s", "p.packet_timestamp <= %s"]
    params = [start_time, end_time]
    if source_ip:
        current_filter.append("p.source_ip = %s")
        params.append(source_ip)
    if capture_source and capture_source != "combined":
        current_filter.append("p.capture_source = %s")
        params.append(capture_source)

    with conn.cursor() as cursor:
        cursor.execute(
            """
            SELECT COUNT(*) AS historical_packet_count
            FROM public.network_packets
            WHERE packet_timestamp < %s
            """,
            (start_time,),
        )
        historical_packet_count = int(cursor.fetchone()["historical_packet_count"])

        if historical_packet_count == 0:
            return [], {
                "available": False,
                "reason": "No packet records precede this period, so new-source status cannot be established.",
                "historical_packet_count": 0,
            }

        cursor.execute(
            f"""
            SELECT p.source_ip, COUNT(*) AS packet_count,
                   COALESCE(SUM(p.packet_size), 0) AS traffic_bytes,
                   MIN(p.packet_timestamp) AS first_seen,
                   MAX(p.packet_timestamp) AS last_seen
            FROM public.network_packets p
            WHERE {" AND ".join(current_filter)}
              AND p.source_ip IS NOT NULL
              AND NOT EXISTS (
                  SELECT 1
                  FROM public.network_packets historical
                  WHERE historical.source_ip = p.source_ip
                    AND historical.packet_timestamp < %s
              )
            GROUP BY p.source_ip
            ORDER BY first_seen ASC, p.source_ip ASC
            LIMIT %s
            """,
            params + [start_time, MAX_SIGNALS_PER_SOURCE + 1],
        )
        rows = cursor.fetchall()

    signals = [
        {
            "signal_id": f"new-source:{row['source_ip']}",
            "kind": "new_source_ip",
            "detected_at": row["first_seen"],
            "source_ip": row["source_ip"],
            "destination_ip": None,
            "rule_name": "New Source IP",
            "reason": (
                f"Source IP {row['source_ip']} first appears in the available packet "
                f"history during the selected period ({row['packet_count']} packets)."
            ),
            "evidence": {
                "packet_count": int(row["packet_count"]),
                "traffic_bytes": int(row["traffic_bytes"] or 0),
                "first_seen": _iso(row["first_seen"]),
                "last_seen": _iso(row["last_seen"]),
            },
            "source": "network_packets",
        }
        for row in rows[:MAX_SIGNALS_PER_SOURCE]
    ]
    return signals, {
        "available": True,
        "reason": None,
        "historical_packet_count": historical_packet_count,
        "truncated": len(rows) > MAX_SIGNALS_PER_SOURCE,
    }


def _actor_scope(conn, user: CurrentUser):
    if user.is_admin:
        return None
    return audit_service_query._scoped_actor_ids(conn, user)


def _audit_scope_sql(actor_ids):
    if actor_ids is None:
        return "", []
    if not actor_ids:
        return " AND FALSE", []
    return " AND actor_user_id = ANY(%s)", [actor_ids]


def _failed_login_signals(conn, user, period, source_ip=None):
    start_time, end_time = period
    actor_ids = _actor_scope(conn, user)
    actor_sql, params = _audit_scope_sql(actor_ids)
    ip_sql = ""
    if source_ip:
        ip_sql = " AND ip_address = %s"
        params.append(source_ip)
    query_params = [
        start_time - timedelta(seconds=FAILED_LOGIN_WINDOW_SECONDS),
        end_time,
    ] + params + [start_time, FAILED_LOGIN_THRESHOLD, MAX_SIGNALS_PER_SOURCE + 1]

    with conn.cursor() as cursor:
        cursor.execute(
            f"""
            WITH failed_login_events AS (
                SELECT ip_address, timestamp,
                       COUNT(*) OVER (
                           PARTITION BY ip_address
                           ORDER BY timestamp
                           RANGE BETWEEN INTERVAL '5 minutes' PRECEDING AND CURRENT ROW
                       ) AS failures_in_window
                FROM audit_logs
                WHERE action = 'auth.login'
                  AND status = 'failure'
                  AND ip_address IS NOT NULL
                  AND timestamp >= %s
                  AND timestamp <= %s
                  {actor_sql}
                  {ip_sql}
            )
            SELECT ip_address, MAX(failures_in_window) AS failed_attempts,
                   MIN(timestamp) AS first_detected_at,
                   MAX(timestamp) AS last_detected_at
            FROM failed_login_events
            WHERE timestamp >= %s
              AND failures_in_window >= %s
            GROUP BY ip_address
            ORDER BY last_detected_at DESC, ip_address ASC
            LIMIT %s
            """,
            query_params,
        )
        rows = cursor.fetchall()

    signals = [
        {
            "signal_id": f"failed-login:{row['ip_address']}:{_iso(row['last_detected_at'])}",
            "kind": "repeated_failed_login",
            "detected_at": row["last_detected_at"],
            "source_ip": row["ip_address"],
            "destination_ip": None,
            "rule_name": "Repeated Failed Login Attempts",
            "reason": (
                f"At least {row['failed_attempts']} failed login attempts were "
                f"recorded from this IP within a rolling five-minute period."
            ),
            "evidence": {
                "failed_attempts_in_five_minutes": int(row["failed_attempts"]),
                "first_detected_at": _iso(row["first_detected_at"]),
                "last_detected_at": _iso(row["last_detected_at"]),
                "threshold": FAILED_LOGIN_THRESHOLD,
                "threshold_basis": "Existing application login rate limit: five attempts per five minutes per IP and identifier.",
            },
            "source": "audit_logs",
        }
        for row in rows[:MAX_SIGNALS_PER_SOURCE]
    ]
    return signals, len(rows) > MAX_SIGNALS_PER_SOURCE


def _clearance_violation_signals(conn, user, period, source_ip=None):
    start_time, end_time = period
    actor_ids = _actor_scope(conn, user)
    actor_sql, params = _audit_scope_sql(actor_ids)
    ip_sql = ""
    if source_ip:
        ip_sql = " AND ip_address = %s"
        params.append(source_ip)

    with conn.cursor() as cursor:
        cursor.execute(
            f"""
            SELECT id, target_id, details, ip_address, timestamp
            FROM audit_logs
            WHERE action = 'security.clearance_access_denied'
              AND status = 'failure'
              AND timestamp >= %s
              AND timestamp <= %s
              {actor_sql}
              {ip_sql}
            ORDER BY timestamp DESC, id DESC
            LIMIT %s
            """,
            [start_time, end_time] + params + [MAX_SIGNALS_PER_SOURCE + 1],
        )
        rows = cursor.fetchall()

    signals = []
    for row in rows[:MAX_SIGNALS_PER_SOURCE]:
        details = row["details"] or {}
        resource_key = row["target_id"]
        required = details.get("required_classification")
        user_clearance = details.get("user_clearance")
        signals.append(
            {
                "signal_id": f"clearance-violation:{row['id']}",
                "kind": "clearance_violation",
                "detected_at": row["timestamp"],
                "source_ip": row["ip_address"],
                "destination_ip": None,
                "rule_name": "Clearance Violation Attempt",
                "reason": (
                    f"Access to resource {resource_key} was denied because the "
                    f"user clearance ({user_clearance or 'unknown'}) was below "
                    f"the required classification ({required or 'unclassified'})."
                ),
                "evidence": {
                    "resource_key": resource_key,
                    "required_classification": required,
                    "user_clearance": user_clearance,
                    "denial_reason": details.get("reason"),
                },
                "source": "audit_logs",
            }
        )
    return signals, len(rows) > MAX_SIGNALS_PER_SOURCE


def _existing_alert_signals(conn, period, source_ip=None, capture_source=None):
    start_time, end_time = period
    ip_sql = ""
    params = [start_time, end_time]
    capture_sql = ""
    if source_ip:
        ip_sql = " AND (source_ip = %s OR destination_ip = %s)"
        params.extend([source_ip, source_ip])
    if capture_source and capture_source != "combined":
        capture_sql = " AND capture_source = %s"
        params.append(capture_source)

    with conn.cursor() as cursor:
        cursor.execute(
            f"""
            SELECT id, rule_name, severity, status, source_ip, destination_ip,
                   capture_source, capture_id, observed_count, threshold_value,
                   window_seconds, explanation, detected_at
            FROM network_alerts
            WHERE detected_at >= %s
              AND detected_at <= %s
              {ip_sql}
              {capture_sql}
            ORDER BY detected_at DESC, id DESC
            LIMIT %s
            """,
            params + [MAX_SIGNALS_PER_SOURCE + 1],
        )
        rows = cursor.fetchall()

    signals = [
        {
            "signal_id": f"network-alert:{row['id']}",
            "kind": "network_alert",
            "detected_at": row["detected_at"],
            "source_ip": row["source_ip"],
            "destination_ip": row["destination_ip"],
            "rule_name": row["rule_name"],
            "reason": row["explanation"],
            "severity": row["severity"],
            "status": row["status"],
            "evidence": {
                "alert_id": row["id"],
                "observed_count": int(row["observed_count"]),
                "threshold_value": int(row["threshold_value"]),
                "window_seconds": int(row["window_seconds"]),
                "capture_source": row["capture_source"],
                "capture_id": row["capture_id"],
            },
            "source": "network_alerts",
        }
        for row in rows[:MAX_SIGNALS_PER_SOURCE]
    ]
    return signals, len(rows) > MAX_SIGNALS_PER_SOURCE


def _signal_tags(signal):
    if signal["kind"] == "network_alert":
        if signal["rule_name"] == "High Packet Volume":
            return {"high_packet_volume"}
        if signal["rule_name"] == "Port Concentration":
            return {"port_concentration"}
    if signal["kind"] == "repeated_failed_login":
        return {"repeated_failed_login"}
    if signal["kind"] == "clearance_violation":
        return {"clearance_violation"}
    return set()


def _corroborating_signals(signal, signals):
    timestamp = _as_utc(signal.get("detected_at"))
    source_ip = signal.get("source_ip")
    if timestamp is None or source_ip is None:
        return []
    return [
        candidate
        for candidate in signals
        if candidate.get("source_ip") == source_ip
        and _as_utc(candidate.get("detected_at")) is not None
        and abs((_as_utc(candidate["detected_at"]) - timestamp).total_seconds()) <= 300
    ]


def classify_activity(signal, corroborating_signals=None):
    """Apply deterministic, explainable rules; this does not confirm an attack."""
    corroborating_signals = corroborating_signals or [signal]
    tags = set()
    clearance_events = 0
    for candidate in corroborating_signals:
        tags.update(_signal_tags(candidate))
        if candidate["kind"] == "clearance_violation":
            clearance_events += 1

    critical_confluence = (
        {"high_packet_volume", "port_concentration"}.issubset(tags)
        and bool({"repeated_failed_login", "clearance_violation"} & tags)
    )
    kind = signal["kind"]
    false_positive_note = (
        "This is a deterministic heuristic based on available metadata and may have a legitimate explanation."
    )

    if critical_confluence:
        classification = "Critical"
        reason = (
            "High packet volume and port concentration coincided with a failed-login "
            "or clearance-denial signal from the same IP within five minutes."
        )
    elif kind == "network_alert":
        severity = (signal.get("severity") or "").lower()
        if severity == "high":
            classification = "High"
            reason = "The existing deterministic network rule stored this alert with high severity."
        elif severity == "medium":
            classification = "Medium"
            reason = "The existing deterministic network rule stored this alert with medium severity."
        elif severity == "low":
            classification = "Low"
            reason = "The existing deterministic network rule stored this alert with low severity."
        elif severity == "informational":
            classification = "Benign"
            reason = "The stored alert is informational and does not by itself establish suspicious behavior."
        else:
            classification = "Low"
            reason = "The stored alert has no recognized severity mapping; it remains a low-priority heuristic."
    elif kind == "repeated_failed_login":
        count = signal["evidence"]["failed_attempts_in_five_minutes"]
        if count >= HIGH_FAILED_LOGIN_THRESHOLD:
            classification = "High"
            reason = (
                f"At least {HIGH_FAILED_LOGIN_THRESHOLD} failed login attempts from "
                "the same IP occurred within a rolling five-minute period."
            )
        else:
            classification = "Medium"
            reason = (
                f"At least {FAILED_LOGIN_THRESHOLD} failed login attempts from the "
                "same IP occurred within a rolling five-minute period."
            )
        false_positive_note = (
            "Shared NAT, password-manager retries, or mistyped credentials can produce repeated failures from one IP."
        )
    elif kind == "clearance_violation":
        if clearance_events >= HIGH_CLEARANCE_DENIAL_THRESHOLD:
            classification = "High"
            reason = (
                f"{clearance_events} clearance-denied accesses from the same IP "
                "occurred within five minutes."
            )
        else:
            classification = "Medium"
            reason = "A protected-resource access was denied by the clearance policy."
        false_positive_note = (
            "A misclassified resource, stale user assignment, or user error can cause a legitimate denial."
        )
    elif kind == "new_source_ip":
        source_ip = signal.get("source_ip")
        try:
            address = ipaddress.ip_address(source_ip)
            internal_address = (
                address.is_loopback
                or address.is_link_local
                or any(
                    address.version == network.version and address in network
                    for network in PRIVATE_NETWORKS
                )
            )
        except (TypeError, ValueError):
            internal_address = False

        has_corroboration = any(
            candidate is not signal
            and candidate["kind"]
            in {"network_alert", "repeated_failed_login", "clearance_violation"}
            for candidate in corroborating_signals
        )
        if internal_address and not has_corroboration:
            classification = "Benign"
            reason = (
                "The newly observed source is a private, loopback, or link-local "
                "address with no corroborating alert or security-audit signal."
            )
            false_positive_note = (
                "Address scope alone cannot prove benign intent; confirm local inventory and expected activity."
            )
        else:
            classification = "Low"
            reason = (
                "The source IP is absent from earlier available packet records; "
                "novelty alone is not evidence of an attack."
            )
            false_positive_note = (
                "New devices, DHCP changes, VPNs, NAT, or incomplete historical capture can make a known source appear new."
            )
    else:
        raise ValueError(f"Unsupported anomaly signal kind: {kind}")

    return {
        "classification": classification,
        "classification_reason": reason,
        "recommended_action": CLASSIFICATION_ACTIONS[classification],
        "possible_false_positive": True,
        "false_positive_note": false_positive_note,
        "interpretation": "Heuristic signal only; not a confirmed attack.",
    }


def get_suspicious_activity(
    conn,
    user: CurrentUser,
    start_time=None,
    end_time=None,
    window_hours=24,
    source_ip=None,
    capture_source=None,
    page=1,
    page_size=50,
):
    packet_period = _resolve_packet_period(
        conn, start_time, end_time, window_hours
    )
    event_period = _resolve_event_period(start_time, end_time, window_hours)
    packet_signals, packet_history = _new_source_signals(
        conn, packet_period, source_ip, capture_source
    )
    alert_signals, alerts_truncated = _existing_alert_signals(
        conn, event_period, source_ip, capture_source
    )
    login_signals, login_truncated = _failed_login_signals(
        conn, user, event_period, source_ip
    )
    clearance_signals, clearance_truncated = _clearance_violation_signals(
        conn, user, event_period, source_ip
    )
    signals = (
        packet_signals
        + alert_signals
        + login_signals
        + clearance_signals
    )
    signals.sort(
        key=lambda item: (
            _as_utc(item["detected_at"]) or datetime.min.replace(tzinfo=timezone.utc),
            item["signal_id"],
        ),
        reverse=True,
    )

    for signal in signals:
        related = _corroborating_signals(signal, signals)
        signal.update(classify_activity(signal, related))
        signal["detected_at"] = _iso(_as_utc(signal["detected_at"]))

    offset = (page - 1) * page_size
    page_items = signals[offset:offset + page_size]
    truncated_sources = []
    if packet_history.get("truncated"):
        truncated_sources.append("new_source_ips")
    if alerts_truncated:
        truncated_sources.append("network_alerts")
    if login_truncated:
        truncated_sources.append("failed_logins")
    if clearance_truncated:
        truncated_sources.append("clearance_violations")

    return {
        "items": page_items,
        "total": len(signals),
        "page": page,
        "page_size": page_size,
        "truncated": bool(truncated_sources),
        "truncated_sources": truncated_sources,
        "packet_period": {
            "start": _iso(packet_period[0]) if packet_period else None,
            "end": _iso(packet_period[1]) if packet_period else None,
        },
        "security_event_period": {
            "start": _iso(event_period[0]),
            "end": _iso(event_period[1]),
        },
        "new_source_history": packet_history,
        "detection_notice": "Signals and classifications are deterministic heuristics; none of them confirms an attack.",
    }


def get_anomaly_classifications(
    conn,
    user: CurrentUser,
    start_time=None,
    end_time=None,
    window_hours=24,
    source_ip=None,
    capture_source=None,
    page=1,
    page_size=50,
):
    result = get_suspicious_activity(
        conn,
        user,
        start_time=start_time,
        end_time=end_time,
        window_hours=window_hours,
        source_ip=source_ip,
        capture_source=capture_source,
        page=page,
        page_size=page_size,
    )
    counts = {
        "Critical": 0,
        "High": 0,
        "Medium": 0,
        "Low": 0,
        "Benign": 0,
    }
    for item in result["items"]:
        counts[item["classification"]] += 1
    result["classification_counts"] = counts
    result["classification_count_scope"] = "current page"
    return result


def _pattern_key(row):
    return (
        row["source_ip"],
        row["destination_ip"],
        row["source_port"],
        row["destination_port"],
        row["protocol"],
    )


def _pattern_item(row, protocol_name=None):
    protocol, _, confidence = network_service.classify_protocol(
        row["protocol"], row["source_port"], row["destination_port"]
    )
    return {
        "source_ip": row["source_ip"],
        "destination_ip": row["destination_ip"],
        "source_port": row["source_port"],
        "destination_port": row["destination_port"],
        "protocol": protocol_name or protocol,
        "raw_protocol": row["protocol"],
        "protocol_confidence": confidence,
        "packet_count": int(row["packet_count"]),
        "traffic_bytes": int(row["traffic_bytes"] or 0),
        "first_seen": _iso(row["first_seen"]),
        "last_seen": _iso(row["last_seen"]),
    }


def _top_dimension(conn, column, where_sql, params, limit):
    allowed = {
        "source_ip": "source_ip",
        "destination_ip": "destination_ip",
        "destination_port": "destination_port",
    }
    if column not in allowed:
        raise ValueError(f"Unsupported pattern dimension: {column}")
    field = allowed[column]
    with conn.cursor() as cursor:
        cursor.execute(
            f"""
            SELECT {field} AS value, COUNT(*) AS packet_count,
                   COALESCE(SUM(packet_size), 0) AS traffic_bytes,
                   MIN(packet_timestamp) AS first_seen,
                   MAX(packet_timestamp) AS last_seen
            FROM public.network_packets
            {where_sql}
              {"AND" if where_sql else "WHERE"} {field} IS NOT NULL
            GROUP BY {field}
            ORDER BY packet_count DESC, {field} ASC
            LIMIT %s
            """,
            (params or []) + [limit],
        )
        rows = cursor.fetchall()
    return [
        {
            "value": row["value"],
            "packet_count": int(row["packet_count"]),
            "traffic_bytes": int(row["traffic_bytes"] or 0),
            "first_seen": _iso(row["first_seen"]),
            "last_seen": _iso(row["last_seen"]),
        }
        for row in rows
    ]


def _protocol_frequencies(conn, where_sql, params, limit):
    with conn.cursor() as cursor:
        cursor.execute(
            f"""
            SELECT protocol, source_port, destination_port,
                   COUNT(*) AS packet_count,
                   COALESCE(SUM(packet_size), 0) AS traffic_bytes
            FROM public.network_packets
            {where_sql}
            GROUP BY protocol, source_port, destination_port
            ORDER BY packet_count DESC
            LIMIT %s
            """,
            (params or []) + [max(limit * 10, 100)],
        )
        rows = cursor.fetchall()

    grouped = {}
    for row in rows:
        name, _, _ = network_service.classify_protocol(
            row["protocol"], row["source_port"], row["destination_port"]
        )
        item = grouped.setdefault(
            name, {"protocol": name, "packet_count": 0, "traffic_bytes": 0}
        )
        item["packet_count"] += int(row["packet_count"])
        item["traffic_bytes"] += int(row["traffic_bytes"] or 0)
    return sorted(
        grouped.values(),
        key=lambda item: (-item["packet_count"], item["protocol"]),
    )[:limit]


def _protocol_distribution(conn, where_sql, params):
    with conn.cursor() as cursor:
        cursor.execute(
            f"""
            SELECT CASE
                       WHEN UPPER(COALESCE(protocol, '')) LIKE 'TCP%%' THEN 'TCP'
                       WHEN UPPER(COALESCE(protocol, '')) LIKE 'UDP%%' THEN 'UDP'
                       WHEN UPPER(COALESCE(protocol, '')) LIKE 'ICMP%%' THEN 'ICMP'
                       ELSE 'Other'
                   END AS protocol_family,
                   COUNT(*) AS packet_count
            FROM public.network_packets
            {where_sql}
            GROUP BY protocol_family
            """,
            params or None,
        )
        rows = cursor.fetchall()

    counts = {
        row["protocol_family"]: int(row["packet_count"])
        for row in rows
    }
    return [
        {"protocol": name, "packet_count": counts.get(name, 0)}
        for name in ("TCP", "UDP", "ICMP", "Other")
    ]


def _communication_flows(conn, where_sql, params, limit=12):
    with conn.cursor() as cursor:
        cursor.execute(
            f"""
            SELECT source_ip, destination_ip,
                   COUNT(*) AS packet_count,
                   STRING_AGG(
                       DISTINCT COALESCE(protocol, 'Unknown'),
                       ', ' ORDER BY COALESCE(protocol, 'Unknown')
                   ) AS protocols,
                   MIN(packet_timestamp) AS first_seen,
                   MAX(packet_timestamp) AS last_seen
            FROM public.network_packets
            {where_sql}
              AND source_ip IS NOT NULL
              AND destination_ip IS NOT NULL
            GROUP BY source_ip, destination_ip
            ORDER BY packet_count DESC, source_ip, destination_ip
            LIMIT %s
            """,
            (params or []) + [limit],
        )
        rows = cursor.fetchall()

    return [
        {
            "source_ip": row["source_ip"],
            "destination_ip": row["destination_ip"],
            "packet_count": int(row["packet_count"]),
            "protocols": row["protocols"] or "Unknown",
            "first_seen": _iso(row["first_seen"]),
            "last_seen": _iso(row["last_seen"]),
        }
        for row in rows
    ]


def _packet_trend(conn, where_sql, params, bucket_seconds):
    with conn.cursor() as cursor:
        cursor.execute(
            f"""
            SELECT TO_TIMESTAMP(
                       FLOOR(EXTRACT(EPOCH FROM packet_timestamp) / %s) * %s
                   ) AS bucket,
                   COUNT(*) AS packet_count
            FROM public.network_packets
            {where_sql}
            GROUP BY bucket
            ORDER BY bucket
            """,
            [bucket_seconds, bucket_seconds] + (params or []),
        )
        rows = cursor.fetchall()

    return [
        {
            "bucket": _iso(row["bucket"]),
            "packet_count": int(row["packet_count"]),
        }
        for row in rows
    ]


def _repeated_communication_pairs(
    conn,
    where_sql,
    params,
    current_start,
    period_seconds,
    limit,
):
    with conn.cursor() as cursor:
        cursor.execute(
            f"""
            SELECT source_ip, destination_ip,
                   COUNT(*) AS packet_count,
                   COUNT(*) FILTER (
                       WHERE packet_timestamp >= %s
                   ) AS current_packet_count,
                   COUNT(*) FILTER (
                       WHERE packet_timestamp < %s
                   ) AS historical_packet_count,
                   COUNT(DISTINCT CASE
                       WHEN packet_timestamp < %s THEN GREATEST(
                           0,
                           CEIL(EXTRACT(EPOCH FROM (%s - packet_timestamp))
                                / %s)::integer - 1
                       )
                   END) AS historical_active_windows,
                   STRING_AGG(
                       DISTINCT COALESCE(protocol, 'Unknown'),
                       ', ' ORDER BY COALESCE(protocol, 'Unknown')
                   ) AS protocols
            FROM public.network_packets
            {where_sql}
              AND source_ip IS NOT NULL
              AND destination_ip IS NOT NULL
            GROUP BY source_ip, destination_ip
            HAVING COUNT(*) > 1
            ORDER BY packet_count DESC, source_ip, destination_ip
            LIMIT %s
            """,
            [
                current_start,
                current_start,
                current_start,
                current_start,
                period_seconds,
            ]
            + (params or [])
            + [limit + 1],
        )
        rows = cursor.fetchall()

    return [
        {
            "source_ip": row["source_ip"],
            "destination_ip": row["destination_ip"],
            "packet_count": int(row["packet_count"]),
            "current_packet_count": int(row["current_packet_count"]),
            "historical_packet_count": int(row["historical_packet_count"]),
            "historical_active_windows": int(row["historical_active_windows"]),
            "protocols": row["protocols"] or "Unknown",
        }
        for row in rows[:limit]
    ], len(rows) > limit


def get_patterns(
    conn,
    start_time=None,
    end_time=None,
    window_hours=24,
    history_windows=7,
    source_ip=None,
    destination_ip=None,
    ip_address=None,
    protocol=None,
    capture_source=None,
    top_n=10,
):
    period = _resolve_packet_period(conn, start_time, end_time, window_hours)
    if period is None:
        return {
            "status": "no_data",
            "reason": (
                "No timestamped network traffic data is available. Start packet "
                "collection from the Network Traffic tab to populate Pattern Recognition."
            ),
            "patterns": [],
            "frequent_source_ips": [],
            "frequent_destination_ips": [],
            "frequent_destination_ports": [],
            "frequent_protocols": [],
            "protocol_distribution": [],
            "communication_flows": [],
            "packet_trend": [],
            "repeated_communications": [],
            "repeated_communications_truncated": False,
            "baseline": {"available": False, "reason": "No packet history is available."},
        }

    current_start, current_end = period
    period_length = current_end - current_start
    period_seconds = max(1, int(period_length.total_seconds()))
    history_start = current_start - period_length * history_windows
    current_where, current_params = _packet_filters(
        source_ip,
        destination_ip,
        ip_address,
        protocol,
        current_start,
        current_end,
        capture_source,
    )
    history_where, history_params = _packet_filters(
        source_ip,
        destination_ip,
        ip_address,
        protocol,
        history_start,
        current_start - timedelta(microseconds=1),
        capture_source,
    )
    repeated_where, repeated_params = _packet_filters(
        source_ip,
        destination_ip,
        ip_address,
        protocol,
        history_start,
        current_end,
        capture_source,
    )
    current_limit = max(top_n * 5, 50)
    history_limit = max(top_n * 10, 100)

    with conn.cursor() as cursor:
        cursor.execute(
            f"""
            SELECT COUNT(DISTINCT GREATEST(
                0,
                CEIL(EXTRACT(EPOCH FROM (%s - packet_timestamp)) / %s)::integer - 1
            )) AS observed_windows
            FROM public.network_packets
            {history_where}
            """,
            [current_start, period_seconds] + (history_params or []),
        )
        observed_windows = int(cursor.fetchone()["observed_windows"] or 0)
        cursor.execute(
            f"""
            SELECT source_ip, destination_ip, source_port, destination_port, protocol,
                   COUNT(*) AS packet_count,
                   COALESCE(SUM(packet_size), 0) AS traffic_bytes,
                   MIN(packet_timestamp) AS first_seen,
                   MAX(packet_timestamp) AS last_seen
            FROM public.network_packets
            {current_where}
            GROUP BY source_ip, destination_ip, source_port, destination_port, protocol
            ORDER BY packet_count DESC, traffic_bytes DESC,
                     source_ip ASC NULLS LAST, destination_ip ASC NULLS LAST
            LIMIT %s
            """,
            (current_params or []) + [current_limit],
        )
        current_rows = cursor.fetchall()
        cursor.execute(
            f"""
            SELECT source_ip, destination_ip, source_port, destination_port, protocol,
                   COUNT(*) AS packet_count,
                   COALESCE(SUM(packet_size), 0) AS traffic_bytes,
                   MIN(packet_timestamp) AS first_seen,
                   MAX(packet_timestamp) AS last_seen,
                   COUNT(DISTINCT GREATEST(
                       0,
                       CEIL(EXTRACT(EPOCH FROM (%s - packet_timestamp)) / %s)::integer - 1
                   )) AS active_windows
            FROM public.network_packets
            {history_where}
            GROUP BY source_ip, destination_ip, source_port, destination_port, protocol
            ORDER BY packet_count DESC, traffic_bytes DESC,
                     source_ip ASC NULLS LAST, destination_ip ASC NULLS LAST
            LIMIT %s
            """,
            [current_start, period_seconds] + (history_params or []) + [history_limit],
        )
        history_rows = cursor.fetchall()

    current_map = {_pattern_key(row): row for row in current_rows}
    history_map = {_pattern_key(row): row for row in history_rows}
    baseline_available = observed_windows >= min(MIN_BASELINE_WINDOWS, history_windows)
    patterns = []
    for key in set(current_map) | set(history_map):
        current = current_map.get(key)
        historical = history_map.get(key)
        row = current or historical
        current_count = int(current["packet_count"]) if current else 0
        historical_count = int(historical["packet_count"]) if historical else 0
        active_windows = int(historical["active_windows"]) if historical else 0
        average = (
            round(historical_count / observed_windows, 2)
            if baseline_available and observed_windows
            else None
        )
        if not baseline_available:
            comparison = "insufficient_history"
        elif average is not None and current_count >= max(5, math.ceil(average * 2)):
            comparison = "above_baseline"
        else:
            comparison = "within_baseline"

        current_item = _pattern_item(current or row)
        current_item.update(
            {
                "packet_count": current_count,
                "traffic_bytes": int(current["traffic_bytes"] or 0) if current else 0,
                "historical_packet_count": historical_count,
                "historical_traffic_bytes": (
                    int(historical["traffic_bytes"] or 0) if historical else 0
                ),
                "historical_active_windows": active_windows,
                "recurring": active_windows >= 2,
                "historical_average_packets_per_observed_window": average,
                "baseline_comparison": comparison,
                "first_seen": _iso(
                    min(
                        [value for value in (
                            current["first_seen"] if current else None,
                            historical["first_seen"] if historical else None,
                        ) if value is not None]
                    )
                ),
                "last_seen": _iso(
                    max(
                        [value for value in (
                            current["last_seen"] if current else None,
                            historical["last_seen"] if historical else None,
                        ) if value is not None]
                    )
                ),
            }
        )
        patterns.append(current_item)

    patterns.sort(
        key=lambda item: (
            item["packet_count"],
            item["historical_packet_count"],
            item["source_ip"] or "",
            item["destination_ip"] or "",
        ),
        reverse=True,
    )
    patterns = patterns[:top_n]
    bucket_seconds = max(
        60,
        math.ceil(period_seconds / (48 * 60)) * 60,
    )
    frequent_source_ips = _top_dimension(
        conn, "source_ip", current_where, current_params, top_n
    )
    frequent_destination_ips = _top_dimension(
        conn, "destination_ip", current_where, current_params, top_n
    )
    frequent_destination_ports = _top_dimension(
        conn, "destination_port", current_where, current_params, top_n
    )
    frequent_protocols = _protocol_frequencies(
        conn, current_where, current_params, top_n
    )
    protocol_distribution = _protocol_distribution(
        conn, current_where, current_params
    )
    communication_flows = _communication_flows(
        conn, current_where, current_params
    )
    packet_trend = _packet_trend(
        conn, current_where, current_params, bucket_seconds
    )
    repeated_communications, repeated_communications_truncated = (
        _repeated_communication_pairs(
            conn,
            repeated_where,
            repeated_params,
            current_start,
            period_seconds,
            top_n,
        )
    )

    return {
        "status": "available" if baseline_available else "insufficient_history",
        "period": {"start": _iso(current_start), "end": _iso(current_end)},
        "historical_period": {
            "start": _iso(history_start),
            "end": _iso(current_start),
            "requested_windows": history_windows,
        },
        "baseline": {
            "available": baseline_available,
            "observed_historical_windows": observed_windows,
            "minimum_observed_windows": min(MIN_BASELINE_WINDOWS, history_windows),
            "definition": (
                "Historical average is packets per observed equal-length window; "
                "unobserved capture windows are excluded."
            ),
            "comparison_rule": (
                "Above baseline means at least five current packets and at least "
                "twice the historical average per observed window."
            ),
            "reason": None if baseline_available else (
                f"Fewer than {min(MIN_BASELINE_WINDOWS, history_windows)} distinct historical windows contain packet data."
            ),
        },
        "patterns": patterns,
        "frequent_source_ips": frequent_source_ips,
        "frequent_destination_ips": frequent_destination_ips,
        "frequent_destination_ports": frequent_destination_ports,
        "frequent_protocols": frequent_protocols,
        "protocol_distribution": protocol_distribution,
        "communication_flows": communication_flows,
        "packet_trend": {
            "bucket_seconds": bucket_seconds,
            "items": packet_trend,
        },
        "repeated_communications": repeated_communications,
        "repeated_communications_truncated": repeated_communications_truncated,
        "truncated": len(current_rows) >= current_limit or len(history_rows) >= history_limit,
    }
