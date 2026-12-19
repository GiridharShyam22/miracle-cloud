# NimbusIQ — Threat Model (STRIDE Summary)

| Threat | Mitigation Implemented | Verified By |
|---|---|---|
| Cross-tenant data leak / spoofing | Server-side session `org_id`, `X-Organization-Id` mismatch rejection, `FORCE RLS`, composite FKs `(org_id, id)`, `set_config(..., is_local=true)` | `test_security_isolation.py`, `test_approvals_and_execution.py` |
| Privilege escalation / direct table tampering | Separate `memberships` RBAC, MFA enforcement for privileged roles, zero direct `UPDATE`/`DELETE` grants for `nimbusiq_app` on `resources`/`recommendations`/`audit_logs` | `test_foundation.py`, `test_intelligence.py` |
| Unsafe autonomous AI execution | Component 6 (`ApprovalExecutionGateAgent`) makes zero LLM calls; `nimbusiq_apply_verified_approval` enforces allow-list & protected `env=production` tag guard | `test_groq_and_agents.py`, `test_approvals_and_execution.py` |
| Secret / credential exposure | Fernet encryption at rest, `sanitize_prompt_context()` redaction before Groq calls, gitignored `backend/.env`, zero secrets in frontend | `test_groq_and_agents.py`, `test_cloud.py` |
| CSRF / session hijack / brute force | HttpOnly `SameSite=Lax` cookie, double-submit `X-CSRF-Token`, Argon2id hashing, sliding-window rate limits, session revocation | `test_security_isolation.py`, `test_foundation.py` |
| Path traversal on private files | Strict `org_id/` prefix + `..`/`\` rejection + resolved path containment | `test_security_isolation.py` |
