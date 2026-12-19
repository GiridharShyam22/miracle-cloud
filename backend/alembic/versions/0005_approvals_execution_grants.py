"""Phase 6 governed approval & execution via narrow SECURITY DEFINER function.

Preserves strict least-privilege posture: `nimbusiq_app` gets ZERO direct UPDATE/DELETE
grants on `resources` or `recommendations`. State transitions happen strictly through
`nimbusiq_apply_verified_approval`, pinned to `app.current_org_id`.

Revision ID: 0005_approvals_execution_grants
Revises: 0004_agent_insights
Create Date: 2026-12-19
"""

from typing import Sequence, Union

from alembic import op

revision: str = "0005_approvals_execution_grants"
down_revision: Union[str, None] = "0004_agent_insights"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        CREATE OR REPLACE FUNCTION nimbusiq_apply_verified_approval(
            p_org_id uuid,
            p_recommendation_id uuid,
            p_actor_user_id uuid,
            p_decision text,
            p_comment text,
            p_new_rec_status text,
            p_verified_savings numeric,
            p_exec_status text,
            p_pre_check jsonb,
            p_verification jsonb,
            p_new_resource_state text,
            p_new_resource_cost numeric
        )
        RETURNS jsonb
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = public, pg_temp
        AS $$
        DECLARE
            v_ctx_org uuid;
            v_rec recommendations%ROWTYPE;
            v_exec_id uuid;
            v_exec_at timestamptz := now();
        BEGIN
            v_ctx_org := NULLIF(current_setting('app.current_org_id', true), '')::uuid;
            IF v_ctx_org IS NULL OR v_ctx_org <> p_org_id THEN
                RAISE EXCEPTION 'tenant context mismatch' USING ERRCODE = '42501';
            END IF;

            SELECT * INTO v_rec
            FROM recommendations
            WHERE id = p_recommendation_id AND org_id = p_org_id
            FOR UPDATE;

            IF NOT FOUND THEN
                RETURN jsonb_build_object('error', 'not_found');
            END IF;

            IF v_rec.status <> 'pending_approval' THEN
                RETURN jsonb_build_object('error', 'conflict', 'status', v_rec.status);
            END IF;

            INSERT INTO approval_decisions (id, org_id, recommendation_id, decided_by_user_id, decision, comment, decided_at)
            VALUES (gen_random_uuid(), p_org_id, p_recommendation_id, p_actor_user_id, p_decision, p_comment, v_exec_at);

            UPDATE recommendations
            SET status = p_new_rec_status,
                verified_monthly_savings_usd = p_verified_savings
            WHERE id = p_recommendation_id AND org_id = p_org_id;

            IF p_decision = 'approved' AND p_exec_status = 'verified' AND v_rec.resource_id IS NOT NULL AND p_new_resource_state IS NOT NULL THEN
                UPDATE resources
                SET state = p_new_resource_state,
                    monthly_cost_usd = p_new_resource_cost,
                    updated_at = v_exec_at
                WHERE id = v_rec.resource_id AND org_id = p_org_id;
            END IF;

            IF p_decision = 'approved' THEN
                v_exec_id := gen_random_uuid();
                INSERT INTO execution_logs (id, org_id, recommendation_id, mode, status, pre_check_result, verification_result, executed_at)
                VALUES (v_exec_id, p_org_id, p_recommendation_id, 'simulation', p_exec_status, p_pre_check, p_verification, v_exec_at);
            END IF;

            RETURN jsonb_build_object(
                'ok', true,
                'execution_id', v_exec_id,
                'executed_at', v_exec_at
            );
        END;
        $$;
        """
    )
    op.execute(
        """
        REVOKE ALL ON FUNCTION nimbusiq_apply_verified_approval(
            uuid, uuid, uuid, text, text, text, numeric, text, jsonb, jsonb, text, numeric
        ) FROM PUBLIC;
        """
    )
    op.execute(
        """
        DO $$
        DECLARE
            t text;
        BEGIN
            FOREACH t IN ARRAY ARRAY['recommendations', 'resources', 'approval_decisions', 'execution_logs'] LOOP
                EXECUTE format(
                    'CREATE POLICY approval_fn_owner_%s ON %I FOR ALL TO %I '
                    'USING (org_id = NULLIF(current_setting(''app.current_org_id'', true), '''')::uuid) '
                    'WITH CHECK (org_id = NULLIF(current_setting(''app.current_org_id'', true), '''')::uuid)',
                    t, t, current_user
                );
            END LOOP;
        END
        $$;
        """
    )
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'nimbusiq_app') THEN
                GRANT SELECT ON TABLE approval_decisions TO nimbusiq_app;
                GRANT SELECT ON TABLE execution_logs TO nimbusiq_app;
                GRANT EXECUTE ON FUNCTION nimbusiq_apply_verified_approval(
                    uuid, uuid, uuid, text, text, text, numeric, text, jsonb, jsonb, text, numeric
                ) TO nimbusiq_app;
            END IF;
        END
        $$;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP FUNCTION IF EXISTS nimbusiq_apply_verified_approval(
            uuid, uuid, uuid, text, text, text, numeric, text, jsonb, jsonb, text, numeric
        );
        """
    )
