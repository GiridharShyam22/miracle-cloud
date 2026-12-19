import asyncio
from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import AsyncMock
from uuid import UUID

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.agents.analytics import billing, coordinate, forecast, monitor, optimize
from app.agents.workflow import Brief
from app.core.config import get_settings
from app.core.database import tenant_session
from app.services.groq_service import GroqUnavailableError, groq_service
from tests.test_cloud import headers, new
from tests.test_foundation import owner


def fixture():
    end = date(2026, 12, 18)
    return {
        "end": end,
        "bills": [(end - timedelta(days=i), "EC2", Decimal(100)) for i in range(90)],
        "budget": Decimal(3000),
        "account_count": 1,
        "resources": [],
    }


def compute():
    return {
        "id": "a",
        "external_id": "ec2",
        "service": "EC2",
        "state": "running",
        "environment": "development",
        "protected": False,
        "cost": Decimal("100.05"),
        "model": "demo",
        "samples": [
            {"cpu_pct": 1, "memory_pct": 3, "network_mb": 5, "iops": 1}
            for _ in range(30)
        ],
    }


def test_forecast_and_billing_evidence():
    s = fixture()
    f = forecast(s)
    assert (
        f["month"] == "2027-01" and f["predicted"] == "3100.00" and f["risk"] == "high"
    )
    assert f["mae"] == "0.00" and len(f["backtest"]) == 2
    assert billing(s)["anomalies"] == []
    s["bills"][0] = (s["end"], "EC2", Decimal(160))
    b = billing(s)
    assert b["anomalies"][0]["increase"] == "60.00" and b["week"] == "760.00"
    s["bills"].pop(40)
    with pytest.raises(ValueError):
        forecast(s)


def test_safety_and_conflicts():
    r = compute()
    s = {"resources": [r]}
    plan = coordinate(optimize(monitor(s)))
    assert plan["conflicts"] == 1 and plan["estimated_monthly_usd"] == "40.02"
    r["protected"] = True
    assert not optimize(monitor(s))
    r["protected"] = False
    for field, value in [
        ("memory_pct", 95),
        ("network_mb", 30000),
        ("iops", 1000),
        ("memory_pct", None),
    ]:
        current = compute()
        current["samples"][0][field] = value
        assert not optimize(monitor({"resources": [current]}))
    r["samples"][0]["cpu_pct"] = 20
    assert monitor(s)["oversized"] == 1
    r["samples"].pop()
    assert monitor(s)["incomplete"] == 1


async def synced(c):
    actor, _ = await owner(c)
    key = await new(c, actor, "internal-" + actor["slug"])
    assert (
        await c.post("/api/v1/cloud-accounts/" + key + "/sync", headers=headers(actor))
    ).status_code == 200
    return actor, key


async def start(c, actor, key, **kwargs):
    return await c.post(
        "/api/v1/agents/runs",
        headers=headers(actor),
        json=dict(account_id=key, **kwargs),
    )


