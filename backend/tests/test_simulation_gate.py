"""Exercise the public workflow with real sessions, RLS and generated agent output."""

import asyncio
from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.database import tenant_session
from tests.test_cloud import headers
from tests.test_intelligence import start, synced

BASE = "/api/v1/approvals"


async def setup(c):
    a, key = await synced(c)
    run = (await start(c, a, key)).json()["id"]
    items = (
        await c.get(BASE + "?status=pending_approval&run_id=" + run, headers=headers(a))
    ).json()["items"]
    assert len(items) > 2
    return a, key, items


async def decide(c, a, r, choice="approved", **extra):
    return await c.post(
        BASE + "/" + r["id"] + "/decide",
        headers=headers(a),
        json={"decision": choice, **extra},
    )


async def execute(c, a, r, d, **extra):
    return await c.post(
        BASE + "/" + r["id"] + "/execute",
        headers=headers(a),
        json={"decision_id": d, "mode": "simulation", **extra},
    )


async def test_exact_approval_replay_and_tenant_boundary(app_client):
    c = app_client
    a, key, items = await setup(c)
    b, _, others = await setup(c)
    r, s = items[:2]
    assert (await execute(c, a, r, str(uuid4()))).status_code == 409
    assert (await decide(c, b, r)).status_code == 404
    assert (await decide(c, a, r, action="delete")).status_code == 422
    assert (
        await c.post(BASE + "/" + r["id"] + "/decide", json={"decision": "approved"})
    ).status_code == 403
    assert (await decide(c, a, s, "rejected")).json()["execution"] is None
    assert (await decide(c, a, s)).status_code == 409
    decisions = await asyncio.gather(decide(c, a, r), decide(c, a, r))
    assert sorted(x.status_code for x in decisions) == [200, 409]
    decision = next(x.json() for x in decisions if x.status_code == 200)
    assert decision["execution"] is None
    d = decision["recommendation"]["decision_id"]
    assert (await c.get("/api/v1/executions", headers=headers(a))).json()["items"] == []
    assert (await execute(c, b, r, d)).status_code == 404
    assert (await execute(c, b, others[0], d)).status_code == 409
    assert (await execute(c, a, s, d)).status_code == 409
    assert (await execute(c, a, r, d, mode="live")).status_code == 422
    assert (await execute(c, a, r, d, state="stopped")).status_code == 422
    assert (
        await c.post(
            BASE + "/" + r["id"] + "/execute",
            json={"mode": "simulation", "decision_id": d},
        )
    ).status_code == 403
    results = await asyncio.gather(execute(c, a, r, d), execute(c, a, r, d))
    assert sorted(x.status_code for x in results) == [200, 409]
    ex = next(x.json()["execution"] for x in results if x.status_code == 200)
    assert ex["mode"] == "simulation" and ex["status"] == "verified"
    v = ex["verification_result"]
    assert Decimal(str(v["previous_cost"])) - Decimal(str(v["new_cost"])) == Decimal(
        str(v["verified_monthly_savings_usd"])
    )
    assert (await c.get("/api/v1/executions", headers=headers(b))).json()["items"] == []
    foreign = (await c.get(BASE, headers=headers(b))).json()["items"]
    assert {i["id"] for i in foreign} == {i["id"] for i in others}
    assert all(i["org_id"] == b["org_id"] for i in foreign)
    summary = (
        await c.get(BASE + "/summary?account_id=" + key, headers=headers(a))
    ).json()
    assert summary["executed"] == 1 and Decimal(summary["verified_usd"]) == Decimal(
        str(v["verified_monthly_savings_usd"])
    )
    assert (
        await c.get(BASE + "/summary?account_id=" + key, headers=headers(b))
    ).status_code == 404
    assert (
        await c.post(f"/api/v1/cloud-accounts/{key}/sync", headers=headers(a))
    ).status_code == 200
    async with tenant_session(UUID(a["org_id"])) as db:
        row = (
            await db.execute(
                text("SELECT state,monthly_cost_usd FROM resources WHERE id=:id"),
                {"id": UUID(r["resource_id"])},
            )
        ).one()
        assert row.state == v["new_state"] and row.monthly_cost_usd == Decimal(
            str(v["new_cost"])
        )
        assert await db.scalar(text("SELECT count(*) FROM execution_logs")) == 1
        assert await db.scalar(text("SELECT count(*) FROM approval_decisions")) == 2
        assert set(
            await db.scalars(
                text(
                    "SELECT event_type FROM audit_logs WHERE entity_type='recommendation'"
                )
            )
        ) == {"approval.approved", "approval.rejected", "execution.verified"}


