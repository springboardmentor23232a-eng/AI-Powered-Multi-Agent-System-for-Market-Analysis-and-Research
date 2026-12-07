-- NetShield AI - Security clearance and resource classification
-- Additive only. Existing users, permissions, and audit records are preserved.

BEGIN;

CREATE TABLE IF NOT EXISTS security_clearance_levels (
    clearance_level VARCHAR(20) PRIMARY KEY,
    level_order SMALLINT NOT NULL UNIQUE CHECK (level_order >= 0)
);

INSERT INTO security_clearance_levels (clearance_level, level_order) VALUES
    ('Public', 0),
    ('Internal', 1),
    ('Confidential', 2),
    ('Restricted', 3)
ON CONFLICT (clearance_level) DO NOTHING;

ALTER TABLE users
    ADD COLUMN IF NOT EXISTS clearance_level VARCHAR(20) NOT NULL DEFAULT 'Internal',
    ADD COLUMN IF NOT EXISTS clearance_is_custom BOOLEAN NOT NULL DEFAULT FALSE;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint
        WHERE conname = 'users_clearance_level_fkey'
          AND conrelid = 'users'::regclass
    ) THEN
        ALTER TABLE users
            ADD CONSTRAINT users_clearance_level_fkey
            FOREIGN KEY (clearance_level)
            REFERENCES security_clearance_levels (clearance_level);
    END IF;
END;
$$;

UPDATE users u
SET clearance_level = CASE
    WHEN EXISTS (
        SELECT 1
        FROM user_roles ur
        JOIN roles r ON r.id = ur.role_id
        WHERE ur.user_id = u.id AND r.role_name = 'administrator'
    ) THEN 'Restricted'
    WHEN EXISTS (
        SELECT 1
        FROM user_roles ur
        JOIN roles r ON r.id = ur.role_id
        WHERE ur.user_id = u.id
          AND r.role_name IN ('security_analyst', 'team_lead')
    ) THEN 'Confidential'
    ELSE 'Internal'
END
WHERE u.clearance_is_custom = FALSE;

CREATE TABLE IF NOT EXISTS security_resource_classifications (
    resource_key VARCHAR(120) PRIMARY KEY,
    classification VARCHAR(20) NOT NULL
        REFERENCES security_clearance_levels (clearance_level),
    description TEXT NOT NULL,
    updated_by BIGINT REFERENCES users(id) ON DELETE SET NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

INSERT INTO security_resource_classifications
    (resource_key, classification, description)
VALUES
    ('dashboard.statistics', 'Internal', 'Aggregated dashboard statistics'),
    ('network.behavior', 'Internal', 'Aggregated network behavior and pattern data'),
    ('network.packets', 'Confidential', 'Packet-level network metadata'),
    ('network.alerts', 'Confidential', 'Network alerts and alert details'),
    ('network.reports', 'Confidential', 'Network reports and packet exports'),
    ('network.capture', 'Confidential', 'Capture metadata and capture controls'),
    ('teams.data', 'Internal', 'Team and membership data'),
    ('users.administration', 'Restricted', 'User administration data'),
    ('roles.administration', 'Restricted', 'Role and permission administration data'),
    ('audit.team_scoped', 'Confidential', 'Team-scoped security audit logs'),
    ('audit.full', 'Restricted', 'Full security audit data'),
    ('identity.profile', 'Confidential', 'Authenticated account profile and security settings'),
    ('dashboard.team_statistics', 'Confidential', 'Dashboard data containing team-scoped audit summaries'),
    ('dashboard.admin_statistics', 'Restricted', 'Dashboard data containing full security audit summaries'),
    ('security.clearance_admin', 'Restricted', 'Clearance and resource classification administration')
ON CONFLICT (resource_key) DO NOTHING;

INSERT INTO permissions (permission_code, module, description) VALUES
    ('security.clearance.manage', 'security', 'Manage user clearance levels and resource classifications')
ON CONFLICT (permission_code) DO NOTHING;

INSERT INTO role_permissions (role_id, permission_id)
SELECT r.id, p.id
FROM roles r
JOIN permissions p ON p.permission_code = 'security.clearance.manage'
WHERE r.role_name = 'administrator'
ON CONFLICT DO NOTHING;

CREATE OR REPLACE FUNCTION sync_default_user_clearance()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    target_user_id BIGINT;
BEGIN
    IF TG_OP = 'DELETE' THEN
        target_user_id := OLD.user_id;
    ELSE
        target_user_id := NEW.user_id;
    END IF;

    UPDATE users u
    SET clearance_level = CASE
            WHEN EXISTS (
                SELECT 1
                FROM user_roles ur
                JOIN roles r ON r.id = ur.role_id
                WHERE ur.user_id = target_user_id
                  AND r.role_name = 'administrator'
            ) THEN 'Restricted'
            WHEN EXISTS (
                SELECT 1
                FROM user_roles ur
                JOIN roles r ON r.id = ur.role_id
                WHERE ur.user_id = target_user_id
                  AND r.role_name IN ('security_analyst', 'team_lead')
            ) THEN 'Confidential'
            ELSE 'Internal'
        END
    WHERE u.id = target_user_id
      AND u.clearance_is_custom = FALSE;

    RETURN NULL;
END;
$$;

DROP TRIGGER IF EXISTS user_roles_sync_default_clearance ON user_roles;
CREATE TRIGGER user_roles_sync_default_clearance
AFTER INSERT OR UPDATE OF role_id OR DELETE ON user_roles
FOR EACH ROW
EXECUTE FUNCTION sync_default_user_clearance();

CREATE INDEX IF NOT EXISTS idx_users_clearance_level
    ON users (clearance_level);

COMMIT;
