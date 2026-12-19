# NimbusIQ

> **Intelligence That Optimizes Every Cloud Resource.**

Phase 6 integrates a React, TypeScript, Vite and Tailwind frontend with FastAPI and PostgreSQL. Use synthetic data only. Public charts are illustrative. Signed-in workspaces use tenant-scoped API records. There is no live AWS integration, external mail delivery or infrastructure execution.

## Explore simulated AWS data

After sign-in, open **Cloud accounts** as an owner, organization admin or cloud admin. Give the simulation a label and a unique fictional reference such as `payments-dev`. Choose **Add simulation** and then **Sync simulation**. Open **View billing** or **Resource Monitoring**. Read-only users can inspect previously synchronized data.

Each reference deterministically generates 50 EC2 instances, 35 EBS volumes, 10 RDS databases, 15 S3 buckets and 6 application load balancers. An initial sync writes 450 daily service charges and 3,480 resource-day samples. Additional syncs refresh the latest resource summaries and fill missing dates without duplicating charges. Use a different fictional reference for another workload. Prices and usage are illustrative. No cloud keys, AWS endpoints or external model calls are used in the generator.

The data window ends yesterday in UTC. Sync is manual. A dash indicates missing or inapplicable telemetry. Removing an account deletes its simulated history. Old simulation accounts carrying credential configuration cannot sync. Create a clean simulation instead. Older historical rows are retained until removal. The account picker shows up to 100 accounts.

## Analyze a simulation

Sync the account today in UTC. Open **AI Agent Center**, select the account and choose **Run analysis**. Analysts, cloud admins, organization admins and owners can start runs. Viewers can read saved results. The picker lists the latest 25 runs for an account. **Cost Forecasting** explains the projection and **Recommendations** shows ranked scenarios, evidence, impact and risk. All estimates are illustrative. Analysis alone never executes an operation.

See [Agent workflow](AGENT_WORKFLOW.md) for assumptions. On an existing development installation, install the updated requirements.lock with the backend virtual environment, migrate and restart the API.

## Review and simulate

Open **Recommendations** and choose **Review this run in Approval Center**. Owners, organization admins and cloud admins with MFA can review the exact resource, operation, evidence, cost and risk. Choose **Review decision** and then **Approve simulation** or **Reject**. Approval records the decision and leaves the resource untouched. A second administrator is optional. Use **Review execution** and **Run simulation** to apply the approved operation.

**Execution History** shows verified, blocked and failed attempts. Dashboard savings are simulated monthly cost differences. They do not represent AWS invoices or realized savings. Historical billing remains unchanged. Sync preserves the modified inventory state and monthly cost. Syncing again invalidates older operations, so analyze again before reviewing new changes. Removing the simulation removes its associated decisions and execution history. The audit events remain.

## Frontend

Run the backend below first. In a separate terminal run `cd frontend && npm ci && npm run dev`. Open [NimbusIQ](http://127.0.0.1:5173). The Vite proxy keeps cookies and API calls on the same origin. Use the default session and CSRF cookie names. The static build has SPA rewrites for Vercel. A separate secure same-origin API deployment is still required before hosting.

Create a workspace, then use the verification token from the newest matching file in backend/.local/private/mail. Use your original password for verification. Sign in with your organization slug, email and password. Scan the locally generated QR code in an authenticator and store the recovery codes privately. Join other organizations through invitations and separate organization-specific logins.

From frontend run `npm run build` for type checking and bundling. Run `npm test` for Playwright integration tests with installed Google Chrome, ephemeral PostgreSQL, temporary mail, FastAPI and Vite. The test server disables remote inference. No development credentials are required.

## Groq

The dashboard glossary uses a local definition by default. Revoke any exposed key in the [Groq console](https://console.groq.com/keys). After confirming free usage is available, run `cd backend && .venv/bin/python configure_groq.py` from the project root and enter a new key at the hidden prompt. Restart the API using the normal command below without a GROQ_ENABLE_HELP override. Keep the key out of frontend files, shell arguments and chat. Set GROQ_ENABLE_HELP=false and restart to disable the glossary integration.

The key setup command enables both glossary help and the agent option. Set GROQ_ENABLE_AGENTS=false and restart to disable agent calls separately. With a fresh configured key and GROQ_ENABLE_AGENTS=true, an analyst or higher may opt in to sending predefined finding categories to Groq for one review question. Each successful run clears that selection. The local fallback works without a key. Python owns all calculations and recommendations.

Only organization owners and admins can request a glossary explanation. A click may send a preset definition to Groq when enabled. No tenant records or free-form prompts are sent. The limit of three requests per organization per minute is per process. Model retries can consume extra quota. No paid usage is authorized. The separate Google ADK experiment has no public route.

## Local setup

Use PostgreSQL 18 server tools on PATH and Python 3.14. On this machine the development cluster has already been initialized. For a fresh checkout run the following once.

```sh
cd backend
python3.14 -m venv .venv
.venv/bin/python -m pip install -r requirements.lock
.venv/bin/python bootstrap.py init
```

The initializer starts PostgreSQL on 127.0.0.1 port 55438, creates separate migration and runtime logins and runs Alembic. It refuses to replace an existing cluster or .env. Keep backend/.local and backend/.env private. Run these commands from backend with the cluster running.

```sh
.venv/bin/python bootstrap.py migrate
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --no-access-log --no-proxy-headers
```

Use `bootstrap.py stop` and `bootstrap.py start` via the same interpreter to manage the database. The API health endpoint is /health and the schema is /openapi.json. Use [API documentation](API_DOCUMENTATION.md) for registration and MFA.

## Tests

From backend run `.venv/bin/python -m pytest -q`. Tests create a disposable PostgreSQL cluster on loopback and require permission to bind a socket. See the [security report](SECURITY_TEST_REPORT.md), [database schema](DATABASE_SCHEMA.md) and [threat model](THREAT_MODEL.md).

## Documentation Index

- [ARCHITECTURE.md](ARCHITECTURE.md)
- [AGENT_WORKFLOW.md](AGENT_WORKFLOW.md)
- [SECURITY.md](SECURITY.md)
- [COST_ESTIMATION.md](COST_ESTIMATION.md)
