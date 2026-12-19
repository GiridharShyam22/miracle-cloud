"""Six NimbusIQ agents built with real Google ADK BaseAgent primitives + direct groq_service.

Security & separation of concerns:
- Components 1–5 call `groq_service.complete_json` directly (secret redaction, Pydantic validation,
  rate-limit fallback openai/gpt-oss-120b -> openai/gpt-oss-20b, no litellm dependency).
- Python owns all cost math, utilization metrics, forecasting numbers, RBAC, and tenant isolation.
- Component 6 (`ApprovalExecutionGateAgent`) makes ZERO LLM calls and never self-approves.
"""

from __future__ import annotations

import json
from collections.abc import AsyncGenerator
from typing import Any

from google.adk.agents import BaseAgent
from google.adk.agents.invocation_context import InvocationContext
from google.adk.events import Event, EventActions
from google.genai import types

from app.agents.state import (
    AgentStepTrace,
    BillingInsight,
    CoordinatorBriefing,
    ForecastInsight,
    OptimizationRationale,
    ResourceInsight,
    validate_tenant_state,
)
from app.services.groq_service import GroqUnavailableError, GroqValidationError, groq_service


def _make_event(
    *,
    ctx: InvocationContext,
    author: str,
    payload: dict[str, Any],
    state_delta: dict[str, Any],
) -> Event:
    return Event(
        invocation_id=ctx.invocation_id,
        author=author,
        content=types.Content(
            role="model",
            parts=[types.Part(text=json.dumps(payload, default=str))],
        ),
        actions=EventActions(state_delta=state_delta),
    )


def _trace(
    agent_name: str,
    org_id: str,
    status: str,
    llm_mode: str,
    model_used: str | None,
    output: dict[str, Any],
    error: str | None = None,
) -> AgentStepTrace:
    return {
        "agent_name": agent_name,
        "org_id": org_id,
        "status": status,
        "llm_mode": llm_mode,  # type: ignore[typeddict-item]
        "model_used": model_used,
        "output": output,
        "error": error,
    }


def _append_trace_delta(state: dict[str, Any], trace_key: str, trace: AgentStepTrace) -> dict[str, Any]:
    # Store each agent's trace under its own key to avoid parallel-write races.
    return {trace_key: trace}


class BillingIntelligenceAgent(BaseAgent):
    """Component 2: Analyzes cloud bills, top services, and spending anomalies."""

    async def _run_async_impl(self, ctx: InvocationContext) -> AsyncGenerator[Event, None]:
        state = ctx.session.state
        org_id = str(validate_tenant_state(state))  # type: ignore[arg-type]
        metrics = state.get("billing_metrics", {})
        top_services = metrics.get("top_services", [])
        total_spend = float(metrics.get("total_monthly_spend_usd", 0.0))
        anomaly_count = int(metrics.get("anomaly_count", 0))

        try:
            validated, model_used = await groq_service.complete_json(
                system_prompt=(
                    "You are the NimbusIQ Billing Intelligence Agent. "
                    "Analyze provided cloud billing metrics and spending anomalies concisely for FinOps engineers."
                ),
                context_payload={"metrics": metrics},
                response_schema=BillingInsight,
            )
            llm_mode = "groq"
            payload = validated.model_dump()
            err = None
        except (GroqUnavailableError, GroqValidationError) as exc:
            llm_mode = "fallback"
            model_used = None
            err = str(exc)
            payload = BillingInsight(
                summary=f"Analyzed monthly spend of ${total_spend:,.2f} across {len(top_services)} tracked services.",
                top_cost_drivers=[str(s) for s in top_services[:5]],
                anomaly_explanation=f"Detected {anomaly_count} billing anomalies using deterministic analysis (LLM fallback active).",
            ).model_dump()

        trace = _trace(self.name, org_id, "completed", llm_mode, model_used, payload, err)
        yield _make_event(
            ctx=ctx,
            author=self.name,
            payload=payload,
            state_delta={"billing_result": payload, **_append_trace_delta(state, "trace_billing", trace)},
        )


