"""Enable read-only live AWS accounts via STS AssumeRole + required ExternalId.

Security invariants preserved:
- Simulation accounts remain strictly credential-free (read_role_arn IS NULL, exec_role_arn IS NULL).
- Live AWS accounts are strictly read-only (encrypted_credentials IS NULL, exec_role_arn IS NULL,
  read_role_arn IS NOT NULL, external_id IS NOT NULL).
- No live execution is permitted; ApprovalExecutionGateAgent remains simulation-only.
"""

from alembic import op

revision = "0008_live_aws"
down_revision = "0007_reviewed_operation"


def upgrade():
    op.execute("ALTER TABLE cloud_accounts ADD COLUMN IF NOT EXISTS external_id varchar(128)")
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_cloud_accounts_org_external_id "
        "ON cloud_accounts(org_id, external_id) WHERE external_id IS NOT NULL"
    )

    # Relax cloud_accounts insert policy: allow read-only live AWS with required external_id
    op.execute("DROP POLICY IF EXISTS only_simulated_accounts ON cloud_accounts")
    op.execute("""CREATE POLICY only_simulated_accounts ON cloud_accounts AS RESTRICTIVE FOR INSERT TO nimbusiq_app
      WITH CHECK(
        provider='aws' AND encrypted_credentials IS NULL AND exec_role_arn IS NULL AND (
          (mode='simulation' AND read_role_arn IS NULL)
          OR
          (mode='live' AND read_role_arn IS NOT NULL AND external_id IS NOT NULL)
        )
      )""")

    # Allow live AWS billing_records and resources with data_source='aws_live'
    for table in ("billing_records", "resources"):
        op.execute(f"DROP POLICY IF EXISTS only_simulation ON {table}")
        op.execute(f"""CREATE POLICY only_simulation ON {table} AS RESTRICTIVE FOR INSERT TO nimbusiq_app
           WITH CHECK(
             (data_source='simulated' AND EXISTS(
               SELECT FROM cloud_accounts a WHERE a.id=cloud_account_id
               AND a.org_id={table}.org_id AND a.provider='aws' AND a.mode='simulation'
             ))
             OR
             (data_source='aws_live' AND EXISTS(
               SELECT FROM cloud_accounts a WHERE a.id=cloud_account_id
               AND a.org_id={table}.org_id AND a.provider='aws' AND a.mode='live'
             ))
           )""")

    # Allow monitoring_metrics with data_source IN ('simulated', 'aws_live')
    op.execute(
        "ALTER TABLE monitoring_metrics DROP CONSTRAINT IF EXISTS monitoring_metrics_data_source_check"
    )
    op.execute(
        "ALTER TABLE monitoring_metrics ADD CONSTRAINT monitoring_metrics_data_source_check "
        "CHECK(data_source IN ('simulated', 'aws_live'))"
    )


def downgrade():
    raise RuntimeError("Restore a verified backup to revert live AWS schema changes")
