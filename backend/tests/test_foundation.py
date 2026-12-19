from secrets import token_urlsafe
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.database import tenant_session
from app.services.authz_service import PERMISSIONS
from tests.test_security_isolation import _register_org, mail


async def owner(client):
    slug = uuid4().hex
    email = slug + "@example.com"
    password = token_urlsafe()
    admin = await _register_org(
        client,
        name="Demo",
        slug=slug,
        full_name="Demo User",
        email=email,
        password=password,
    )
    return admin, dict(organization_slug=slug, email=email, password=password)


async def test_reset_replay_and_revocation(app_client):
    admin, login = await owner(app_client)
    email = login["email"]
    assert (
        await app_client.post(
            "/api/v1/auth/verify-email",
            json=dict(token=mail(email, "verify"), password=login["password"]),
        )
    ).status_code == 400
    assert (
        await app_client.post(
            "/api/v1/auth/forgot-password",
            json=dict(email=email, organization_slug=admin["slug"]),
        )
    ).status_code == 202
    reset = dict(token=mail(email, "reset"), password=token_urlsafe())
    assert (
        await app_client.post("/api/v1/auth/reset-password", json=reset)
    ).status_code == 204
    assert (
        await app_client.post("/api/v1/auth/reset-password", json=reset)
    ).status_code == 400
    assert (await app_client.get("/api/v1/auth/me")).status_code == 401
    login["totp_code"] = admin["codes"][0]
    assert (await app_client.post("/api/v1/auth/login", json=login)).status_code == 401
    login["password"] = reset["password"]
    assert (await app_client.post("/api/v1/auth/login", json=login)).status_code == 200
    assert (await app_client.post("/api/v1/auth/login", json=login)).status_code == 401


@pytest.mark.parametrize("expiry", ["last_seen", "expires_at", "membership"])
async def test_expiry(app_client, expiry, monkeypatch):
    admin, _ = await owner(app_client)
    if expiry == "membership":
        async with tenant_session(UUID(admin["org_id"])) as db:
            await db.execute(text("UPDATE organization_members SET is_active=false"))
    else:
        from datetime import timedelta

        from app.services import auth_service

        future = auth_service.now() + timedelta(
            minutes=31 if expiry == "last_seen" else 721
        )
        if expiry == "expires_at":
            async with tenant_session(UUID(admin["org_id"])) as db:
                await db.execute(
                    text("UPDATE sessions SET last_seen=:future"), dict(future=future)
                )
        monkeypatch.setattr(auth_service, "now", lambda: future)
    assert (await app_client.get("/api/v1/org")).status_code == 401


async def test_request_guard(app_client):
    path = "/api/v1/auth/register"
    secret = token_urlsafe()
    bad = await app_client.post(path, json=dict(password=secret, role="owner"))
    assert bad.status_code == 422 and secret not in bad.text
    assert bad.headers["cache-control"] == "no-store"
    assert (await app_client.post(path, content=b"x" * 65537)).status_code == 413
    assert (
        await app_client.post(
            path, json={}, headers={"Origin": "https://invalid.example"}
        )
    ).status_code == 403
    assert (await app_client.post(path, content=b"{}")).status_code == 415
    assert (await app_client.get("/api/v1/org")).status_code == 401


async def test_roles_and_cross_session_csrf(app_client):
    a, _ = await owner(app_client)
    b, _ = await owner(app_client)
    path = "/api/v1/org/users/" + b["user_id"] + "/role"
    assert (
        await app_client.patch(
            path, json={"role": "viewer"}, headers={"X-CSRF-Token": a["csrf"]}
        )
    ).status_code == 403
    headers = {"X-CSRF-Token": b["csrf"]}
    assert (
        await app_client.patch(path, json={"role": "viewer"}, headers=headers)
    ).status_code == 403
    assert (
        await app_client.patch(path, json={"role": "platform_admin"}, headers=headers)
    ).status_code == 422
    assert (
        await app_client.patch(
            "/api/v1/org", json={"org_id": a["org_id"]}, headers=headers
        )
    ).status_code == 422
    assert (
        await app_client.post(
            "/api/v1/cloud-accounts",
            json={"mode": "live", "account_ref": "111", "name": "live"},
            headers=headers,
        )
    ).status_code == 422
    assert PERMISSIONS["platform_admin"] == {"platform"}
    assert "approve" not in PERMISSIONS["analyst"]
    assert "members" not in PERMISSIONS["cloud_admin"]