class ResourceMonitoringAgent(BaseAgent):
    """Component 3: Identifies idle and oversized cloud resources safely."""

    async def _run_async_impl(self, ctx: InvocationContext) -> AsyncGenerator[Event, None]:
        state = ctx.session.state
        org_id = str(validate_tenant_state(state))  # type: ignore[arg-type]
        metrics = state.get("resource_metrics", {})
        idle_count = int(metrics.get("idle_count", 0))
        oversized_count = int(metrics.get("oversized_count", 0))

        try:
            validated, model_used = await groq_service.complete_json(
                system_prompt=(
                    "You are the NimbusIQ Resource Monitoring Agent. "
                    "Explain idle and oversized cloud resources using ONLY provided telemetry. "
                    "Never recommend deleting resources solely from low CPU; emphasize workload tags and safety."
                ),
                context_payload={"metrics": metrics},
                response_schema=ResourceInsight,
            )
            llm_mode = "groq"
            payload = validated.model_dump()
            err = None
        except (GroqUnavailableError, GroqValidationError) as exc:
            llm_mode = "fallback"
            model_used = None
            err = str(exc)
            payload = ResourceInsight(
                summary=f"Monitored infrastructure inventory: {idle_count} idle and {oversized_count} oversized candidates flagged.",
                idle_highlights=[str(x) for x in metrics.get("idle_resources", [])[:5]],
                oversized_highlights=[str(x) for x in metrics.get("oversized_resources", [])[:5]],
                safety_notes="Verify production/DR tags and dependency owners before any stop or rightsize action (LLM fallback active).",
            ).model_dump()

        trace = _trace(self.name, org_id, "completed", llm_mode, model_used, payload, err)
        yield _make_event(
            ctx=ctx,
            author=self.name,
            payload=payload,
            state_delta={"resource_result": payload, **_append_trace_delta(state, "trace_resource", trace)},
        )


class CostForecastingAgent(BaseAgent):
    """Component 4: Explains future expenditure and budget overrun risk."""

    async def _run_async_impl(self, ctx: InvocationContext) -> AsyncGenerator[Event, None]:
        state = ctx.session.state
        org_id = str(validate_tenant_state(state))  # type: ignore[arg-type]
        metrics = state.get("forecast_metrics", {})
        predicted = float(metrics.get("predicted_monthly_spend_usd", 0.0))
        budget = float(metrics.get("monthly_budget_usd", 0.0))
        deterministic_risk = (
            "high"
            if (budget > 0 and predicted > budget)
            else ("medium" if budget > 0 and predicted > budget * 0.85 else "low")
        )

        try:
            validated, model_used = await groq_service.complete_json(
                system_prompt=(
                    "You are the NimbusIQ Cost Forecasting Agent. "
                    "Explain future cloud expenditure trends and budget overrun risks based strictly on the provided forecast numbers."
                ),
                context_payload={"metrics": metrics},
                response_schema=ForecastInsight,
            )
            payload = validated.model_dump()
            # Backend enforces deterministic risk floor so LLM cannot understate budget overrun.
            if deterministic_risk == "high":
                payload["budget_risk_level"] = "high"
            llm_mode = "groq"
            err = None
        except (GroqUnavailableError, GroqValidationError) as exc:
            llm_mode = "fallback"
            model_used = None
            err = str(exc)
            payload = ForecastInsight(
                summary=f"Projected next-month spend is ${predicted:,.2f} against a ${budget:,.2f} budget.",
                budget_risk_level=deterministic_risk,  # type: ignore[arg-type]
                driver_explanation="Forecast computed deterministically from historical spend (LLM fallback active).",
            ).model_dump()

        trace = _trace(self.name, org_id, "completed", llm_mode, model_used, payload, err)
        yield _make_event(
            ctx=ctx,
            author=self.name,
            payload=payload,
            state_delta={"forecast_result": payload, **_append_trace_delta(state, "trace_forecast", trace)},
        )


