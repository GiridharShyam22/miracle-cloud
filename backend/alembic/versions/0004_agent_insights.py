"""Enable append-only simulated analysis and constrain all links to one account."""

from alembic import op

revision = "0004_agent_insights"
down_revision = "0003_simulated_aws"


def upgrade():
    op.execute("ALTER TABLE recommendations DROP CONSTRAINT ck_rec_status")
    op.execute("""ALTER TABLE recommendations ADD CONSTRAINT ck_rec_status
        CHECK(status IN ('advisory','pending_approval','approved','rejected','executed','blocked','failed'))""")
    op.execute("""CREATE UNIQUE INDEX one_advisory_per_resource ON recommendations
        (org_id,analysis_run_id,resource_id) WHERE status='advisory'""")
    op.execute(
        "CREATE INDEX run_history ON analysis_runs(org_id,cloud_account_id,started_at DESC)"
    )
    op.execute("CREATE INDEX run_steps ON agent_run_logs(org_id,analysis_run_id)")
    op.execute("""CREATE POLICY simulation_run ON analysis_runs AS RESTRICTIVE FOR INSERT TO nimbusiq_app
      WITH CHECK(triggered_by_user_id IS NOT NULL AND data_source='simulated' AND status='completed'
      AND EXISTS(SELECT FROM cloud_accounts a WHERE a.id=analysis_runs.cloud_account_id
        AND a.org_id=analysis_runs.org_id AND a.mode='simulation' AND a.provider='aws' AND a.last_synced_at IS NOT NULL))""")
    op.execute("""CREATE POLICY simulation_trace ON agent_run_logs AS RESTRICTIVE FOR INSERT TO nimbusiq_app
      WITH CHECK(EXISTS(SELECT FROM analysis_runs a WHERE a.org_id=agent_run_logs.org_id
      AND a.id=agent_run_logs.analysis_run_id AND a.data_source='simulated'))""")
    op.execute("""CREATE POLICY advisory_only ON recommendations AS RESTRICTIVE FOR INSERT TO nimbusiq_app
      WITH CHECK(status='advisory' AND data_source='simulated' AND estimated_monthly_savings_usd>=0
      AND verified_monthly_savings_usd IS NULL AND proposed_action_payload='{}'::jsonb
      AND EXISTS(SELECT FROM analysis_runs a JOIN resources r ON r.org_id=a.org_id AND r.cloud_account_id=a.cloud_account_id
        WHERE a.org_id=recommendations.org_id AND a.id=recommendations.analysis_run_id
        AND r.id=recommendations.resource_id AND r.data_source='simulated' AND a.data_source='simulated'))""")
    op.execute(
        "GRANT INSERT ON analysis_runs,agent_run_logs,recommendations TO nimbusiq_app"
    )


def downgrade():
    raise RuntimeError("Restore a verified backup to preserve analysis history")
