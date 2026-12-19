# NimbusIQ — Database Schema

PostgreSQL 18 multi-tenant schema managed via Alembic migrations (`0001_secure_baseline` → `0007_reviewed_operation`).

## Core Invariants
- **`FORCE ROW LEVEL SECURITY`** enabled on every tenant table (`org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid`).
- **Composite foreign keys `(org_id, id)`** prevent cross-tenant row links at schema level.
- The runtime role cannot directly update recommendation status, resource state, decisions, execution logs or audits. Sync retains column-level access to utilization, monthly cost and timestamps.
- Migration 0006 replaces the earlier transition function with simulation_gate. It checks transaction-local tenant context, session and admin membership. The function uses a fixed search path and revokes public execution rights.
- Each recommendation can have one decision and one execution record. Migration 0007 adds reviewed_operation to approval_decisions and freezes the reviewed recommendation except its status and creation timestamp. Missing or mismatched snapshots prevent execution.

## Key Tables
`organizations`, `users`, `organization_members`, `sessions`, `mfa_factors`, `cloud_accounts`, `resources`, `billing_records`, `analysis_runs`, `agent_run_logs`, `recommendations`, `approval_decisions`, `execution_logs`, `reports`, `audit_logs`.
