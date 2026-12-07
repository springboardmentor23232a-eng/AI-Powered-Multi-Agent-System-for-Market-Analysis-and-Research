from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, Path, Query, Response, Request
from fastapi.responses import StreamingResponse
from typing import Literal
from .. import database
from ..dependencies import (
    CurrentUser,
    get_current_user,
    get_db,
    require_permissions,
    require_resource_access,
)
from ..models.schemas import (
    ReportDismiss,
    ReportTakeAction,
    SuspiciousActivityReportCreate,
)
from ..services import (
    anomaly_report_service,
    anomaly_service,
    audit_service,
    network_service,
    capture_service,
    detection_service,
)

router = APIRouter(prefix="/network", tags=["network"])
VIEW = require_permissions("network.view")
ANALYZE = require_permissions("network.analyze")
BEHAVIOR = require_resource_access("network.behavior", "network.view")
REPORT = require_permissions("reports.generate")
ALERT_VIEW = require_permissions("alerts.view")
ALERT_MANAGE = require_permissions("alerts.manage")
SUSPICIOUS_ACTIVITY = require_resource_access(
    lambda user: "audit.full" if user.is_admin else "network.alerts",
    "alerts.view",
    "audit.view",
)
ANOMALY_REPORT_CLEARANCE = require_resource_access("network.alerts")


def _client_ip(request: Request) -> str | None:
    fwd = request.headers.get("x-forwarded-for")
    if fwd:
        return fwd.split(",")[0].strip()
    return request.client.host if request.client else None


def _anomaly_report_access(
    request: Request,
    user: CurrentUser = Depends(get_current_user),
    conn=Depends(get_db),
):
    is_decision = (
        request.url.path.endswith("/take-action")
        or request.url.path.endswith("/dismiss")
    )
    is_submit = (
        request.method == "POST"
        and request.url.path.endswith("/suspicious-reports")
    )
    if is_submit:
        allowed = (
            "security_analyst" in user.roles
            and anomaly_report_service.REPORT_SUBMIT_PERMISSION in user.permissions
        )
        denied_action = "anomaly.report.submission_denied"
    elif is_decision:
        allowed = (
            "team_lead" in user.roles
            and anomaly_report_service.REPORT_REVIEW_PERMISSION in user.permissions
        )
        denied_action = "anomaly.report.decision_denied"
    else:
        allowed = (
            (
                "security_analyst" in user.roles
                or "team_lead" in user.roles
            )
            and anomaly_report_service.REPORT_VIEW_PERMISSION in user.permissions
        ) or (
            "administrator" in user.roles
            and anomaly_report_service.REPORT_OVERSIGHT_PERMISSION in user.permissions
        )
        denied_action = "anomaly.report.access_denied"

    report_id = request.path_params.get("report_id")
    raw_team_id = request.query_params.get("team_id")
    team_id = int(raw_team_id) if raw_team_id and raw_team_id.isdigit() else None
    if not allowed:
        audit_service.log(
            conn,
            actor_user_id=user.id,
            action=denied_action,
            target_type="anomaly_report",
            target_id=report_id or team_id,
            status="failure",
            details={
                "report_id": report_id,
                "team_id": team_id,
                "reason": "missing_report_permission",
            },
            ip_address=_client_ip(request),
        )
        conn.commit()
        raise HTTPException(
            status_code=403,
            detail="You are not authorized to access this report operation",
        )

    try:
        return ANOMALY_REPORT_CLEARANCE(request, user, conn)
    except HTTPException as exc:
        if exc.status_code == 403:
            action = (
                "anomaly.report.decision_denied"
                if is_decision
                else "anomaly.report.submission_denied"
                if is_submit
                else "anomaly.report.access_denied"
            )
            audit_service.log(
                conn,
                actor_user_id=user.id,
                action=action,
                target_type="anomaly_report",
                target_id=report_id or team_id,
                status="failure",
                details={
                    "report_id": report_id,
                    "team_id": team_id,
                    "reason": "clearance_denied",
                },
                ip_address=_client_ip(request),
            )
            conn.commit()
        raise


ANOMALY_REPORT_ACCESS = _anomaly_report_access


@router.get("/interfaces")
def network_interfaces(
    user: CurrentUser = Depends(VIEW),
):
    return {"interfaces": capture_service.capture_manager.discover_interfaces()}


@router.post("/capture/start")
def start_capture(
    interface_id: str,
    user: CurrentUser = Depends(ANALYZE),
    conn=Depends(get_db),
):
    return capture_service.capture_manager.start(conn, user, interface_id)


@router.post("/capture/stop")
def stop_capture(
    session_id: str | None = None,
    user: CurrentUser = Depends(ANALYZE),
    conn=Depends(get_db),
):
    return capture_service.capture_manager.stop(conn, session_id)


@router.get("/capture/status")
def capture_status(
    user: CurrentUser = Depends(VIEW),
):
    return capture_service.capture_manager.get_status()


@router.get("/summary")
def network_summary(
    user: CurrentUser = Depends(VIEW),
    conn=Depends(get_db),
):
    return network_service.get_network_summary(conn)


