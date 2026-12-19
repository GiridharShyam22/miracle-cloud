# NimbusIQ — API Documentation (`/api/v1`)

| Domain | Endpoints | Auth / Permission |
|---|---|---|
| Auth & MFA | `POST /auth/register`, `POST /auth/verify-email`, `POST /auth/login`, `POST /auth/logout`, `GET /auth/me`, `POST /auth/mfa/setup`, `POST /auth/mfa/verify`, `POST /auth/forgot-password`, `POST /auth/reset-password`, `POST /auth/accept-invite` | Public / Session + CSRF |
| Organization | `GET /org`, `PATCH /org`, `GET /org/users`, `POST /org/users`, `PATCH /org/users/{id}/role` | `read` / `members` / `settings` |
| Cloud Accounts | `GET /cloud-accounts`, `POST /cloud-accounts`, `GET /cloud-accounts/{id}`, `DELETE /cloud-accounts/{id}` | `read` / `cloud` |
| Simulated Cloud Data | `POST /cloud-accounts/{id}/sync`, `GET /billing/summary`, `GET /resources`, `GET /resources/{id}/metrics` | `cloud` / `read` |
| AI Agents & ML | `POST /agents/runs`, `GET /agents/runs`, `GET /agents/runs/{id}`, `GET /agents/runs/{id}/tasks`, `GET /recommendations?run_id=...`, `GET /forecasts?run_id=...` | `analyze` / `read` |
| Approvals & Execution | `GET /approvals`, `POST /approvals/{rec_id}/decide`, `POST /approvals/{rec_id}/execute`, `GET /approvals/summary`, `GET /executions` | `read` / `approve` / `execute` (MFA required) |
| Reports & Audit | `GET /reports`, `POST /reports`, `GET /reports/{id}/download`, `DELETE /reports/{id}`, `GET /audit-logs` | `read` / `export` / `audit` |


## Simulation workflow

All writes require a valid session and X-CSRF-Token. The server derives the organization from the session. Only owners, organization administrators and cloud administrators with verified MFA can decide or execute.

1. GET /approvals lists tenant recommendations. Filter by run_id or status. The pending_approval filter includes advisory recommendations. Both lists support limit (1–200, default 100) and offset.
2. POST /approvals/{rec_id}/decide accepts `{"decision":"approved"}` or `{"decision":"rejected"}` with an optional comment of up to 1000 characters. The response includes recommendation.decision_id and a null execution. Rejection is final.
3. POST /approvals/{rec_id}/execute accepts `{"mode":"simulation","decision_id":"<UUID>"}`. Use the returned execution.status to distinguish verified, blocked and failed. Only verified results contain measured simulated savings. Replays and mismatched approvals return 409. Inaccessible recommendations return 404. Supplying arbitrary action parameters or a live mode returns 422.
4. GET /executions returns recent simulated attempts. GET /approvals/summary optionally accepts account_id and returns counts and verified_usd per month. Counts represent recommendations across runs.
