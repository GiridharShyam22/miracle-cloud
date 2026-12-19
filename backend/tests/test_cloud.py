import asyncio
from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.cloud.simulation import SimulatedAWS
from app.core.database import tenant_session
from tests.test_foundation import owner
from tests.test_security_isolation import cookie_header


def headers(actor):
    return {**cookie_header(actor["cookies"]), "X-CSRF-Token": actor["csrf"]}


async def new(client, actor, ref="demo-west"):
    response = await client.post(
        "/api/v1/cloud-accounts",
        headers=headers(actor),
        json={"account_ref": ref, "name": "Sandbox"},
    )
    assert response.status_code == 201
    return response.json()["id"]


def test_reproducible_calendar():
    provider = SimulatedAWS()
    day = date(2026, 12, 18)
    a = provider.snapshot("alpha", day)
    b = provider.snapshot("alpha", day + timedelta(days=1))
    assert a == provider.snapshot("alpha", day)
    assert a.billing[5:] == b.billing[:-5]
    assert a.metrics[1:30] == b.metrics[:29]
    assert a.billing != provider.snapshot("beta", day).billing
    assert any(r["state"] == "available" for r in a.resources)
    assert any(m["cpu_pct"] and m["memory_pct"] is None for m in a.metrics)


async def test_sync_and_reconcile(app_client):
    c = app_client
    a, _ = await owner(c)
    key = await new(c, a)
    url = f"/api/v1/cloud-accounts/{key}/sync"
    assert (await c.post(url, json={})).status_code == 403
    assert (
        await c.post(url, headers=headers(a), json={"mode": "live"})
    ).status_code == 422
    first = await c.post(url, headers=headers(a), json={})
    assert first.status_code == 200, first.text
    assert first.json()["samples"] == 3480
    duplicate = await c.post(
        "/api/v1/cloud-accounts",
        headers=headers(a),
        json={"name": "Duplicate", "account_ref": "demo-west"},
    )
    assert duplicate.status_code == 409
    before = (await c.get("/api/v1/resources?limit=100")).json()
    assert before["has_more"]
    results = await asyncio.gather(
        *(c.post(url, headers=headers(a), json={}) for _ in range(2))
    )
    assert all(r.status_code == 200 for r in results)
    assert (
        before["items"][0]["id"]
        == (await c.get("/api/v1/resources")).json()["items"][0]["id"]
    )
    summary = (await c.get("/api/v1/billing/summary")).json()
    assert len(summary["daily"]) == 30 and len(summary["services"]) == 5
    assert len((await c.get("/api/v1/billing/summary?days=90")).json()["daily"]) == 90
    items = (
        before["items"] + (await c.get("/api/v1/resources?offset=100")).json()["items"]
    )
    assert len(items) == 116
    total = Decimal(summary["total_usd"])
    for group in (items, summary["services"], summary["daily"]):
        assert sum(Decimal(i["cost_usd"]) for i in group) == total > 0
    async with tenant_session(UUID(a["org_id"])) as db:
        assert await db.scalar(text("SELECT count(*) FROM monitoring_metrics")) == 3480
        assert await db.scalar(text("SELECT count(*) FROM billing_records")) == 450
    logs = (await c.get("/api/v1/audit-logs")).json()
    assert (
        len([l for l in logs if l["event_type"] == "cloud_account.simulated_sync"]) == 3
    )


