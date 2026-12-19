"""Fresh installation baseline. No global tenant bypass or public lookup grants."""

from pathlib import Path

from alembic import op

revision = "0001_secure_baseline"
down_revision = None


def upgrade():
    for ddl in Path(__file__).with_name("baseline.sql").read_text().split("-- next"):
        op.execute(ddl.strip())
    op.execute("REVOKE CREATE ON SCHEMA public FROM PUBLIC")
    op.execute(
        "CREATE TABLE login_routes(slug text PRIMARY KEY, tenant uuid UNIQUE REFERENCES organizations(id))"
    )
    op.execute("""CREATE FUNCTION route_insert() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER
      SET search_path=pg_catalog,pg_temp AS $$
      BEGIN INSERT INTO public.login_routes VALUES(NEW.slug,NEW.id); RETURN NEW; END $$""")
    op.execute(
        "CREATE TRIGGER route_created AFTER INSERT ON organizations FOR EACH ROW EXECUTE FUNCTION route_insert()"
    )
    op.execute("REVOKE ALL ON FUNCTION route_insert() FROM PUBLIC")
    op.execute("""CREATE FUNCTION login_route(text) RETURNS uuid LANGUAGE sql SECURITY DEFINER
      SET search_path=pg_catalog,pg_temp AS $$ SELECT tenant FROM public.login_routes WHERE slug=$1 $$""")
    op.execute("REVOKE ALL ON FUNCTION login_route(text) FROM PUBLIC")
    op.execute("GRANT EXECUTE ON FUNCTION login_route(text) TO nimbusiq_app")
    tables = "organizations users sessions mfa_factors cloud_accounts resources billing_records analysis_runs agent_run_logs recommendations approval_decisions execution_logs reports audit_logs"
    for table in tables.split():
        key = "id" if table == "organizations" else "org_id"
        rule = f"{key} = NULLIF(current_setting('app.current_org_id',true),'')::uuid"
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        for policy in ("PERMISSIVE", "RESTRICTIVE"):
            op.execute(
                f"CREATE POLICY tenant_{policy} ON {table} AS {policy} TO nimbusiq_app USING ({rule}) WITH CHECK ({rule})"
            )
        op.execute(f"GRANT SELECT ON {table} TO nimbusiq_app")
    op.execute(
        "GRANT INSERT ON organizations,users,sessions,mfa_factors,audit_logs,cloud_accounts,reports TO nimbusiq_app"
    )
    op.execute("GRANT UPDATE(name,monthly_budget_usd) ON organizations TO nimbusiq_app")
    op.execute(
        "GRANT UPDATE(role,is_active,password_hash,verified,action_hash,action_kind,action_expiry,mfa_enabled) ON users TO nimbusiq_app"
    )
    op.execute(
        "GRANT UPDATE(revoked_at,last_seen,mfa_verified,token_hash,csrf_token_hash) ON sessions TO nimbusiq_app"
    )
    op.execute("GRANT UPDATE ON mfa_factors TO nimbusiq_app")
    op.execute("GRANT DELETE ON cloud_accounts,reports TO nimbusiq_app")


def downgrade():
    raise RuntimeError("Restore an approved backup instead of dropping customer tables")