async def test_isolated_agent_runs(app_client):
    c = app_client
    a, ka = await synced(c)
    b, kb = await synced(c)
    assert (await start(c, a, kb)).status_code == 404
    assert (await start(c, a, ka, org_id=b["org_id"])).status_code == 422
    assert (await start(c, a, ka, data_source="aws_live")).status_code == 422
    assert (
        await c.post("/api/v1/agents/runs", json={"account_id": kb})
    ).status_code == 403
    results = await asyncio.gather(start(c, a, ka), start(c, b, kb))
    assert [r.status_code for r in results] == [201, 201]
    runs = [r.json()["id"] for r in results]
    for actor, other, key, run in [(a, b, ka, runs[0]), (b, a, kb, runs[1])]:
        paths = [
            "/agents/runs/" + run,
            "/agents/runs/" + run + "/tasks",
            "/forecasts?run_id=" + run,
            "/recommendations?run_id=" + run,
        ]
        for path in paths:
            assert (
                await c.get("/api/v1" + path, headers=headers(other))
            ).status_code == 404
        report, tasks, projection, recs = [
            (await c.get("/api/v1" + p, headers=headers(actor))).json() for p in paths
        ]
        assert report["account_id"] == key and not report["execution_enabled"]
        assert report["brief"]["source"] == "fallback" and len(tasks) == 5
        assert report["forecast"]["predicted"] == projection["predicted"]
        assert recs and len({r["resource_id"] for r in recs}) == len(recs)
        assert all(
            r["status"] == "advisory" and r["evidence"]["environment"] != "production"
            for r in recs
        )
        assert sum(Decimal(r["estimate"]) for r in recs) == Decimal(
            report["estimated_monthly_usd"]
        )
        assert report["monitoring"]["incomplete"] > 0
        history = (await c.get("/api/v1/agents/runs", headers=headers(actor))).json()[
            "items"
        ]
        assert [row["id"] for row in history] == [run]
        async with tenant_session(UUID(actor["org_id"])) as db:
            assert await db.scalar(text("SELECT count(*) FROM agent_run_logs")) == 5
            assert await db.scalar(text("SELECT count(*) FROM execution_logs")) == 0
            assert await db.scalar(text("SELECT count(*) FROM approval_decisions")) == 0
        with pytest.raises(DBAPIError):
            async with tenant_session(UUID(actor["org_id"])) as db:
                await db.execute(text("UPDATE recommendations SET status='approved'"))


async def test_groq_minimization_and_fallback(app_client, monkeypatch):
    c = app_client
    a, key = await synced(c)
    settings = get_settings()
    monkeypatch.setattr(settings, "groq_api_key", "unit-test")
    monkeypatch.setattr(settings, "groq_enable_agents", True)
    mock = AsyncMock(
        return_value=(
            Brief(question="What caused the spending spike?", topic="spike"),
            "test",
        )
    )
    monkeypatch.setattr(groq_service, "complete_json", mock)

    async def execute():
        result = await start(c, a, key, use_groq=True)
        assert result.status_code == 201
        return (await c.get("/api/v1/agents/runs/" + result.json()["id"])).json()

    first = await execute()
    assert first["brief"]["source"] == "groq"
    assert set(mock.call_args.kwargs["context_payload"]) == {"topics"}
    assert all(s not in str(mock.call_args) for s in [a["org_id"], a["slug"], key])
    mock.side_effect = GroqUnavailableError("hidden failure")
    second = await execute()
    assert second["brief"]["source"] == "fallback" and "hidden failure" not in str(
        second
    )
    for field in ("forecast", "monitoring", "billing", "estimated_monthly_usd"):
        assert first[field] == second[field]
    mock.side_effect = None
    mock.return_value = (
        Brief(topic="spike", question="Who can delete this resource?"),
        "test",
    )
    assert (await execute())["brief"]["source"] == "fallback"


async def test_unsynced_and_revoked(app_client, monkeypatch):
    c = app_client
    a, _ = await owner(c)
    key = await new(c, a)
    assert (await start(c, a, key)).status_code == 409
    await c.post("/api/v1/cloud-accounts/" + key + "/sync", headers=headers(a))
    from app.services import analysis

    original = analysis.analyze

    async def revoke(snapshot, enabled):
        result = await original(snapshot, enabled)
        async with tenant_session(UUID(a["org_id"])) as db:
            await db.execute(text("UPDATE sessions SET revoked_at=now()"))
        return result

    monkeypatch.setattr(analysis, "analyze", revoke)
    assert (await start(c, a, key)).status_code == 401
    async with tenant_session(UUID(a["org_id"])) as db:
        assert await db.scalar(text("SELECT count(*) FROM analysis_runs")) == 0