async def test_resync_blocks_approval(app_client):
    c = app_client
    a, key, items = await setup(c)
    r = items[0]
    d = (await decide(c, a, r)).json()["recommendation"]["decision_id"]
    await c.post(f"/api/v1/cloud-accounts/{key}/sync", headers=headers(a))
    result = (await execute(c, a, r, d)).json()
    assert result["execution"]["status"] == "blocked"
    assert result["recommendation"]["verified_monthly_savings_usd"] is None
    assert (await execute(c, a, r, d)).status_code == 409


async def test_verification_failure_rolls_back(app_client, pg_cluster):
    c = app_client
    a, _, items = await setup(c)
    r = items[0]
    d = (await decide(c, a, r)).json()["recommendation"]["decision_id"]
    admin = create_async_engine(pg_cluster["fixture_admin_url"])
    try:
        async with admin.begin() as db:
            await db.execute(
                text("""CREATE FUNCTION force_mismatch() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN NEW.monthly_cost_usd:=0; RETURN NEW; END $$""")
            )
            await db.execute(
                text(
                    "CREATE TRIGGER mismatch BEFORE UPDATE OF state ON resources FOR EACH ROW EXECUTE FUNCTION force_mismatch()"
                )
            )
        result = (await execute(c, a, r, d)).json()
        assert result["execution"]["status"] == "failed"
        assert result["recommendation"]["verified_monthly_savings_usd"] is None
        async with tenant_session(UUID(a["org_id"])) as db:
            row = (
                await db.execute(
                    text("SELECT state,monthly_cost_usd FROM resources WHERE id=:id"),
                    {"id": UUID(r["resource_id"])},
                )
            ).one()
            assert row.state == r["evidence"][
                "state"
            ] and row.monthly_cost_usd == Decimal(r["evidence"]["baseline"])
    finally:
        async with admin.begin() as db:
            await db.execute(text("DROP FUNCTION IF EXISTS force_mismatch() CASCADE"))
        await admin.dispose()


async def test_changed_recommendation_is_not_approved(app_client, pg_cluster):
    c = app_client
    a, _, items = await setup(c)
    r = items[0]
    d = (await decide(c, a, r)).json()["recommendation"]["decision_id"]
    admin = create_async_engine(pg_cluster["fixture_admin_url"])
    try:
        async with admin.begin() as db:
            await db.execute(
                text(
                    "UPDATE recommendations SET performance_impact='Revised impact' WHERE id=:id"
                ),
                {"id": UUID(r["id"])},
            )
    finally:
        await admin.dispose()
    result = (await execute(c, a, r, d)).json()
    assert result["execution"]["status"] == "blocked"
    assert (
        result["execution"]["verification_result"]["reason"]
        == "Recommendation changed since approval"
    )
    assert result["recommendation"]["verified_monthly_savings_usd"] is None


async def test_approved_actions_have_independent_cost_verification(app_client):
    c = app_client
    a, _, items = await setup(c)
    actions = {r["action_type"]: r for r in items}
    assert "storage" in actions and "schedule" in actions
    for name, r in actions.items():
        d = (await decide(c, a, r)).json()["recommendation"]["decision_id"]
        result = (await execute(c, a, r, d)).json()
        assert result["execution"]["status"] == "verified"
        v = result["execution"]["verification_result"]
        assert (
            v["new_state"]
            == {"schedule": "scheduled", "storage": "archived", "resize": "resized"}[
                name
            ]
        )
        rate = {"schedule": "0.60", "storage": "0.20", "resize": "0.75"}[name]

        assert Decimal(str(v["new_cost"])) == (
            Decimal(r["evidence"]["baseline"]) * Decimal(rate)
        ).quantize(Decimal(".01"), rounding=ROUND_HALF_UP)


async def test_session_revoked_between_decision_and_execution(app_client):
    c = app_client
    a, _, items = await setup(c)
    r = items[0]
    d = (await decide(c, a, r)).json()["recommendation"]["decision_id"]
    async with tenant_session(UUID(a["org_id"])) as db:
        await db.execute(text("UPDATE sessions SET revoked_at=now()"))
    assert (await execute(c, a, r, d)).status_code == 401
    async with tenant_session(UUID(a["org_id"])) as db:
        assert await db.scalar(text("SELECT count(*) FROM execution_logs")) == 0
        assert (
            await db.scalar(
                text("SELECT count(*) FROM recommendations WHERE status='approved'")
            )
            == 1
        )