async def test_account_throttle_and_generic_failure(app_client):
    login = {
        "organization_slug": "invalid' OR true--",
        "email": uuid4().hex + "@example.com",
        "password": token_urlsafe(),
    }
    for i in range(9):
        response = await app_client.post("/api/v1/auth/login", json=login)
        assert response.status_code == (429 if i == 8 else 401)
        assert login["password"] not in response.text


async def test_runtime_privileges_and_pooled_context(pg_cluster):
    engine = create_async_engine(pg_cluster["app_url"], pool_size=1, max_overflow=0)
    try:
        async with engine.begin() as c:
            assert await c.scalar(
                text(
                    "SELECT NOT (rolsuper OR rolbypassrls OR rolcreatedb OR rolcreaterole) FROM pg_roles WHERE rolname=current_user"
                )
            )
            assert not await c.scalar(
                text(
                    "SELECT has_schema_privilege('public','CREATE') OR has_table_privilege('login_routes','SELECT') OR has_table_privilege('alembic_version','UPDATE')"
                )
            )
            rows = (
                await c.execute(
                    text("""SELECT relname,relrowsecurity,relforcerowsecurity,
            EXISTS(SELECT FROM pg_policy WHERE polrelid=pg_class.oid AND NOT polpermissive)
            FROM pg_class WHERE relnamespace='public'::regnamespace AND relkind='r'
            AND relname NOT IN ('alembic_version','login_routes','roles','permissions','role_permissions')""")
                )
            ).all()
            grants = await c.execute(
                text("SELECT role,permission FROM role_permissions")
            )
            assert set(grants) == {
                (role, p)
                for role, permissions in PERMISSIONS.items()
                for p in permissions
            }
            assert len(rows) >= 15 and all(
                rls and force and restrict for _, rls, force, restrict in rows
            )
            await c.execute(
                text("SELECT set_config('app.is_platform_admin','true',true)")
            )
            assert not await c.scalar(text("SELECT count(*) FROM organizations"))
        for rollback in (True, False):
            async with engine.connect() as c:
                await c.execute(
                    text("SELECT set_config('app.current_org_id',:id,true)"),
                    dict(id=str(uuid4())),
                )
                if rollback:
                    await c.rollback()
                else:
                    await c.commit()
            async with engine.begin() as c:
                assert not await c.scalar(
                    text("SELECT current_setting('app.current_org_id',true)")
                )
        for sql in [
            "ALTER TABLE users DISABLE ROW LEVEL SECURITY",
            "UPDATE audit_logs SET event_type='changed'",
            "DELETE FROM organizations",
            "DELETE FROM recommendations",
            "UPDATE resources SET state='changed'",
        ]:
            with pytest.raises(DBAPIError) as err:
                async with engine.begin() as c:
                    await c.execute(text(sql))
            assert err.value.orig.sqlstate == "42501"
    finally:
        await engine.dispose()


