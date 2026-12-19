# NimbusIQ — Database Schema

PostgreSQL 18 multi-tenant schema managed via Alembic migrations (`0001_secure_baseline` → `0005_approvals_execution_grants`).

## Core Invariants
- **`FORCE ROW LEVEL SECURITY`** enabled on every tenant table (`org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid`).
- **Composite foreign keys `(org_id, id)`** prevent cross-tenant row links at schema level.
- **Least-privilege runtime role (`nimbusiq_app`):** Zero direct `UPDATE`/`DELETE` grants on `audit_logs`, `resources`, or `recommendations`.
- **Governed Phase 6 transitions:** `nimbusiq_apply_verified_approval(...)` (`SECURITY DEFINER`, `search_path = public, pg_temp`, `PUBLIC` execute revoked) verifies `app.current_org_id` before recording `approval_decisions`, updating `recommendations.status`/`verified_monthly_savings_usd`, updating simulated `resources.state`, and appending `execution_logs`.

## Key Tables
`organizations`, `users`, `memberships`, `sessions`, `mfa_factors`, `cloud_accounts`, `resources`, `billing_records`, `analysis_runs`, `agent_run_logs`, `recommendations`, `approval_decisions`, `execution_logs`, `reports`, `audit_logs`.
