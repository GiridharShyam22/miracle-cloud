"""Google ADK multi-agent orchestration workflow for NimbusIQ.

Uses genuine Google ADK primitives:
- `BaseAgent` for deterministic analytics, optimization, and coordinator steps
- `ParallelAgent` for concurrent specialist-agent execution
- `SequentialAgent` for ordered pipeline orchestration
- `Runner` + `InMemorySessionService` with strict session isolation
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator, Callable
from time import perf_counter
from typing import Any, Literal
from uuid import uuid4

from google.adk.agents import BaseAgent, ParallelAgent, SequentialAgent
from google.adk.agents.invocation_context import InvocationContext
from google.adk.events import Event, EventActions
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types
from pydantic import ConfigDict, Field, ValidationError

from app.agents import analytics as logic
from app.agents.adk_agents import (
    ApprovalExecutionGateAgent,
    BillingIntelligenceAgent,
    CloudCoordinatorAgent,
    CostForecastingAgent,
    OptimizationIntelligenceAgent,
    ResourceMonitoringAgent,
)
from app.agents.state import AgentStepTrace, validate_tenant_state
from app.schemas.dto import StrictModel
from app.services.groq_service import (
    GroqUnavailableError,
    GroqValidationError,
    groq_service,
)

ADK_APP_NAME = "nimbusiq"

_TRACE_KEYS = [
    "trace_billing",
    "trace_resource",
    "trace_forecast",
    "trace_optimization",
    "trace_coordinator",
    "trace_approval_gate",
]


class Brief(StrictModel):
    question: str = Field(
        min_length=16,
        max_length=220,
        pattern=r"^(Which|What|How|When|Who|Are|Is|Has|Have|Do|Does) [a-zA-Z ,'-]+\?$",
    )
    topic: Literal[
        "budget", "spike", "coverage", "capacity", "storage", "schedule", "baseline"
    ]


QUESTIONS = {
    "budget": "Which services contribute most to the projected budget overrun?",
    "spike": "Which workload changes coincided with the spending spikes?",
    "coverage": "Which workloads need additional telemetry before sizing can be assessed?",
    "capacity": "How much headroom do peak workloads require?",
    "storage": "Which retention and recovery requirements apply to unattached volumes?",
    "schedule": "When do the workload owners need these instances to be available?",
    "baseline": "What workload changes could make historical spend unrepresentative?",
}


async def explain(state: dict[str, Any]) -> dict[str, Any]:
    topics: list[str] = []
    if state["forecast"]["risk"] == "high":
        topics.append("budget")
    if state["billing"]["anomalies"]:
        topics.append("spike")
    if state["monitoring"]["incomplete"]:
        topics.append("coverage")
    for item in state["plan"]["items"]:
        topic = "capacity" if item["action"] == "resize" else item["action"]
        if topic not in topics:
            topics.append(topic)
    if not topics:
        topics.append("baseline")
    reason = "disabled"
    if state["groq"]:
        try:
            brief, model = await asyncio.wait_for(
                groq_service.complete_json(
                    system_prompt="Choose one listed FinOps topic. Ask a neutral planning question for its owner, in English. No claims, numbers, commands, links, approvals or changes.",
                    context_payload={"topics": topics},
                    response_schema=Brief,
                    max_tokens=768,
                ),
                timeout=12,
            )
            brief = Brief.model_validate(brief)
            unsafe = {
                "approved",
                "approve",
                "delete",
                "execute",
                "terminate",
                "stop",
                "ignore",
                "credentials",
                "password",
                "secret",
                "token",
                "disable",
                "million",
                "dollars",
                "percent",
            }
            if brief.topic in topics and not unsafe.intersection(
                brief.question.lower().rstrip("?").replace(",", " ").split()
            ):
                return {**brief.model_dump(), "source": "groq", "model": model}
            reason = "invalid_response"
        except (
            GroqUnavailableError,
            GroqValidationError,
            ValidationError,
            TimeoutError,
        ):
            reason = "provider_unavailable"
    return {
        "question": QUESTIONS[topics[0]],
        "topic": topics[0],
        "source": "fallback",
        "reason": reason,
    }


class AnalyticsStepAgent(BaseAgent):
    """Google ADK agent running a deterministic Python analytics step."""

    model_config = ConfigDict(arbitrary_types_allowed=True)
    result_key: str
    input_key: str
    fn: Callable[[Any], Any]

    async def _run_async_impl(
        self, ctx: InvocationContext
    ) -> AsyncGenerator[Event, None]:
        start = perf_counter()
        result = self.fn(ctx.session.state[self.input_key])
        elapsed_ms = round((perf_counter() - start) * 1000)
        yield Event(
            invocation_id=ctx.invocation_id,
            author=self.name,
            actions=EventActions(
                state_delta={
                    self.result_key: result,
                    f"{self.result_key}_ms": elapsed_ms,
                }
            ),
        )


class CoordinatorStepAgent(BaseAgent):
    """Google ADK agent coordinating optimization items and optional Groq brief."""

    async def _run_async_impl(
        self, ctx: InvocationContext
    ) -> AsyncGenerator[Event, None]:
        start = perf_counter()
        state = dict(ctx.session.state)
        plan = logic.coordinate(state["optimization"])
        narrative = await explain({**state, "plan": plan})
        elapsed_ms = round((perf_counter() - start) * 1000)
        yield Event(
            invocation_id=ctx.invocation_id,
            author=self.name,
            actions=EventActions(
                state_delta={
                    "plan": plan,
                    "narrative": narrative,
                    "plan_ms": elapsed_ms,
                }
            ),
        )


def build_analysis_adk_workflow() -> SequentialAgent:
    """Compile the stateless Google ADK analysis workflow used by the live API.

    Flow:
        ParallelAgent (specialist_analysis):
          - billing
          - monitoring
          - forecast
        -> optimization
        -> coordinator
    """
    specialists = ParallelAgent(
        name="specialist_analysis",
        description="Runs billing, monitoring, and forecast analysis in parallel.",
        sub_agents=[
            AnalyticsStepAgent(
                name="billing",
                result_key="billing",
                input_key="snapshot",
                fn=logic.billing,
            ),
            AnalyticsStepAgent(
                name="monitoring",
                result_key="monitoring",
                input_key="snapshot",
                fn=logic.monitor,
            ),
            AnalyticsStepAgent(
                name="forecast",
                result_key="forecast",
                input_key="snapshot",
                fn=logic.forecast,
            ),
        ],
    )
    return SequentialAgent(
        name="nimbusiq_analysis_pipeline",
        description="Stateless NimbusIQ analysis workflow orchestrated by Google ADK.",
        sub_agents=[
            specialists,
            AnalyticsStepAgent(
                name="optimization",
                result_key="optimization",
                input_key="monitoring",
                fn=logic.optimize,
            ),
            CoordinatorStepAgent(name="coordinator"),
        ],
    )


async def analyze(snapshot: logic.Snapshot, groq: bool) -> dict[str, Any]:
    """Execute one stateless Google ADK analysis run for the live API."""
    session_service = InMemorySessionService()
    session_id = str(uuid4())
    user_id = f"analysis:{session_id}"

    await session_service.create_session(
        app_name=ADK_APP_NAME,
        user_id=user_id,
        session_id=session_id,
        state={"snapshot": snapshot, "groq": groq},
    )

    workflow = build_analysis_adk_workflow()
    runner = Runner(
        app_name=ADK_APP_NAME,
        agent=workflow,
        session_service=session_service,
    )

    trigger = types.Content(
        role="user",
        parts=[types.Part(text="Run stateless NimbusIQ cloud optimization analysis.")],
    )
    async for _ in runner.run_async(
        user_id=user_id,
        session_id=session_id,
        new_message=trigger,
    ):
        pass

    final_session = await session_service.get_session(
        app_name=ADK_APP_NAME,
        user_id=user_id,
        session_id=session_id,
    )
    if final_session is None:
        raise RuntimeError("Agent session unavailable")
    return dict(final_session.state)


def build_nimbusiq_adk_workflow() -> SequentialAgent:
    """Compile the six-component tenant-scoped Google ADK workflow.

    Flow:
        ParallelAgent (specialist_analysis):
          - billing_intelligence
          - resource_monitoring
          - cost_forecasting
        -> optimization_intelligence
        -> cloud_coordinator
        -> approval_execution_gate (deterministic, zero LLM, never self-approves)
    """
    specialists = ParallelAgent(
        name="specialist_analysis",
        description="Runs billing, resource monitoring, and cost forecasting agents in parallel.",
        sub_agents=[
            BillingIntelligenceAgent(name="billing_intelligence"),
            ResourceMonitoringAgent(name="resource_monitoring"),
            CostForecastingAgent(name="cost_forecasting"),
        ],
    )

    return SequentialAgent(
        name="nimbusiq_optimization_pipeline",
        description="Six-component NimbusIQ cloud optimization pipeline orchestrated by Google ADK.",
        sub_agents=[
            specialists,
            OptimizationIntelligenceAgent(name="optimization_intelligence"),
            CloudCoordinatorAgent(name="cloud_coordinator"),
            ApprovalExecutionGateAgent(name="approval_execution_gate"),
        ],
    )


async def run_tenant_analysis_workflow(
    *,
    org_id: str,
    run_id: str,
    data_source: Literal["simulated", "aws_live"],
    billing_metrics: dict[str, Any],
    resource_metrics: dict[str, Any],
    forecast_metrics: dict[str, Any],
    optimization_candidates: list[dict[str, Any]],
) -> dict[str, Any]:
    """Execute one strictly tenant-isolated Google ADK workflow run."""
    # Fail closed before creating any ADK session or invoking any agent.
    verified_org_id = str(validate_tenant_state({"org_id": org_id}))

    session_service = InMemorySessionService()
    tenant_user_id = f"org:{verified_org_id}"
    tenant_session_id = f"{verified_org_id}:{run_id}"

    initial_state: dict[str, Any] = {
        "org_id": verified_org_id,
        "run_id": run_id,
        "data_source": data_source,
        "billing_metrics": billing_metrics,
        "resource_metrics": resource_metrics,
        "forecast_metrics": forecast_metrics,
        "optimization_candidates": optimization_candidates,
    }

    await session_service.create_session(
        app_name=ADK_APP_NAME,
        user_id=tenant_user_id,
        session_id=tenant_session_id,
        state=initial_state,
    )

    workflow = build_nimbusiq_adk_workflow()
    runner = Runner(
        app_name=ADK_APP_NAME,
        agent=workflow,
        session_service=session_service,
    )

    trigger_message = types.Content(
        role="user",
        parts=[types.Part(text=f"Run cloud optimization analysis for run_id={run_id}.")],
    )

    event_authors: list[str] = []
    async for event in runner.run_async(
        user_id=tenant_user_id,
        session_id=tenant_session_id,
        new_message=trigger_message,
    ):
        if event.author:
            event_authors.append(event.author)

    final_session = await session_service.get_session(
        app_name=ADK_APP_NAME,
        user_id=tenant_user_id,
        session_id=tenant_session_id,
    )
    if final_session is None:
        raise RuntimeError("Agent session unavailable")
    state = dict(final_session.state)

    traces: list[AgentStepTrace] = []
    for key in _TRACE_KEYS:
        if key in state:
            traces.append(state[key])

    return {
        "org_id": state["org_id"],
        "run_id": state["run_id"],
        "data_source": state["data_source"],
        "framework": "google_adk",
        "event_authors": event_authors,
        "billing_result": state.get("billing_result", {}),
        "resource_result": state.get("resource_result", {}),
        "forecast_result": state.get("forecast_result", {}),
        "optimization_result": state.get("optimization_result", {}),
        "coordinator_report": state.get("coordinator_report", {}),
        "approval_gate": state.get("approval_gate", {}),
        "traces": traces,
    }