class OptimizationIntelligenceAgent(BaseAgent):
    """Component 5: Produces evidence-based recommendations from Python savings math."""

    async def _run_async_impl(self, ctx: InvocationContext) -> AsyncGenerator[Event, None]:
        state = ctx.session.state
        org_id = str(validate_tenant_state(state))  # type: ignore[arg-type]
        candidates = state.get("optimization_candidates", [])
        total_estimated_savings = round(
            sum(float(c.get("estimated_monthly_savings_usd", 0.0)) for c in candidates), 2
        )

        try:
            validated, model_used = await groq_service.complete_json(
                system_prompt=(
                    "You are the NimbusIQ Optimization Intelligence Agent. "
                    "Produce evidence-based optimization reasoning referencing ONLY the provided Python-calculated savings and risk scores."
                ),
                context_payload={
                    "candidates": candidates,
                    "total_estimated_monthly_savings_usd": total_estimated_savings,
                    "billing": state.get("billing_result", {}),
                    "resources": state.get("resource_result", {}),
                    "forecast": state.get("forecast_result", {}),
                },
                response_schema=OptimizationRationale,
            )
            llm_mode = "groq"
            rationale = validated.model_dump()
            err = None
        except (GroqUnavailableError, GroqValidationError) as exc:
            llm_mode = "fallback"
            model_used = None
            err = str(exc)
            rationale = OptimizationRationale(
                executive_rationale=(
                    f"Identified {len(candidates)} optimization opportunities with "
                    f"${total_estimated_savings:,.2f}/mo in estimated (unverified) savings (LLM fallback active)."
                ),
                performance_notes="All actions require human administrator approval and pre-flight validation before execution.",
                recommended_next_steps=[
                    "Review low-risk non-production idle resource actions first.",
                    "Validate workload tags and traffic seasonality before rightsizing.",
                ],
            ).model_dump()

        payload = {
            "total_estimated_monthly_savings_usd": total_estimated_savings,
            "candidate_count": len(candidates),
            "candidates": candidates,
            "rationale": rationale,
            "savings_status": "estimated_unverified",
        }
        trace = _trace(self.name, org_id, "completed", llm_mode, model_used, payload, err)
        yield _make_event(
            ctx=ctx,
            author=self.name,
            payload=payload,
            state_delta={"optimization_result": payload, **_append_trace_delta(state, "trace_optimization", trace)},
        )


class CloudCoordinatorAgent(BaseAgent):
    """Component 1: Consolidates specialist findings into a unified executive briefing."""

    async def _run_async_impl(self, ctx: InvocationContext) -> AsyncGenerator[Event, None]:
        state = ctx.session.state
        org_id = str(validate_tenant_state(state))  # type: ignore[arg-type]
        opt = state.get("optimization_result", {})

        try:
            validated, model_used = await groq_service.complete_json(
                system_prompt=(
                    "You are the NimbusIQ Cloud Coordinator Agent. "
                    "Consolidate findings from Billing, Resource Monitoring, Cost Forecasting, and Optimization Intelligence "
                    "into a clear executive report highlighting priorities and any conflicting signals."
                ),
                context_payload={
                    "billing": state.get("billing_result", {}),
                    "resources": state.get("resource_result", {}),
                    "forecast": state.get("forecast_result", {}),
                    "optimization": opt,
                },
                response_schema=CoordinatorBriefing,
            )
            llm_mode = "groq"
            payload = validated.model_dump()
            err = None
        except (GroqUnavailableError, GroqValidationError) as exc:
            llm_mode = "fallback"
            model_used = None
            err = str(exc)
            payload = CoordinatorBriefing(
                executive_summary=(
                    "Consolidated findings across billing, resource utilization, forecasting, and optimization agents. "
                    f"Found {opt.get('candidate_count', 0)} candidate actions pending human approval (LLM fallback active)."
                ),
                key_priorities=[
                    "Address detected billing anomalies.",
                    "Review high-confidence low-risk rightsizing and idle resource recommendations.",
                ],
                conflict_notes="Deterministic pre-flight checks remain mandatory before any infrastructure change.",
            ).model_dump()

        trace = _trace(self.name, org_id, "completed", llm_mode, model_used, payload, err)
        yield _make_event(
            ctx=ctx,
            author=self.name,
            payload=payload,
            state_delta={"coordinator_report": payload, **_append_trace_delta(state, "trace_coordinator", trace)},
        )


class ApprovalExecutionGateAgent(BaseAgent):
    """Component 6: Strictly deterministic human-approval boundary (ZERO LLM calls)."""

    async def _run_async_impl(self, ctx: InvocationContext) -> AsyncGenerator[Event, None]:
        state = ctx.session.state
        org_id = str(validate_tenant_state(state))  # type: ignore[arg-type]
        candidates = state.get("optimization_candidates", [])

        gate_payload = {
            "org_id": org_id,
            "status": "pending_human_approval",
            "auto_approved": False,
            "pending_action_count": len(candidates),
            "execution_policy": "requires_org_admin_rbac_and_preflight_validation",
        }
        trace = _trace(self.name, org_id, "awaiting_approval", "fallback", None, gate_payload)
        yield _make_event(
            ctx=ctx,
            author=self.name,
            payload=gate_payload,
            state_delta={"approval_gate": gate_payload, **_append_trace_delta(state, "trace_approval_gate", trace)},
        )
