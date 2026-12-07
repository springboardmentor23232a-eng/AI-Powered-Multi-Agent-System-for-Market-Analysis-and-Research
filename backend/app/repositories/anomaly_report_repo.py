REPORT_SELECT = """
    SELECT r.id, r.title, r.description, r.source_ip, r.destination_ip,
           r.related_anomaly_id, r.related_alert_id, r.severity, r.status,
           r.reported_by, r.reporter_username, r.reporter_full_name,
           r.team_id, r.team_name, r.reported_at, r.updated_at,
           d.id AS decision_id, d.decision, d.decision_note, d.decided_at,
           d.reviewer_user_id, d.reviewer_username, d.reviewer_full_name
    FROM suspicious_activity_reports r
    LEFT JOIN suspicious_activity_report_decisions d ON d.report_id = r.id
"""


def alert_exists(conn, alert_id: int) -> bool:
    with conn.cursor() as cur:
        cur.execute("SELECT 1 FROM network_alerts WHERE id = %s", (alert_id,))
        return cur.fetchone() is not None


def create_report(conn, fields: dict, actor, team_id: int):
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO suspicious_activity_reports (
                title, description, source_ip, destination_ip,
                related_anomaly_id, related_alert_id, severity,
                reported_by, reporter_username, reporter_full_name,
                team_id, team_name
            )
            SELECT %s, %s, %s, %s, %s, %s, %s,
                   u.id, u.username, u.full_name, t.id, t.team_name
            FROM users u
            JOIN teams t ON t.id = %s
            JOIN team_members tm ON tm.team_id = t.id AND tm.user_id = u.id
            WHERE u.id = %s
            RETURNING id
            """,
            (
                fields["title"],
                fields["description"],
                fields.get("source_ip"),
                fields.get("destination_ip"),
                fields.get("related_anomaly_id"),
                fields.get("related_alert_id"),
                fields["severity"],
                team_id,
                actor.id,
            ),
        )
        row = cur.fetchone()
    if row is None:
        return None
    return get_report(conn, row["id"])


def _list_reports(conn, where_sql: str, params: list, page: int, page_size: int):
    with conn.cursor() as cur:
        cur.execute(
            f"SELECT COUNT(*) AS total FROM suspicious_activity_reports r {where_sql}",
            params,
        )
        total = cur.fetchone()["total"]
        cur.execute(
            f"""
            {REPORT_SELECT}
            {where_sql}
            ORDER BY r.reported_at DESC, r.id DESC
            LIMIT %s OFFSET %s
            """,
            params + [page_size, (page - 1) * page_size],
        )
        rows = cur.fetchall()
    return rows, total


def list_reports_for_reporter(
    conn, reporter_id: int, team_id: int | None, status_filter: str | None,
    page: int, page_size: int,
):
    where = ["r.reported_by = %s"]
    params = [reporter_id]
    if team_id is not None:
        where.append("r.team_id = %s")
        params.append(team_id)
    if status_filter:
        where.append("r.status = %s")
        params.append(status_filter)
    return _list_reports(conn, "WHERE " + " AND ".join(where), params, page, page_size)


def list_reports_for_team_lead(
    conn, lead_user_id: int, team_id: int | None, status_filter: str | None,
    page: int, page_size: int,
):
    where = ["EXISTS (SELECT 1 FROM teams t WHERE t.id = r.team_id AND t.lead_user_id = %s)"]
    params = [lead_user_id]
    if team_id is not None:
        where.append("r.team_id = %s")
        params.append(team_id)
    if status_filter:
        where.append("r.status = %s")
        params.append(status_filter)
    return _list_reports(conn, "WHERE " + " AND ".join(where), params, page, page_size)


def list_all_reports(
    conn, team_id: int | None, status_filter: str | None, page: int, page_size: int
):
    where = []
    params = []
    if team_id is not None:
        where.append("r.team_id = %s")
        params.append(team_id)
    if status_filter:
        where.append("r.status = %s")
        params.append(status_filter)
    where_sql = "WHERE " + " AND ".join(where) if where else ""
    return _list_reports(conn, where_sql, params, page, page_size)


def get_report(conn, report_id: int):
    with conn.cursor() as cur:
        cur.execute(f"{REPORT_SELECT} WHERE r.id = %s", (report_id,))
        return cur.fetchone()


def get_report_for_update(conn, report_id: int):
    with conn.cursor() as cur:
        cur.execute(
            f"{REPORT_SELECT} WHERE r.id = %s FOR UPDATE OF r",
            (report_id,),
        )
        return cur.fetchone()


def record_decision(
    conn,
    report_id: int,
    team_id: int | None,
    team_name: str,
    reviewer,
    decision: str,
    decision_note: str | None,
):
    new_status = "action_required" if decision == "take_action" else "dismissed"
    with conn.cursor() as cur:
        cur.execute(
            """
            UPDATE suspicious_activity_reports
            SET status = %s, updated_at = now()
            WHERE id = %s AND status = 'submitted'
            RETURNING id
            """,
            (new_status, report_id),
        )
        if cur.fetchone() is None:
            return None
        cur.execute(
            """
            INSERT INTO suspicious_activity_report_decisions (
                report_id, team_id, team_name, reviewer_user_id,
                reviewer_username, reviewer_full_name, decision, decision_note
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                report_id,
                team_id,
                team_name,
                reviewer.id,
                reviewer.username,
                reviewer.full_name,
                decision,
                decision_note,
            ),
        )
    return get_report(conn, report_id)