async def test_resync_invalidates_inflight_results(app_client, monkeypatch):
    from app.services import analysis

    c = app_client
    a, key = await synced(c)
    original = analysis.analyze

    async def resync(snapshot, enabled):
        result = await original(snapshot, enabled)
        response = await c.post(
            f"/api/v1/cloud-accounts/{key}/sync", headers=headers(a)
        )
        assert response.status_code == 200
        return result

    monkeypatch.setattr(analysis, "analyze", resync)
    assert (await start(c, a, key)).status_code == 409
    async with tenant_session(UUID(a["org_id"])) as db:
        for table in ("analysis_runs", "recommendations", "agent_run_logs"):
            assert await db.scalar(text(f"SELECT count(*) FROM {table}")) == 0


async def test_account_scope_history_and_removal(app_client):
    c = app_client
    a, key = await synced(c)
    second = await new(c, a, "second-simulation")
    assert (
        await c.post(f"/api/v1/cloud-accounts/{second}/sync", headers=headers(a))
    ).status_code == 200
    result = await start(c, a, key)
    assert result.status_code == 201
    path = "/api/v1/agents/runs/" + result.json()["id"]
    assert (await c.get(path)).json()["forecast"]["scope"] == "single_account"
    assert (await c.get("/api/v1/agents/runs?account_id=" + second)).json()[
        "items"
    ] == []
    # Even within a tenant, mixing another account's resource into a run is forbidden.
    with pytest.raises(DBAPIError) as denied:
        async with tenant_session(UUID(a["org_id"])) as db:
            await db.execute(
                text("""INSERT INTO recommendations
            (id,org_id,analysis_run_id,resource_id,action_type,title,estimated_monthly_savings_usd,
             risk_level,performance_impact,reasoning,evidence,proposed_action_payload,status,data_source)
            SELECT gen_random_uuid(),r.org_id,r.analysis_run_id,s.id,r.action_type,r.title,
            r.estimated_monthly_savings_usd,r.risk_level,r.performance_impact,r.reasoning,
            r.evidence,r.proposed_action_payload,r.status,r.data_source
            FROM recommendations r JOIN resources s ON s.org_id=r.org_id
            WHERE s.cloud_account_id=:account LIMIT 1"""),
                {"account": UUID(second)},
            )
    assert denied.value.orig.sqlstate == "42501"
    assert (
        await c.delete("/api/v1/cloud-accounts/" + key, headers=headers(a))
    ).status_code == 204
    assert (await c.get(path)).status_code == 404
    assert (await start(c, a, second)).status_code == 201


async def test_groq_sdk_transport_and_opt_in(app_client, monkeypatch):
    import json

    import httpx
    from groq import AsyncGroq

    actor, key = await synced(app_client)
    calls = []

    def respond(request):
        payload = json.loads(request.content)
        calls.append(json.loads(payload["messages"][-1]["content"]))
        content = json.dumps(
            {
                "topic": "coverage",
                "question": "Which workloads have incomplete monitoring data?",
            }
        )
        return httpx.Response(
            200,
            json={
                "id": "mock",
                "model": payload["model"],
                "object": "chat.completion",
                "created": 1,
                "choices": [
                    {
                        "index": 0,
                        "finish_reason": "stop",
                        "message": {"role": "assistant", "content": content},
                    }
                ],
            },
        )

    settings = get_settings()
    monkeypatch.setattr(settings, "groq_api_key", "test-only")
    async with AsyncGroq(
        api_key="test-only",
        http_client=httpx.AsyncClient(transport=httpx.MockTransport(respond)),
    ) as client:
        monkeypatch.setattr(groq_service, "_client", client)
        assert (await start(app_client, actor, key, use_groq=True)).status_code == 201
        monkeypatch.setattr(settings, "groq_enable_agents", True)
        assert (await start(app_client, actor, key)).status_code == 201
        assert calls == []
        result = await start(app_client, actor, key, use_groq=True)
        report = (
            await app_client.get("/api/v1/agents/runs/" + result.json()["id"])
        ).json()
        assert report["brief"]["source"] == "groq"
        assert len(calls) == 1 and set(calls[0]) == {"topics"}
        assert set(calls[0]["topics"]) <= {
            "budget",
            "spike",
            "capacity",
            "coverage",
            "schedule",
            "storage",
            "baseline",
        }