async def test_tenant_access_and_limits(app_client):
    c = app_client
    a, _ = await owner(c)
    b, _ = await owner(c)
    key = await new(c, b)
    url = f"/api/v1/cloud-accounts/{key}/sync"
    assert (await c.post(url, headers=headers(b))).status_code == 200
    rid = (await c.get("/api/v1/resources?service=EC2")).json()["items"][0]["id"]
    metrics = f"/api/v1/resources/{rid}/metrics"
    assert len((await c.get(metrics)).json()["items"]) == 30
    for path in (
        metrics,
        "/api/v1/resources?account_id=" + key,
        "/api/v1/billing/summary?account_id=" + key,
    ):
        assert (await c.get(path, headers=headers(a))).status_code == 404
    assert (await c.post(url, headers=headers(a))).status_code == 404
    assert (await c.get("/api/v1/resources", headers=headers(a))).json()["items"] == []
    assert (await c.get("/api/v1/billing/summary", headers=headers(a))).json()[
        "daily"
    ] == []
    for path in (
        metrics + "?days=31",
        "/api/v1/resources?limit=101",
        "/api/v1/billing/summary?days=91",
    ):
        assert (await c.get(path)).status_code == 422
    async with tenant_session(UUID(a["org_id"])) as db:
        assert await db.scalar(text("SELECT count(*) FROM monitoring_metrics")) == 0
        with pytest.raises(DBAPIError) as err:
            await db.execute(
                text(
                    "INSERT INTO monitoring_metrics(org_id,resource_id,observed_on) VALUES(:org,:rid,current_date)"
                ),
                dict(org=UUID(a["org_id"]), rid=UUID(rid)),
            )
        assert err.value.orig.sqlstate == "23503"
    assert (
        await c.delete("/api/v1/cloud-accounts/" + key, headers=headers(b))
    ).status_code == 204
    assert (await c.get(metrics)).status_code == 404


async def test_no_live_or_secret_inputs(app_client):
    a, _ = await owner(app_client)
    for field, value in [
        ("mode", "live"),
        ("provider", "azure"),
        ("credentials_secret", "private-test"),
        ("read_role_arn", "role"),
        ("exec_role_arn", "role"),
    ]:
        r = await app_client.post(
            "/api/v1/cloud-accounts",
            headers=headers(a),
            json={"name": "Test", "account_ref": "test", field: value},
        )
        assert r.status_code == 422 and "private-test" not in r.text


async def test_failed_sync_rolls_back_every_table(app_client, monkeypatch):
    from app.services import cloud_data

    actor, _ = await owner(app_client)
    key = await new(app_client, actor)

    async def fail(*args, **kwargs):
        raise RuntimeError("deliberate audit failure")

    monkeypatch.setattr(cloud_data, "record_audit_event", fail)
    response = await app_client.post(
        f"/api/v1/cloud-accounts/{key}/sync", headers=headers(actor)
    )
    assert response.status_code == 500
    assert "deliberate" not in response.text
    async with tenant_session(UUID(actor["org_id"])) as db:
        assert (
            await db.execute(
                text("""SELECT (SELECT count(*) FROM resources),
        (SELECT count(*) FROM monitoring_metrics),(SELECT count(*) FROM billing_records),
        (SELECT count(last_synced_at) FROM cloud_accounts)""")
            )
        ).one() == (0, 0, 0, 0)


async def test_multiple_accounts_and_database_live_guard(app_client):
    actor, _ = await owner(app_client)
    keys = [await new(app_client, actor, name) for name in ("sandbox", "payments")]
    amounts = []
    for key in keys:
        response = await app_client.post(
            f"/api/v1/cloud-accounts/{key}/sync", headers=headers(actor)
        )
        assert response.status_code == 200
        result = (
            await app_client.get("/api/v1/billing/summary?account_id=" + key)
        ).json()
        amounts.append(Decimal(result["total_usd"]))
        assert result["resources"] == 116
        rows = (await app_client.get("/api/v1/resources?account_id=" + key)).json()[
            "items"
        ]
        assert {r["account_id"] for r in rows} == {key}
    total = (await app_client.get("/api/v1/billing/summary")).json()
    assert total["resources"] == 232
    assert sum(amounts) == Decimal(total["total_usd"])
    org = UUID(actor["org_id"])
    with pytest.raises(DBAPIError) as err:
        async with tenant_session(org) as db:
            await db.execute(
                text("""INSERT INTO cloud_accounts(id,org_id,provider,name,account_ref,mode,created_at)
            VALUES(gen_random_uuid(),:org,'aws','test','test','live',now())"""),
                {"org": org},
            )
    assert err.value.orig.sqlstate == "42501"
