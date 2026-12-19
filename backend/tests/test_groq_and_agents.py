"""Tests for centralized Groq service and 6-component Google ADK workflow."""

from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from cryptography.fernet import Fernet

from app.agents.workflow import run_tenant_analysis_workflow
from app.agents.state import BillingInsight
from app.core.config import get_settings
from app.services.groq_service import (
    GroqService,
    GroqUnavailableError,
    GroqValidationError,
    sanitize_prompt_context,
)


@pytest.fixture(autouse=True)
def _base_test_env(monkeypatch):
    """Ensure standalone Groq/agent tests always have valid non-prod required settings."""
    monkeypatch.setenv("ENVIRONMENT", "testing")
    monkeypatch.setenv("DATABASE_APP_URL", "postgresql+asyncpg://nimbusiq_app:test@127.0.0.1:5432/nimbusiq_test")
    monkeypatch.setenv("NIMBUSIQ_ENCRYPTION_KEY", Fernet.generate_key().decode("utf-8"))
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_sanitize_prompt_context_redacts_secrets():
    raw = {
        "service": "EC2",
        "monthly_cost_usd": 420.5,
        "aws_secret_access_key": "DO_NOT_SEND",
        "api_key": "gsk_secret",
        "nested": {
            "user_password": "pw",
            "session_token": "tok",
            "region": "us-east-1",
        },
        "items": [{"access_key": "AKIA123", "name": "web-1"}],
    }
    clean = sanitize_prompt_context(raw)
    assert clean["service"] == "EC2"
    assert clean["monthly_cost_usd"] == 420.5
    assert clean["aws_secret_access_key"] == "[REDACTED]"
    assert clean["api_key"] == "[REDACTED]"
    assert clean["nested"]["user_password"] == "[REDACTED]"
    assert clean["nested"]["session_token"] == "[REDACTED]"
    assert clean["nested"]["region"] == "us-east-1"
    assert clean["items"][0]["access_key"] == "[REDACTED]"
    assert clean["items"][0]["name"] == "web-1"


@pytest.mark.asyncio
async def test_groq_availability_reports_not_configured(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "")
    get_settings.cache_clear()
    svc = GroqService()
    status = await svc.check_availability()
    assert status["provider"] == "groq"
    assert status["configured"] is False
    assert status["available"] is False
    assert status["default_model"] == "openai/gpt-oss-120b"
    assert status["fallback_model"] == "openai/gpt-oss-20b"
    assert status["status"] == "not_configured"


@pytest.mark.asyncio
async def test_groq_complete_json_validates_and_falls_back_on_rate_limit(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_placeholder_not_real")
    monkeypatch.setenv("GROQ_MODEL", "openai/gpt-oss-120b")
    monkeypatch.setenv("GROQ_FALLBACK_MODEL", "openai/gpt-oss-20b")
    monkeypatch.setenv("GROQ_MAX_RETRIES", "0")
    get_settings.cache_clear()

    svc = GroqService()
    calls = []

    async def fake_create(**kwargs):
        calls.append(kwargs["model"])
        if kwargs["model"] == "openai/gpt-oss-120b":
            raise RuntimeError("429 RateLimit exceeded")
        return SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(
                        content='```json\n{"summary":"Spend rose 12%","top_cost_drivers":["EC2"],"anomaly_explanation":"Spike on Friday"}\n```'
                    )
                )
            ],
            usage=SimpleNamespace(prompt_tokens=100, completion_tokens=40),
        )

    fake_client = SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=AsyncMock(side_effect=fake_create)))
    )
    svc._client = fake_client

    parsed, model_used = await svc.complete_json(
        system_prompt="Analyze billing",
        context_payload={"total": 1200, "aws_secret_access_key": "must_redact"},
        response_schema=BillingInsight,
    )
    assert isinstance(parsed, BillingInsight)
    assert parsed.summary == "Spend rose 12%"
    assert model_used == "openai/gpt-oss-20b"
    assert calls == ["openai/gpt-oss-120b", "openai/gpt-oss-20b"]
    assert svc.usage_stats["rate_limited_events"] == 1
    assert svc.usage_stats["total_prompt_tokens"] == 100


@pytest.mark.asyncio
async def test_groq_complete_json_rejects_malformed_output(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_placeholder_not_real")
    monkeypatch.setenv("GROQ_MAX_RETRIES", "0")
    get_settings.cache_clear()

    svc = GroqService()
    fake_client = SimpleNamespace(
        chat=SimpleNamespace(
            completions=SimpleNamespace(
                create=AsyncMock(
                    return_value=SimpleNamespace(
                        choices=[SimpleNamespace(message=SimpleNamespace(content="not json at all"))],
                        usage=None,
                    )
                )
            )
        )
    )
    svc._client = fake_client

    with pytest.raises(GroqValidationError):
        await svc.complete_json(
            system_prompt="Analyze",
            context_payload={"a": 1},
            response_schema=BillingInsight,
        )


@pytest.mark.asyncio
async def test_google_adk_six_component_workflow_fallback_and_tenant_scoping(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "")
    get_settings.cache_clear()

    org_id = str(uuid4())
    run_id = str(uuid4())
    result = await run_tenant_analysis_workflow(
        org_id=org_id,
        run_id=run_id,
        data_source="simulated",
        billing_metrics={"total_monthly_spend_usd": 12450.0, "top_services": ["EC2", "RDS"], "anomaly_count": 2},
        resource_metrics={"idle_count": 3, "oversized_count": 2, "idle_resources": ["i-dev-1"], "oversized_resources": ["i-app-2"]},
        forecast_metrics={"predicted_monthly_spend_usd": 14000.0, "monthly_budget_usd": 10000.0},
        optimization_candidates=[
            {"resource_id": "i-dev-1", "action": "stop_ec2", "estimated_monthly_savings_usd": 310.0},
            {"resource_id": "i-app-2", "action": "rightsize_ec2", "estimated_monthly_savings_usd": 450.0},
        ],
    )

    assert result["framework"] == "google_adk"
    assert result["org_id"] == org_id
    assert result["forecast_result"]["budget_risk_level"] == "high"
    assert result["optimization_result"]["total_estimated_monthly_savings_usd"] == 760.0
    assert result["optimization_result"]["savings_status"] == "estimated_unverified"
    assert result["approval_gate"]["auto_approved"] is False
    assert result["approval_gate"]["status"] == "pending_human_approval"

    agent_names = {t["agent_name"] for t in result["traces"]}
    assert agent_names == {
        "billing_intelligence",
        "resource_monitoring",
        "cost_forecasting",
        "optimization_intelligence",
        "cloud_coordinator",
        "approval_execution_gate",
    }
    assert all(t["org_id"] == org_id for t in result["traces"])
    assert all(t["llm_mode"] == "fallback" for t in result["traces"])


@pytest.mark.asyncio
async def test_google_adk_rejects_missing_org_id(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "")
    get_settings.cache_clear()

    with pytest.raises(ValueError, match="org_id"):
        await run_tenant_analysis_workflow(
            org_id="",
            run_id=str(uuid4()),
            data_source="simulated",
            billing_metrics={},
            resource_metrics={},
            forecast_metrics={},
            optimization_candidates=[],
        )


@pytest.mark.asyncio
async def test_groq_client_raises_when_unconfigured(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "")
    get_settings.cache_clear()
    svc = GroqService()
    with pytest.raises(GroqUnavailableError):
        await svc.complete_text(system_prompt="hi", user_content="hello")
