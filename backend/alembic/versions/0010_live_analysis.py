"""Allow all 6 agents to persist analysis runs, logs, and advisory recommendations for live AWS accounts."""

from alembic import op

revision = "0010_live_analysis"
down_revision = "0009_cloud_account_region"


def upgrade():
    op.execute("DROP POLICY IF EXISTS simulation_run ON analysis_runs")
    op.execute("""CREATE POLICY simulation_run ON analysis_runs AS RESTRICTIVE FOR INSERT TO nimbusiq_app
      WITH CHECK(
        triggered_by_user_id IS NOT NULL AND status='completed' AND (
          (data_source='simulated' AND EXISTS(
            SELECT FROM cloud_accounts a WHERE a.id=analysis_runs.cloud_account_id
            AND a.org_id=analysis_runs.org_id AND a.mode='simulation' AND a.provider='aws' AND a.last_synced_at IS NOT NULL
          ))
          OR
          (data_source='aws_live' AND EXISTS(
            SELECT FROM cloud_accounts a WHERE a.id=analysis_runs.cloud_account_id
            AND a.org_id=analysis_runs.org_id AND a.mode='live' AND a.provider='aws' AND a.last_synced_at IS NOT NULL
          ))
        )
      )""")

    op.execute("DROP POLICY IF EXISTS simulation_trace ON agent_run_logs")
    op.execute("""CREATE POLICY simulation_trace ON agent_run_logs AS RESTRICTIVE FOR INSERT TO nimbusiq_app
      WITH CHECK(EXISTS(
        SELECT FROM analysis_runs a WHERE a.org_id=agent_run_logs.org_id
        AND a.id=agent_run_logs.analysis_run_id AND a.data_source IN ('simulated', 'aws_live')
      ))""")

    op.execute("DROP POLICY IF EXISTS advisory_only ON recommendations")
    op.execute("""CREATE POLICY advisory_only ON recommendations AS RESTRICTIVE FOR INSERT TO nimbusiq_app
      WITH CHECK(
        status='advisory' AND data_source IN ('simulated', 'aws_live')
        AND estimated_monthly_savings_usd>=0
        AND verified_monthly_savings_usd IS NULL
        AND proposed_action_payload='{}'::jsonb
        AND EXISTS(
          SELECT FROM analysis_runs a JOIN resources r
          ON r.org_id=a.org_id AND r.cloud_account_id=a.cloud_account_id
          WHERE a.org_id=recommendations.org_id AND a.id=recommendations.analysis_run_id
          AND r.id=recommendations.resource_id
          AND r.data_source=a.data_source
          AND recommendations.data_source=a.data_source
        )
      )""")


def downgrade():
    raise RuntimeError("Restore a verified backup to revert live analysis policies")
