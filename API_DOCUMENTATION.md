# NimbusIQ — API Documentation (`/api/v1`)

| Domain | Endpoints | Auth / Permission |
|---|---|---|
| Auth & MFA | `POST /auth/register`, `POST /auth/login`, `POST /auth/logout`, `GET /auth/me`, `POST /auth/mfa/setup`, `POST /auth/mfa/verify`, `POST /auth/forgot-password`, `POST /auth/reset-password`, `POST /auth/accept-invite` | Public / Session + CSRF |
| Organization | `GET /org`, `PATCH /org`, `GET /org/users`, `POST /org/users`, `PATCH /org/users/{id}/role` | `read` / `members` / `settings` |
| Cloud Accounts | `GET /cloud-accounts`, `POST /cloud-accounts`, `GET /cloud-accounts/{id}`, `DELETE /cloud-accounts/{id}` | `read` / `cloud` |
| Simulated Cloud Data | `POST /cloud-accounts/{id}/sync`, `GET /billing/summary`, `GET /resources`, `GET /resources/{id}/metrics` | `cloud` / `read` |
| AI Agents & ML | `POST /agents/runs`, `GET /agents/runs`, `GET /agents/runs/{id}`, `GET /agents/runs/{id}/tasks`, `GET /recommendations?run_id=...`, `GET /forecasts?run_id=...` | `analyze` / `read` |
| Approvals & Execution | `GET /approvals`, `POST /approvals/{rec_id}/decide`, `GET /executions` | `read` / `approve` (MFA required) |
| Reports & Audit | `GET /reports`, `POST /reports`, `GET /reports/{id}/download`, `DELETE /reports/{id}`, `GET /audit-logs` | `read` / `export` / `audit` |
