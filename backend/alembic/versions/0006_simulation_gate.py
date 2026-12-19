"""Replace caller-supplied outcomes with two explicit, tenant-bound transitions."""

from alembic import op

revision = "0006_simulation_gate"
down_revision = "0005_approvals_execution_grants"


def upgrade():
    op.execute("""DROP FUNCTION nimbusiq_apply_verified_approval(
        uuid,uuid,uuid,text,text,text,numeric,text,jsonb,jsonb,text,numeric)""")
    for table in (
        "users",
        "sessions",
        "organization_members",
        "organizations",
        "analysis_runs",
        "cloud_accounts",
    ):
        key = "id" if table == "organizations" else "org_id"
        op.execute(f"""CREATE POLICY gate_read ON {table} FOR SELECT TO CURRENT_USER
            USING ({key}=NULLIF(current_setting('app.current_org_id',true),'')::uuid)""")
    for table in ("approval_decisions", "execution_logs"):
        op.execute(
            f"CREATE UNIQUE INDEX one_{table} ON {table}(org_id,recommendation_id)"
        )
    op.execute("CREATE INDEX review_queue ON recommendations(org_id,created_at DESC)")
    op.execute("""CREATE FUNCTION simulation_gate(actor uuid, sid uuid, rid uuid, verb text, note text, approval uuid)
    RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
    DECLARE
      tenant uuid := nullif(current_setting('app.current_org_id',true),'')::uuid;
      rec recommendations%ROWTYPE;
      res resources%ROWTYPE;
      acc cloud_accounts%ROWTYPE;
      run analysis_runs%ROWTYPE;
      dec approval_decisions%ROWTYPE;
      target text;
      factor numeric;
      reason text;
      observed resources%ROWTYPE;
      saving numeric;
      outcome text;
      eid uuid := gen_random_uuid();
      ts timestamptz;
    BEGIN
      IF tenant IS NULL OR verb IS NULL OR verb NOT IN ('approved','rejected','execute')
        OR NOT EXISTS (SELECT FROM organization_members m JOIN users u ON u.org_id=m.org_id AND u.id=m.user_id
          JOIN sessions s ON s.org_id=m.org_id AND s.user_id=m.user_id
          WHERE m.org_id=tenant AND m.user_id=actor AND m.is_active AND u.verified AND u.mfa_enabled
          AND m.role IN ('owner','org_admin','cloud_admin') AND s.id=sid AND s.mfa_verified
          AND s.revoked_at IS NULL AND s.expires_at>clock_timestamp() AND s.last_seen>clock_timestamp()-interval '30 minutes')
        THEN RETURN '{"error": 403}'::jsonb; END IF;

      SELECT a.* INTO run FROM analysis_runs a JOIN recommendations r ON a.org_id=r.org_id AND a.id=r.analysis_run_id
        WHERE r.org_id=tenant AND r.id=rid AND r.data_source='simulated' AND a.data_source='simulated' AND a.status='completed';
      IF NOT FOUND THEN RETURN '{"error": 404}'::jsonb; END IF;
      -- Serialize with account sync. The API also locks this account before invoking the gate.
      SELECT * INTO acc FROM cloud_accounts WHERE org_id=tenant AND id=run.cloud_account_id
        AND provider='aws' AND mode='simulation' AND encrypted_credentials IS NULL
        AND read_role_arn IS NULL AND exec_role_arn IS NULL;
      IF NOT FOUND OR NOT EXISTS (SELECT FROM organizations WHERE id=tenant AND mode='simulation')
        THEN RETURN '{"error": 404}'::jsonb; END IF;
      SELECT * INTO rec FROM recommendations WHERE org_id=tenant AND id=rid FOR UPDATE;
      IF NOT FOUND THEN RETURN '{"error": 404}'::jsonb; END IF;
      IF verb <> 'execute' THEN
        IF rec.status NOT IN ('advisory','pending_approval') OR approval IS NOT NULL
          THEN RETURN '{"error": 409}'::jsonb; END IF;
        INSERT INTO approval_decisions(id,org_id,recommendation_id,decided_by_user_id,decision,comment,decided_at)
          VALUES(gen_random_uuid(),tenant,rid,actor,verb,note,clock_timestamp()) RETURNING * INTO dec;
        UPDATE recommendations SET status=verb WHERE org_id=tenant AND id=rid;
        RETURN jsonb_build_object('decision_id',dec.id,'status',verb);
      END IF;

      SELECT * INTO dec FROM approval_decisions WHERE org_id=tenant AND recommendation_id=rid
          AND id=approval AND decision='approved';
      IF NOT FOUND OR rec.status<>'approved' THEN RETURN '{"error": 409}'::jsonb; END IF;
      SELECT * INTO res FROM resources WHERE org_id=tenant AND id=rec.resource_id
        AND cloud_account_id=acc.id AND data_source='simulated' FOR UPDATE;
      ts := clock_timestamp();
      CASE rec.action_type
        WHEN 'schedule' THEN target:='scheduled'; factor:=0.60;
        WHEN 'resize' THEN target:='resized'; factor:=0.75;
        WHEN 'storage' THEN target:='archived'; factor:=0.20;
        ELSE reason:='Unsupported operation';
      END CASE;
      IF res.id IS NULL OR rec.proposed_action_payload <> '{}'::jsonb THEN reason:='Invalid simulation target';
      ELSIF coalesce(res.tags->>'Environment','') NOT IN ('development','staging')
        OR EXISTS(SELECT FROM jsonb_each_text(res.tags) t WHERE
          regexp_replace(lower(t.key),'[^a-z]','','g') IN ('protected','critical','criticality','donotstop','dr','production','backup')
          OR lower(t.value) IN ('production','prod','dr','standby','critical','primary-db'))
        THEN reason:='Protected or production workload';
      ELSIF NOT EXISTS (SELECT FROM organization_members m JOIN users u ON m.user_id=u.id AND m.org_id=u.org_id
        WHERE m.org_id=tenant AND m.user_id=dec.decided_by_user_id AND m.is_active AND u.verified AND u.mfa_enabled
        AND m.role IN ('owner','org_admin','cloud_admin')) THEN reason:='Approver no longer authorized';
      ELSIF acc.last_synced_at IS NULL OR acc.last_synced_at > run.started_at OR res.updated_at>run.started_at
        OR (acc.last_synced_at AT TIME ZONE 'UTC')::date <> (ts AT TIME ZONE 'UTC')::date
        THEN reason:='Stale analysis. Sync and analyze again.';
      ELSIF (rec.action_type='storage' AND (res.resource_type<>'EBS' OR res.state<>'available'))
        OR (rec.action_type IN ('schedule','resize') AND (res.resource_type<>'EC2' OR res.state<>'running'))
        OR rec.evidence->>'resource' IS DISTINCT FROM res.external_id
        OR rec.evidence->>'environment' IS DISTINCT FROM res.tags->>'Environment'
        OR rec.evidence->>'state' IS DISTINCT FROM res.state
        OR rec.evidence->>'baseline' IS DISTINCT FROM res.monthly_cost_usd::text
        OR rec.estimated_monthly_savings_usd<>round(res.monthly_cost_usd*(1-factor),2)
        THEN reason:='Resource or cost changed';
      END IF;

      IF reason IS NULL THEN
        BEGIN
          UPDATE resources SET state=target,monthly_cost_usd=round(res.monthly_cost_usd*factor,2),updated_at=ts
             WHERE org_id=tenant AND id=res.id;
          SELECT * INTO STRICT observed FROM resources WHERE org_id=tenant AND id=res.id;
          IF observed.state<>target OR observed.monthly_cost_usd<>round(res.monthly_cost_usd*factor,2)
            THEN RAISE EXCEPTION 'verification mismatch'; END IF;
          saving:=res.monthly_cost_usd-observed.monthly_cost_usd;
          outcome:='verified';
        EXCEPTION WHEN raise_exception OR no_data_found OR check_violation THEN
          reason:='Verification failed. Simulation rolled back.';
          outcome:='failed';
          saving:=NULL;
        END;
      ELSE outcome:='blocked'; END IF;
      UPDATE recommendations SET status=CASE WHEN outcome='verified' THEN 'executed' ELSE outcome END,
        verified_monthly_savings_usd=saving WHERE org_id=tenant AND id=rid;
      INSERT INTO execution_logs(id,org_id,recommendation_id,mode,status,pre_check_result,verification_result,executed_at)
        VALUES(eid,tenant,rid,'simulation',outcome,
          jsonb_build_object('passed',outcome<>'blocked','action_type',rec.action_type,'resource_external_id',res.external_id,
            'decision_id',dec.id,'executor',actor,'reasons',CASE WHEN reason IS NULL THEN '[]'::jsonb ELSE jsonb_build_array(reason) END),
          jsonb_strip_nulls(jsonb_build_object('verified',outcome='verified','previous_state',res.state,
            'new_state',CASE WHEN outcome='verified' THEN observed.state END,'previous_cost',res.monthly_cost_usd,
            'new_cost',CASE WHEN outcome='verified' THEN observed.monthly_cost_usd END,
            'verified_monthly_savings_usd',saving,'reason',reason)),ts);
      RETURN jsonb_build_object('execution_id',eid,'decision_id',dec.id,'status',outcome);
    END $$""")
    op.execute("REVOKE ALL ON FUNCTION simulation_gate FROM PUBLIC")
    op.execute("GRANT EXECUTE ON FUNCTION simulation_gate TO nimbusiq_app")


def downgrade():
    raise RuntimeError("Do not restore the obsolete execution function")
