# NimbusIQ — Security Architecture

## Tenant Isolation (Defense-in-Depth)

1. Verified server-side `org_id` from opaque SHA-256-hashed session tokens stored in PostgreSQL.
2. `X-Organization-Id` / `?org_id=` spoofing attempts rejected with `403 Forbidden`.
3. Transaction-local PostgreSQL RLS (`set_config('app.current_org_id', ..., true)`).
4. `FORCE ROW LEVEL SECURITY` enforced on the non-superuser `nimbusiq_app` role.
5. Composite foreign keys `(org_id, id)` prevent cross-tenant row links at schema level.
6. Append-only `audit_logs` (`REVOKE UPDATE, DELETE, TRUNCATE` from `nimbusiq_app`).
7. Tenant-namespaced cache (`tenant:{org_id}:...`) and path-traversal-hardened private file storage (`<storage_root>/<org_id>/<uuid>.json`).

## Authentication & Authorization

- Argon2id password hashing (`argon2-cffi`).
- `HttpOnly`, `SameSite=Lax` session cookies + a session-bound X-CSRF-Token on authenticated writes.
- TOTP MFA (`pyotp`) with Fernet-encrypted secrets at rest.
- RBAC (`viewer`, `analyst`, `cloud_admin`, `org_admin`, `owner`, separate `platform_admin`) separated from authentication.
- Sliding-window rate limiting on auth and API routes.

## Local security boundary

Staging and production settings fail startup. Local mail files contain bearer tokens. Only the developer should access the private directory. Do not expose the process, its database or local storage to untrusted users. Keep real cloud secrets out of simulated accounts. Never share the generated encryption key, database URLs, provisioning URI or recovery codes.

Roles are checked on each protected request. Owner, org_admin and cloud_admin require TOTP enrollment. Account creation and password recovery use expiring single-use tokens. Cookies are HTTP-compatible only for loopback development. Require HTTPS, secure cookies, shared throttling, managed keys, actual email delivery, independent audit archival and review before any external release.

## Separate offline Groq experiment

These notes describe the concurrently supplied modules. Phase 3 adds a preset glossary endpoint only. Browser builds contain no provider key. External requests require an explicit local opt-in. Redaction is not a guarantee of safe external disclosure.

- `GROQ_API_KEY` is stored strictly in local/server backend `.env` (gitignored) and never exposed to frontend code, logs, or API responses.
- `sanitize_prompt_context()` redacts keys matching `password`, `secret`, `token`, `api_key`, `access_key`, `private_key`, `credential`, `authorization`, `cookie`, and `session` before sending context to Groq.
- All Groq outputs are parsed and strictly validated against Pydantic schemas (`complete_json`).
- Component 6 (Approval & Execution Gate) makes zero LLM calls and cannot self-approve or execute arbitrary shell/cloud instructions.
