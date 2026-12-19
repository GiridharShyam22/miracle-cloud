"""Separate membership and permission catalogues from credentials."""

from sqlalchemy import text

from alembic import op

revision = "0002_members"
down_revision = "0001_secure_baseline"


def upgrade():
    op.execute("CREATE TABLE roles (name text PRIMARY KEY)")
    op.execute("CREATE TABLE permissions (name text PRIMARY KEY)")
    op.execute(
        "CREATE TABLE role_permissions (role text REFERENCES roles, permission text REFERENCES permissions, PRIMARY KEY(role,permission))"
    )
    mapping = {
        "viewer": "read",
        "analyst": "read export analyze",
        "cloud_admin": "read export analyze cloud approve execute",
        "org_admin": "read export analyze cloud approve execute members settings audit",
        "owner": "read export analyze cloud approve execute members settings audit ownership",
        "platform_admin": "platform",
    }
    conn = op.get_bind()
    for role, permissions in mapping.items():
        conn.execute(text("INSERT INTO roles VALUES(:r)"), dict(r=role))
        for permission in permissions.split():
            conn.execute(
                text("INSERT INTO permissions VALUES(:p) ON CONFLICT DO NOTHING"),
                dict(p=permission),
            )
            conn.execute(
                text("INSERT INTO role_permissions VALUES(:r,:p)"),
                dict(r=role, p=permission),
            )
    op.execute("GRANT SELECT ON roles,permissions,role_permissions TO nimbusiq_app")
    op.execute("""CREATE TABLE organization_members (
        org_id uuid NOT NULL REFERENCES organizations, user_id uuid NOT NULL,
        role text NOT NULL REFERENCES roles CHECK(role <> 'platform_admin'),
        is_active boolean NOT NULL DEFAULT true, created_at timestamptz NOT NULL DEFAULT now(),
        PRIMARY KEY(org_id,user_id),FOREIGN KEY(org_id,user_id) REFERENCES users(org_id,id))""")
    # Transactional DDL holds an exclusive lock throughout the owner-only backfill.
    op.execute("ALTER TABLE users NO FORCE ROW LEVEL SECURITY")
    op.execute(
        "INSERT INTO organization_members SELECT org_id,id,role,is_active,created_at FROM users"
    )
    op.execute("ALTER TABLE users DROP COLUMN role, DROP COLUMN is_active")
    op.execute("ALTER TABLE users FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE organization_members ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE organization_members FORCE ROW LEVEL SECURITY")
    for policy in ("PERMISSIVE", "RESTRICTIVE"):
        op.execute(f"""CREATE POLICY member_{policy} ON organization_members AS {policy} TO nimbusiq_app
            USING (org_id=NULLIF(current_setting('app.current_org_id',true),'')::uuid)
            WITH CHECK (org_id=NULLIF(current_setting('app.current_org_id',true),'')::uuid)""")
    op.execute(
        "GRANT SELECT,INSERT,UPDATE(role,is_active) ON organization_members TO nimbusiq_app"
    )
    op.execute(
        "CREATE UNIQUE INDEX one_owner ON organization_members(org_id) WHERE role='owner'"
    )
    op.execute("CREATE INDEX audit_by_org_time ON audit_logs(org_id,created_at DESC)")
    op.execute(
        "CREATE INDEX token_lookup ON users(org_id,action_hash) WHERE action_hash IS NOT NULL"
    )


def downgrade():
    raise RuntimeError("Restore from a verified backup")
