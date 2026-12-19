"""AWS simulation history, tenant-scoped natural keys and least-privilege ingestion."""

from alembic import op

revision = "0003_simulated_aws"
down_revision = "0002_members"


def upgrade():
    op.execute("ALTER TABLE cloud_accounts ADD COLUMN last_synced_at timestamptz")
    op.execute(
        "CREATE UNIQUE INDEX billing_grain ON billing_records(org_id,cloud_account_id,usage_date,service_name,data_source)"
    )
    op.execute(
        "CREATE UNIQUE INDEX inventory_grain ON resources(org_id,cloud_account_id,external_id,data_source)"
    )
    op.execute("""CREATE TABLE monitoring_metrics (
        org_id uuid NOT NULL REFERENCES organizations(id), resource_id uuid NOT NULL,
        observed_on date NOT NULL, cpu_pct numeric(5,2) CHECK(cpu_pct BETWEEN 0 AND 100),
        memory_pct numeric(5,2) CHECK(memory_pct BETWEEN 0 AND 100),
        network_mb numeric(16,2) CHECK(network_mb>=0), storage_gb numeric(16,2) CHECK(storage_gb>=0),
        iops integer CHECK(iops>=0), created_at timestamptz NOT NULL DEFAULT now(),
        data_source text NOT NULL DEFAULT 'simulated' CHECK(data_source='simulated'),
        PRIMARY KEY(org_id,resource_id,observed_on),
        FOREIGN KEY(org_id,resource_id) REFERENCES resources(org_id,id) ON DELETE CASCADE)""")
    op.execute("ALTER TABLE monitoring_metrics ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE monitoring_metrics FORCE ROW LEVEL SECURITY")
    for mode in ("PERMISSIVE", "RESTRICTIVE"):
        op.execute(f"""CREATE POLICY metrics_{mode} ON monitoring_metrics AS {mode} TO nimbusiq_app
        USING(org_id=NULLIF(current_setting('app.current_org_id',true),'')::uuid)
        WITH CHECK(org_id=NULLIF(current_setting('app.current_org_id',true),'')::uuid)""")
    op.execute("""CREATE POLICY only_simulated_accounts ON cloud_accounts AS RESTRICTIVE FOR INSERT TO nimbusiq_app
      WITH CHECK(provider='aws' AND mode='simulation' AND encrypted_credentials IS NULL AND read_role_arn IS NULL AND exec_role_arn IS NULL)""")
    for table in ("billing_records", "resources"):
        op.execute(f"""CREATE POLICY only_simulation ON {table} AS RESTRICTIVE FOR INSERT TO nimbusiq_app
           WITH CHECK(data_source='simulated' AND EXISTS(SELECT FROM cloud_accounts a WHERE a.id=cloud_account_id
           AND a.org_id={table}.org_id AND a.provider='aws' AND a.mode='simulation'))""")
    op.execute("GRANT UPDATE(last_synced_at) ON cloud_accounts TO nimbusiq_app")
    op.execute("GRANT INSERT ON resources,billing_records TO nimbusiq_app")
    op.execute(
        "GRANT UPDATE(utilization_summary,monthly_cost_usd,updated_at) ON resources TO nimbusiq_app"
    )
    op.execute("GRANT SELECT,INSERT ON monitoring_metrics TO nimbusiq_app")


def downgrade():
    raise RuntimeError(
        "Restore a verified backup to avoid discarding monitoring history"
    )
