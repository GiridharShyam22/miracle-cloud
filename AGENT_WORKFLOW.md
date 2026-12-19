# Phase 6 human review

The analysis workflow stops at recommendations. Only the separate authenticated [approval service](backend/app/services/approval_service.py) can request a simulated transition from the [database gate](backend/alembic/versions/0007_reviewed_operation.py). No model or AWS client participates. The simulation models scheduled EC2 at 60%, resized EC2 at 75% and archived unattached EBS at 20% of baseline cost. State and cost are read back after the update. Verified simulated savings use the difference between stored costs, rounded to cents. A failed readback restores the prior resource.

# NimbusIQ Phase 5 agent workflow

The API uses [Google ADK](backend/app/agents/workflow.py) (`SequentialAgent`, `ParallelAgent`, `BaseAgent`, `Runner`, `InMemorySessionService`) and [Python analytics](backend/app/agents/analytics.py). Each invocation receives a new simulated account snapshot. There is no persistent checkpointer, shared conversation, cloud client or database tool.

1. Billing totals daily charges, compares consecutive weeks, checks month-to-date spend and ranks services over 30 days. A spike exceeds the median of four earlier matching weekdays by more than the largest of $10, 12% of baseline or six median absolute deviations.
2. Monitoring requires 30 complete daily observations. EC2 candidates must pass CPU, memory, network and IOPS peak limits. EBS candidates must be available with zero observed IOPS. Only eligible development and staging workloads enter optimization. Other services contribute to billing and forecasting.
3. Forecasting scores a four-week weekday average and a ridge regression with trend and weekday effects over four rolling holdout weeks. The lowest mean absolute daily error wins. It projects the calendar month following the last complete billing day. The sensitivity range adds and subtracts that error per day. Multiple accounts limit the budget comparison to one contribution to the organization total.
4. Optimization models illustrative reductions of 40% for scheduling, 25% for resizing and 80% for storage review. Each estimate uses decimal rounding to cents and carries impact and risk evidence.
5. The coordinator divides savings by risk weights of 1, 2 or 4 and a further factor of 2 for staging. It keeps one scenario per resource before summing. No action payload is generated.

Groq is optional. The server flag, configured key and request consent must all be present. Only predefined topic names leave the analysis graph. A validated review question may appear alongside results. Provider errors, a 12-second deadline or an invalid response trigger a deterministic question. Financial values, rankings and risk are independent of the question.

The service checks permission and session state before reading and again before saving. A changed sync timestamp, budget or account count invalidates the run. The run, five task records, advisory rows and completion audit commit together. An initial start audit may remain after interruption.

## Historical Google ADK prototype

The following notes describe a separate experiment with no public route. Its sixth component is outside the active workflow.


## Orchestration Architecture

Built using native **Google ADK** primitives (`SequentialAgent`, `ParallelAgent`, custom `BaseAgent` subclasses, `Runner`, `InMemorySessionService`, `InvocationContext`, and `Event` traces) calling our centralized `groq_service.py` directly (zero `litellm` dependency).

```text
SequentialAgent (nimbusiq_optimization_pipeline)
  ├── ParallelAgent (specialist_analysis)
  │     ├── BillingIntelligenceAgent        (Groq + Python metrics)
  │     ├── ResourceMonitoringAgent         (Groq + Python metrics)
  │     └── CostForecastingAgent            (Groq + Python metrics)
  ├── OptimizationIntelligenceAgent         (Groq rationale + Python savings math)
  ├── CloudCoordinatorAgent                 (Groq consolidation & priority briefing)
  └── ApprovalExecutionGateAgent            (100% deterministic — ZERO LLM calls)
```

## Components

1. **Billing Intelligence Agent (`BillingIntelligenceAgent`)** — Interprets monthly spend, top services, and billing anomalies using Groq structured JSON (`BillingInsight`).
2. **Resource Monitoring Agent (`ResourceMonitoringAgent`)** — Highlights idle and oversized resources while enforcing non-destructive safety notes (`ResourceInsight`).
3. **Cost Forecasting Agent (`CostForecastingAgent`)** — Explains expenditure projections and budget risks (`ForecastInsight`); backend enforces a deterministic `high` risk floor whenever predicted spend exceeds budget.
4. **Optimization Intelligence Agent (`OptimizationIntelligenceAgent`)** — Generates evidence-based rationale strictly referencing Python-calculated savings (`OptimizationRationale`). Outputs are explicitly marked `estimated_unverified`.
5. **Cloud Coordinator Agent (`CloudCoordinatorAgent`)** — Consolidates specialist outputs into an executive briefing with priorities and conflict notes (`CoordinatorBriefing`).
6. **Approval & Execution Gate (`ApprovalExecutionGateAgent`)** — Deterministic backend boundary with **zero LLM calls**. Never independently approves actions; hands off to backend `org_admin` RBAC and pre-flight validation.

## Tenant Isolation & Session Scoping

- Every invocation validates `org_id` as a UUID before creating an ADK session (`validate_tenant_state`).
- ADK sessions are strictly namespaced per tenant: `user_id=f"org:{org_id}"`, `session_id=f"{org_id}:{run_id}"`.
- Parallel specialist agents write to separate trace keys (`trace_billing`, `trace_resource`, `trace_forecast`) to avoid concurrent state races.
- If `GROQ_API_KEY` is unset, rate-limited, timed out, or returns invalid JSON, agents safely degrade to deterministic Python fallbacks without exposing errors or switching to paid providers.
