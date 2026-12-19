
# NimbusIQ — System Architecture

## Overview

NimbusIQ is a multi-tenant FastAPI + PostgreSQL + Google ADK + Groq platform with defense-in-depth tenant isolation.

## AI Provider Architecture

- **Agent orchestration** uses a stateless [Google ADK workflow](AGENT_WORKFLOW.md) built with `SequentialAgent`, `ParallelAgent`, `BaseAgent`, `Runner`, and `InMemorySessionService`.
- **Primary LLM Provider:** Groq API (`groq` Python SDK, async client — zero extra `litellm` dependency)
- **Default Model:** `openai/gpt-oss-120b`
- **Alternative / Fallback Model:** `openai/gpt-oss-20b`
- **Centralized Wrapper:** `backend/app/services/groq_service.py`
  - Single lazily-initialized `AsyncGroq` client shared across all agents.
  - Environment-based model selection (`GROQ_MODEL`, `GROQ_FALLBACK_MODEL`).
  - Strict JSON schema validation via Pydantic before any output is accepted.
  - Timeout management, HTTP 429 / rate-limit detection, controlled exponential backoff retries, and fallback to `openai/gpt-oss-20b`.
  - Input secret/PII redaction (`sanitize_prompt_context`).
  - Honest availability check (`check_availability`) and in-process free-tier usage tracking.

## Separation of Responsibilities

| Concern | Owner |
|---|---|
| Optional review question and glossary help | Groq (`groq_service.py`) |
| Cost & savings calculations, utilization math, forecasting | Deterministic Python |
| Tenant isolation, RBAC, session & CSRF validation | FastAPI + PostgreSQL RLS |
| Infrastructure approvals & execution verification | Separate MFA-protected approval and simulation requests via PostgreSQL simulation_gate |

## Multi-Tenant Data Layer

- Non-superuser runtime role `nimbusiq_app` (`NOBYPASSRLS`)
- `ENABLE` + `FORCE ROW LEVEL SECURITY` on all 14 tenant tables
- Transaction-local tenant binding via `SELECT set_config('app.current_org_id', :org_id, true)`
- Composite foreign keys `(org_id, id)` preventing cross-tenant schema references
- Append-only `audit_logs` (`UPDATE`, `DELETE`, `TRUNCATE` revoked from `nimbusiq_app`)

## Phase 4 simulation boundary

The provider interface in backend/app/cloud/simulation.py accepts a fictional reference and a UTC end date. It receives no session, database handle, network client or AWS credentials. SimulatedAWS is the only implementation wired into the sync service. The backend binds output to the locked organization-owned account. Daily costs use integer cents with decimal persistence. Calendar-keyed variation, weekend demand, periodic bursts and distinct environment profiles provide repeatable test scenarios. The generator includes quiet workloads, memory-heavy machines, missing memory samples and unattached EBS volumes. These are fixture conditions. No optimization agent is invoked.

A future read-only AWS adapter would require separate enrollment, verified account scope, temporary credentials, least-privilege review, explicit cost authorization and its own integration tests. There is no runtime switch to enable it here.
