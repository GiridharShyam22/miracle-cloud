"""Strict tenant-scoped Google ADK state & validated agent output schemas."""

from __future__ import annotations

from typing import Any, Literal, TypedDict
from uuid import UUID

from pydantic import BaseModel, Field

LlmMode = Literal["groq", "fallback"]


class BillingInsight(BaseModel):
    summary: str = Field(min_length=1, max_length=1000)
    top_cost_drivers: list[str] = Field(default_factory=list, max_length=10)
    anomaly_explanation: str = Field(min_length=1, max_length=1000)


class ResourceInsight(BaseModel):
    summary: str = Field(min_length=1, max_length=1000)
    idle_highlights: list[str] = Field(default_factory=list, max_length=10)
    oversized_highlights: list[str] = Field(default_factory=list, max_length=10)
    safety_notes: str = Field(min_length=1, max_length=800)


class ForecastInsight(BaseModel):
    summary: str = Field(min_length=1, max_length=1000)
    budget_risk_level: Literal["low", "medium", "high"]
    driver_explanation: str = Field(min_length=1, max_length=800)


class OptimizationRationale(BaseModel):
    executive_rationale: str = Field(min_length=1, max_length=1000)
    performance_notes: str = Field(min_length=1, max_length=800)
    recommended_next_steps: list[str] = Field(default_factory=list, max_length=6)


class CoordinatorBriefing(BaseModel):
    executive_summary: str = Field(min_length=1, max_length=1500)
    key_priorities: list[str] = Field(default_factory=list, max_length=8)
    conflict_notes: str = Field(min_length=1, max_length=800)


class AgentStepTrace(TypedDict):
    agent_name: str
    org_id: str
    status: str
    llm_mode: LlmMode
    model_used: str | None
    output: dict[str, Any]
    error: str | None


class NimbusAgentState(TypedDict, total=False):
    # Mandatory tenant isolation context — verified by backend BEFORE graph execution.
    org_id: str
    run_id: str
    data_source: Literal["simulated", "aws_live"]

    # Deterministic Python inputs computed BEFORE agents run (Groq never invents these numbers).
    billing_metrics: dict[str, Any]
    resource_metrics: dict[str, Any]
    forecast_metrics: dict[str, Any]
    optimization_candidates: list[dict[str, Any]]

    # Validated specialist agent outputs (parallel fan-out).
    billing_result: dict[str, Any]
    resource_result: dict[str, Any]
    forecast_result: dict[str, Any]

    # Optimization & Coordinator outputs.
    optimization_result: dict[str, Any]
    coordinator_report: dict[str, Any]

    # Component 6: strictly deterministic human-approval boundary (never AI-approved).
    approval_gate: dict[str, Any]

    # Trace entries for auditability & UI observability.
    traces: list[AgentStepTrace]


def validate_tenant_state(state: NimbusAgentState) -> UUID:
    """Verify state carries a valid organization UUID before any agent runs."""
    raw_org = state.get("org_id")
    if not raw_org:
        raise ValueError("Missing mandatory org_id in agent state")
    return UUID(raw_org)