@router.get("/protocols")
def protocols(
    user: CurrentUser = Depends(ANALYZE),
    conn=Depends(get_db),
):
    return network_service.get_protocol_statistics(conn)


@router.get("/packets")
def packets(
    source_ip: str | None = Query(default=None, max_length=45),
    destination_ip: str | None = Query(default=None, max_length=45),
    ip_address: str | None = Query(default=None, max_length=45),
    protocol: str | None = Query(default=None, max_length=50),
    source_port: int | None = Query(default=None, ge=0, le=65535),
    destination_port: int | None = Query(default=None, ge=0, le=65535),
    port: int | None = Query(default=None, ge=0, le=65535),
    start_time: str | None = Query(default=None),
    end_time: str | None = Query(default=None),
    capture_source: Literal["historical_import", "live_capture"] | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=500),
    user: CurrentUser = Depends(ANALYZE),
    conn=Depends(get_db),
):
    return network_service.get_packets(
        conn, source_ip, destination_ip, ip_address, protocol,
        source_port, destination_port, port, start_time, end_time,
        page, page_size, capture_source,
    )


@router.get("/packets/export.csv")
def export_packets_csv(
    source_ip: str | None = Query(default=None, max_length=45),
    destination_ip: str | None = Query(default=None, max_length=45),
    ip_address: str | None = Query(default=None, max_length=45),
    protocol: str | None = Query(default=None, max_length=50),
    source_port: int | None = Query(default=None, ge=0, le=65535),
    destination_port: int | None = Query(default=None, ge=0, le=65535),
    port: int | None = Query(default=None, ge=0, le=65535),
    start_time: str | None = Query(default=None),
    end_time: str | None = Query(default=None),
    capture_source: Literal["historical_import", "live_capture", "combined"] = "combined",
    user: CurrentUser = Depends(REPORT),
):
    def stream():
        conn = database.get_connection()
        try:
            yield from network_service.iter_packet_csv(
                conn,
                source_ip,
                destination_ip,
                ip_address,
                protocol,
                source_port,
                destination_port,
                port,
                start_time,
                end_time,
                capture_source,
            )
        finally:
            database.put_connection(conn)

    return StreamingResponse(
        stream(),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="netshield-network-packets.csv"',
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/ips")
def ip_statistics(
    user: CurrentUser = Depends(ANALYZE),
    conn=Depends(get_db),
):
    return network_service.get_ip_statistics(conn)


@router.get("/directions")
def directions(
    user: CurrentUser = Depends(ANALYZE),
    conn=Depends(get_db),
):
    return network_service.get_direction_statistics(conn)


@router.get("/timeline")
def timeline(
    bucket: Literal["minute", "hour", "day"] = "hour",
    start_time: str | None = Query(default=None),
    end_time: str | None = Query(default=None),
    user: CurrentUser = Depends(ANALYZE),
    conn=Depends(get_db),
):
    return network_service.get_timeline(conn, bucket, start_time, end_time)


@router.get("/behavior")
def network_behavior(
    source_ip: str | None = Query(default=None, max_length=45),
    destination_ip: str | None = Query(default=None, max_length=45),
    ip_address: str | None = Query(default=None, max_length=45),
    protocol: str | None = Query(default=None, max_length=50),
    start_time: datetime | None = Query(default=None),
    end_time: datetime | None = Query(default=None),
    capture_source: Literal["historical_import", "live_capture", "combined"] | None = Query(default=None),
    sort_by: Literal[
        "packet_count", "traffic_bytes", "first_seen", "last_seen",
        "source_ip", "destination_ip", "source_port", "destination_port", "protocol",
    ] = "packet_count",
    sort_order: Literal["asc", "desc"] = "desc",
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=500),
    user: CurrentUser = Depends(BEHAVIOR),
    conn=Depends(get_db),
):
    return anomaly_service.get_network_behavior(
        conn,
        source_ip,
        destination_ip,
        ip_address,
        protocol,
        start_time,
        end_time,
        capture_source,
        sort_by,
        sort_order,
        page,
        page_size,
    )


@router.get("/patterns")
def communication_patterns(
    window_hours: int | None = Query(default=None, ge=1, le=8760),
    bucket: Literal["minute", "hour", "day"] = "hour",
    user: CurrentUser = Depends(BEHAVIOR),
    conn=Depends(get_db),
):
    return network_service.get_communication_patterns(conn, window_hours, bucket)


@router.get("/suspicious-activity")
def suspicious_activity(
    start_time: datetime | None = Query(default=None),
    end_time: datetime | None = Query(default=None),
    window_hours: int = Query(default=24, ge=1, le=168),
    source_ip: str | None = Query(default=None, max_length=45),
    capture_source: Literal["historical_import", "live_capture", "combined"] | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    user: CurrentUser = Depends(SUSPICIOUS_ACTIVITY),
    conn=Depends(get_db),
):
    return anomaly_service.get_suspicious_activity(
        conn,
        user,
        start_time,
        end_time,
        window_hours,
        source_ip,
        capture_source,
        page,
        page_size,
    )


