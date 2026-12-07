-- NetShield AI - Module 3: analyst reports and Team Lead review
-- Additive only. Existing reports, alerts, teams, and audit records are preserved.

BEGIN;

INSERT INTO permissions (permission_code, module, description) VALUES
    ('anomaly.reports.submit', 'anomaly', 'Submit suspicious activity reports for member teams'),
    ('anomaly.reports.view', 'anomaly', 'View own or lead-team suspicious activity reports'),
    ('anomaly.reports.review', 'anomaly', 'Record Team Lead decisions on lead-team reports'),
    ('anomaly.reports.oversight', 'anomaly', 'View all suspicious activity reports for administrative oversight')
ON CONFLICT (permission_code) DO NOTHING;

INSERT INTO role_permissions (role_id, permission_id)
SELECT r.id, p.id
FROM roles r
JOIN permissions p ON p.permission_code IN (
    'anomaly.reports.submit',
    'anomaly.reports.view'
)
WHERE r.role_name = 'security_analyst'
ON CONFLICT DO NOTHING;

INSERT INTO role_permissions (role_id, permission_id)
SELECT r.id, p.id
FROM roles r
JOIN permissions p ON p.permission_code IN (
    'anomaly.reports.view',
    'anomaly.reports.review'
)
WHERE r.role_name = 'team_lead'
ON CONFLICT DO NOTHING;

INSERT INTO role_permissions (role_id, permission_id)
SELECT r.id, p.id
FROM roles r
JOIN permissions p ON p.permission_code = 'anomaly.reports.oversight'
WHERE r.role_name = 'administrator'
ON CONFLICT DO NOTHING;

CREATE TABLE IF NOT EXISTS suspicious_activity_reports (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    title VARCHAR(200) NOT NULL CHECK (length(btrim(title)) > 0),
    description TEXT NOT NULL CHECK (length(btrim(description)) > 0),
    source_ip VARCHAR(45),
    destination_ip VARCHAR(45),
    related_anomaly_id VARCHAR(160),
    related_alert_id BIGINT REFERENCES network_alerts(id) ON DELETE SET NULL,
    severity VARCHAR(20) NOT NULL
        CHECK (severity IN ('Critical', 'High', 'Medium', 'Low', 'Benign')),
    reported_by BIGINT REFERENCES users(id) ON DELETE SET NULL,
    reporter_username VARCHAR(50) NOT NULL,
    reporter_full_name VARCHAR(150) NOT NULL,
    team_id BIGINT REFERENCES teams(id) ON DELETE SET NULL,
    team_name VARCHAR(100) NOT NULL,
    status VARCHAR(30) NOT NULL DEFAULT 'submitted'
        CHECK (status IN ('submitted', 'action_required', 'dismissed')),
    reported_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS suspicious_activity_report_decisions (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    report_id BIGINT NOT NULL UNIQUE
        REFERENCES suspicious_activity_reports(id) ON DELETE RESTRICT,
    team_id BIGINT REFERENCES teams(id) ON DELETE SET NULL,
    team_name VARCHAR(100) NOT NULL,
    reviewer_user_id BIGINT REFERENCES users(id) ON DELETE SET NULL,
    reviewer_username VARCHAR(50) NOT NULL,
    reviewer_full_name VARCHAR(150) NOT NULL,
    decision VARCHAR(20) NOT NULL
        CHECK (decision IN ('take_action', 'dismiss')),
    decision_note TEXT,
    decided_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT suspicious_activity_dismiss_reason_required
        CHECK (
            decision <> 'dismiss'
            OR (decision_note IS NOT NULL AND length(btrim(decision_note)) > 0)
        )
);

CREATE INDEX IF NOT EXISTS idx_suspicious_reports_team_status
    ON suspicious_activity_reports(team_id, status, reported_at DESC);
CREATE INDEX IF NOT EXISTS idx_suspicious_reports_reporter
    ON suspicious_activity_reports(reported_by, reported_at DESC);
CREATE INDEX IF NOT EXISTS idx_suspicious_reports_related_alert
    ON suspicious_activity_reports(related_alert_id);
CREATE INDEX IF NOT EXISTS idx_suspicious_report_decisions_reviewer
    ON suspicious_activity_report_decisions(reviewer_user_id, decided_at DESC);

COMMIT;
