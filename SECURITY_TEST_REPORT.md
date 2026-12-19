# NimbusIQ Phase 6 local test report

On 19 December 2026 all 47 backend tests passed against a disposable PostgreSQL cluster migrated through 0007_reviewed_operation. Run `.venv/bin/python -m pytest -q` from backend. The suite reported 40 Google ADK deprecation warnings for ParallelAgent and SequentialAgent.

Both Chrome tests passed with `npm test` from frontend, including the TypeScript and Vite production build. They covered an owner approving without executing, separately running the simulation, rejecting another recommendation, reading history and dashboard totals, and a viewer being denied both writes. Bandit found no medium or high severity issues in backend/app.

The local development database was upgraded through 0007. No development recommendations were approved or executed during testing. All operations used simulation fixtures. These results provide no evidence of live AWS operation or real-world savings.

## Backend coverage

- `test_simulation_gate.py` — 6/6 passed. Concurrent decisions and executions, CSRF, cross-tenant requests, replay, changed operation, stale sync, session revocation, readback failure with rollback, audit and simulated cost checks.
- `test_security_isolation.py` — 6/6 PASSED (cross-tenant API, RLS, composite FKs, append-only audit, concurrent connection isolation, auth/CSRF/MFA/RBAC, cache & storage isolation, rate limiting)
- `test_foundation.py` — 12/12 PASSED (reset replay/revocation, session/membership expiry, request guard, roles & cross-session CSRF, runtime least-privilege grants, email verification rules)
- `test_cloud.py` — 6/6 PASSED (deterministic simulation calendar, sync & reconcile, tenant limits, rollback on failure, live DB guard)
- `test_intelligence.py` — 8/8 PASSED (forecast/billing evidence, safety/conflicts, isolated agent runs, Groq minimization/fallback, resync invalidation)
- `test_groq_and_agents.py` — 7/7 PASSED (secret redaction, availability check, rate-limit fallback `120b → 20b`, malformed JSON rejection, 6-component Google ADK parallel workflow, `auto_approved=False`, missing `org_id` rejection)
- `test_approvals_and_execution.py` — 1/1 PASSED (cross-tenant approval `404`, simulation execution + separate verified savings, `409` duplicate decision guard, protected `env=production` pre-flight block, rejection audit)
- `test_phase3.py` — 1/1 PASSED (assistant scope & data minimization)

## Remaining limitations

Email verification uses a private local mailbox. Replace the delivery mechanism before external use. Rotate the previously shared Groq credential. No live provider access was needed for this workflow.