@router.get("/anomaly-classifications")
def anomaly_classifications(
    start_time: datetime | None = Query(default=None),
    end_time: datetime | None = Query(default=None),
    window_hours: int = Query(default=24, ge=1, le=168),
    source_ip: str | None = Query(default=None, max_length=45),
    capture_source: Literal["historical_import", "live_capture", "combined"] | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    user: CurrentUser = Depends(SUSPICIOUS_ACTIVITY),
    conn=Depends(get_db),
):
    return anomaly_service.get_anomaly_classifications(
        conn,
        user,
        start_time,
        end_time,
        window_hours,
        source_ip,
        capture_source,
        page,
        page_size,
    )


@router.post("/suspicious-reports", status_code=201)
def submit_suspicious_report(
    payload: SuspiciousActivityReportCreate,
    request: Request,
    user: CurrentUser = Depends(ANOMALY_REPORT_ACCESS),
    conn=Depends(get_db),
):
    return anomaly_report_service.submit_report(
        conn, payload, user, _client_ip(request)
    )


@router.get("/suspicious-reports")
def list_suspicious_reports(
    request: Request,
    team_id: int | None = Query(default=None, gt=0),
    status_filter: Literal["submitted", "action_required", "dismissed"] | None = Query(
        default=None, alias="status"
    ),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    user: CurrentUser = Depends(ANOMALY_REPORT_ACCESS),
    conn=Depends(get_db),
):
    return anomaly_report_service.list_reports(
        conn,
        user,
        team_id,
        status_filter,
        page,
        page_size,
        _client_ip(request),
    )


@router.get("/suspicious-reports/{report_id}")
def get_suspicious_report(
    request: Request,
    report_id: int = Path(gt=0),
    user: CurrentUser = Depends(ANOMALY_REPORT_ACCESS),
    conn=Depends(get_db),
):
    return anomaly_report_service.get_report(
        conn, report_id, user, _client_ip(request)
    )


@router.post("/suspicious-reports/{report_id}/take-action")
def take_action_on_report(
    payload: ReportTakeAction,
    request: Request,
    report_id: int = Path(gt=0),
    user: CurrentUser = Depends(ANOMALY_REPORT_ACCESS),
    conn=Depends(get_db),
):
    return anomaly_report_service.decide_report(
        conn, report_id, "take_action", payload.note, user, _client_ip(request)
    )


@router.post("/suspicious-reports/{report_id}/dismiss")
def dismiss_suspicious_report(
    payload: ReportDismiss,
    request: Request,
    report_id: int = Path(gt=0),
    user: CurrentUser = Depends(ANOMALY_REPORT_ACCESS),
    conn=Depends(get_db),
):
    return anomaly_report_service.decide_report(
        conn, report_id, "dismiss", payload.reason, user, _client_ip(request)
    )


@router.get("/alerts")
def alerts(
    severity: Literal["informational", "low", "medium", "high"] | None = None,
    status: Literal["open", "acknowledged", "resolved"] | None = None,
    rule_name: str | None = Query(default=None, max_length=100),
    capture_source: Literal["historical_import", "live_capture"] | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=500),
    user: CurrentUser = Depends(ALERT_VIEW),
    conn=Depends(get_db),
):
    return detection_service.list_alerts(
        conn,
        severity,
        status,
        rule_name,
        capture_source,
        page,
        page_size,
    )


@router.get("/alerts/summary")
def alert_summary(
    user: CurrentUser = Depends(ALERT_VIEW),
    conn=Depends(get_db),
):
    return detection_service.get_summary(conn)


@router.post("/alerts/evaluate")
def evaluate_alerts(
    capture_source: Literal["historical_import", "live_capture"] = "live_capture",
    capture_id: str | None = None,
    user: CurrentUser = Depends(ALERT_MANAGE),
    conn=Depends(get_db),
):
    return detection_service.evaluate_packets(conn, capture_source, capture_id)


@router.get("/alerts/{alert_id}")
def alert_details(
    alert_id: int,
    user: CurrentUser = Depends(ALERT_VIEW),
    conn=Depends(get_db),
):
    return detection_service.get_alert(conn, alert_id)


@router.post("/alerts/{alert_id}/acknowledge")
def acknowledge_alert(
    alert_id: int,
    request: Request,
    user: CurrentUser = Depends(ALERT_MANAGE),
    conn=Depends(get_db),
):
    return detection_service.acknowledge_alert(
        conn, alert_id, user, _client_ip(request)
    )


@router.post("/alerts/{alert_id}/resolve")
def resolve_alert(
    alert_id: int,
    request: Request,
    user: CurrentUser = Depends(ALERT_MANAGE),
    conn=Depends(get_db),
):
    return detection_service.resolve_alert(
        conn, alert_id, user, _client_ip(request)
    )


@router.get("/system-status")
def system_status(
    user: CurrentUser = Depends(VIEW),
):
    return network_service.get_system_status()


@router.get("/report")
def report(
    user: CurrentUser = Depends(REPORT),
    conn=Depends(get_db),
):
    content = network_service.build_report(conn)
    return Response(
        content=content,
        media_type="application/json",
        headers={"Content-Disposition": 'attachment; filename="netshield-network-report.json"'},
    )