async def test_financial_agent_and_approval_rows(app_client, pg_cluster):
    a, _ = await owner(app_client)
    b, _ = await owner(app_client)
    org = UUID(b["org_id"])
    data = dict(o=org, u=UUID(b["user_id"]), c=uuid4(), r=uuid4(), rec=uuid4())
    admin = create_async_engine(pg_cluster["fixture_admin_url"])
    try:
        async with admin.begin() as c:
            for sql in [
                "INSERT INTO cloud_accounts(id,org_id,provider,name,account_ref,mode,created_at) VALUES(:c,:o,'aws','example','111','simulation',now())",
                "INSERT INTO billing_records(id,org_id,cloud_account_id,usage_date,service_name,cost_usd,data_source) VALUES(gen_random_uuid(),:o,:c,current_date,'EC2',100,'simulated')",
                "INSERT INTO analysis_runs(id,org_id,cloud_account_id,status,data_source,unified_summary,started_at) VALUES(:r,:o,:c,'complete','simulated','{}',now())",
                "INSERT INTO agent_run_logs(id,org_id,analysis_run_id,agent_name,status,llm_mode,input_summary,output_payload,latency_ms,created_at) VALUES(gen_random_uuid(),:o,:r,'billing','complete','off','{}','{}',0,now())",
                "INSERT INTO recommendations(id,org_id,analysis_run_id,action_type,title,estimated_monthly_savings_usd,risk_level,performance_impact,reasoning,evidence,proposed_action_payload,status,data_source,created_at) VALUES(:rec,:o,:r,'resize','demo',100,'low','low','demo','{}','{}','approved','simulated',now())",
                "INSERT INTO approval_decisions(id,org_id,recommendation_id,decided_by_user_id,decision,decided_at) VALUES(gen_random_uuid(),:o,:rec,:u,'approved',now())",
            ]:
                await c.execute(text(sql), data)
        for actor, expected in [(a, 0), (b, 1)]:
            async with tenant_session(UUID(actor["org_id"])) as db:
                for table in [
                    "billing_records",
                    "analysis_runs",
                    "agent_run_logs",
                    "recommendations",
                    "approval_decisions",
                ]:
                    assert (
                        await db.scalar(
                            text(f"SELECT count(*) FROM {table} WHERE org_id=:o"), data
                        )
                        == expected
                    )
    finally:
        await admin.dispose()


async def test_background_read_rechecks_actor(app_client):
    import asyncio
    from dataclasses import replace

    from fastapi import HTTPException

    from app.services.auth_service import resolve_session_token
    from app.services.job_scope import analysis_scope

    a, _ = await owner(app_client)
    b, _ = await owner(app_client)
    alice = await resolve_session_token(a["cookies"]["nimbusiq_session"])
    bob = await resolve_session_token(b["cookies"]["nimbusiq_session"])

    async def read(actor):
        async with analysis_scope(actor) as db:
            return (await db.execute(text("SELECT id FROM organizations"))).scalar_one()

    assert await asyncio.gather(read(alice), read(bob)) == [alice.org_id, bob.org_id]
    with pytest.raises(HTTPException):
        await read(replace(alice, org_id=bob.org_id))
    assert (
        await app_client.post(
            "/api/v1/auth/logout-all", headers={"X-CSRF-Token": b["csrf"]}
        )
    ).status_code == 204
    with pytest.raises(HTTPException):
        await read(bob)


async def test_email_verification_required_and_expiring(app_client):
    slug = uuid4().hex
    email = slug + "@example.org"
    login = dict(organization_slug=slug, email=email, password=token_urlsafe())
    registration = await app_client.post(
        "/api/v1/auth/register",
        json=dict(**login, organization_name="Org", full_name="Test User"),
    )
    assert registration.status_code == 202 and not registration.cookies
    assert (await app_client.post("/api/v1/auth/login", json=login)).status_code == 401
    token = mail(email, "verify")
    from app.services.auth_service import scope

    async with tenant_session(scope(token)) as db:
        await db.execute(text("UPDATE users SET action_expiry=now()"))
    assert (
        await app_client.post(
            "/api/v1/auth/verify-email",
            json=dict(token=token, password=login["password"]),
        )
    ).status_code == 400


async def test_unsafe_role_rejected(pg_cluster, monkeypatch):
    from app.core.config import get_settings
    from app.core.database import auth_lookup_session, dispose_engine

    await dispose_engine()
    monkeypatch.setattr(get_settings(), "database_app_url", pg_cluster["fixture_admin_url"])
    try:
        with pytest.raises(RuntimeError, match="Unsafe database role"):
            async with auth_lookup_session():
                pytest.fail("superuser accepted")
    finally:
        await dispose_engine()
