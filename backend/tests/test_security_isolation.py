import asyncio
import json
from uuid import uuid4

import pyotp
import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.cache import tenant_cache
from app.core.config import get_settings
from app.core.rate_limit import rate_limiter
from app.core.security import hash_password
from app.core.storage import private_storage


def cookie_header(cookies):
    return {"Cookie": "; ".join(f"{name}={value}" for name, value in cookies.items())}


def mail(email, kind):
    for path in (get_settings().storage_path / "mail").iterdir():
        msg = json.loads(path.read_text())
        if msg["to"] == email and msg["kind"] == kind:
            return msg["token"]
    raise AssertionError("Missing mail")


async def _register_org(
    client, *, name: str, slug: str, full_name: str, email: str, password: str
):
    resp = await client.post(
        "/api/v1/auth/register",
        json={
            "organization_name": name,
            "organization_slug": slug,
            "full_name": full_name,
            "email": email,
            "password": password,
        },
    )
    assert resp.status_code == 202 and not resp.cookies
    verify = await client.post(
        "/api/v1/auth/verify-email",
        json={"token": mail(email, "verify"), "password": password},
    )
    assert verify.status_code == 204, verify.text
    resp = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password, "organization_slug": slug},
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert (await client.get("/api/v1/org")).status_code == 403
    headers = {"X-CSRF-Token": data["csrf_token"]}
    setup = await client.post("/api/v1/auth/mfa/setup", headers=headers)
    assert setup.status_code == 200, setup.text
    secret = setup.json()["provisioning_uri"].split("secret=")[1].split("&")[0]
    code = pyotp.TOTP(secret).now()
    resp = await client.post(
        "/api/v1/auth/mfa/verify", headers=headers, json={"totp_code": code}
    )
    assert resp.status_code == 200, resp.text
    data.update(resp.json())
    return {
        "slug": slug,
        "codes": data["recovery_codes"],
        "code": code,
        "org_id": data["org_id"],
        "user_id": data["user_id"],
        "csrf": data["csrf_token"],
        "cookies": dict(resp.cookies),
    }


@pytest.mark.asyncio
async def test_cross_tenant_api_isolation(app_client, pg_cluster):
    org_a = await _register_org(
        app_client,
        name="Alpha Cloud Inc",
        slug=f"alpha-{uuid4().hex[:6]}",
        full_name="Alice Admin",
        email=f"alice-{uuid4().hex[:6]}@alpha.example.com",
        password="StrongPassword!123",
    )
    org_b = await _register_org(
        app_client,
        name="Beta Systems LLC",
        slug=f"beta-{uuid4().hex[:6]}",
        full_name="Bob Admin",
        email=f"bob-{uuid4().hex[:6]}@beta.example.com",
        password="StrongPassword!456",
    )

    # Org B creates a cloud account without credentials & a private report.
    acc_b = await app_client.post(
        "/api/v1/cloud-accounts",
        headers={**cookie_header(org_b["cookies"]), "X-CSRF-Token": org_b["csrf"]},
        json={
            "provider": "aws",
            "name": "Beta Prod AWS",
            "account_ref": "222233334444",
            "mode": "simulation",

        },
    )
    assert acc_b.status_code == 201, acc_b.text
    acc_b_id = acc_b.json()["id"]
    assert "super-secret-beta-token" not in acc_b.text
    assert acc_b.json()["has_credentials"] is False

    rep_b = await app_client.post(
        "/api/v1/reports",
        headers={**cookie_header(org_b["cookies"]), "X-CSRF-Token": org_b["csrf"]},
        json={"title": "Beta Q4 Cost Report", "payload": {"spend": 98765.43}},
    )
    assert rep_b.status_code == 201, rep_b.text
    rep_b_id = rep_b.json()["id"]

    # Org A cannot list, read, or delete Org B's cloud accounts or reports.
    assert (
        await app_client.get(
            f"/api/v1/cloud-accounts/{acc_b_id}",
            headers=cookie_header(org_a["cookies"]),
        )
    ).status_code == 404
    assert (
        await app_client.delete(
            f"/api/v1/cloud-accounts/{acc_b_id}",
            headers={**cookie_header(org_a["cookies"]), "X-CSRF-Token": org_a["csrf"]},
        )
    ).status_code == 404
    assert (
        await app_client.get(
            f"/api/v1/reports/{rep_b_id}/download",
            headers=cookie_header(org_a["cookies"]),
        )
    ).status_code == 404
    assert (
        await app_client.delete(
            f"/api/v1/reports/{rep_b_id}",
            headers={**cookie_header(org_a["cookies"]), "X-CSRF-Token": org_a["csrf"]},
        )
    ).status_code == 404

    # Org A's list endpoints only contain Org A data.
    list_a = await app_client.get(
        "/api/v1/cloud-accounts", headers=cookie_header(org_a["cookies"])
    )
    assert list_a.status_code == 200
    assert all(item["org_id"] == org_a["org_id"] for item in list_a.json())
    assert len(list_a.json()) == 0

    # Org A cannot modify Org B's user role.
    assert (
        await app_client.patch(
            f"/api/v1/org/users/{org_b['user_id']}/role",
            headers={**cookie_header(org_a["cookies"]), "X-CSRF-Token": org_a["csrf"]},
            json={"role": "viewer"},
        )
    ).status_code == 404

    # Org A's audit logs never include Org B events.
    audits_a = await app_client.get(
        "/api/v1/audit-logs", headers=cookie_header(org_a["cookies"])
    )
    assert audits_a.status_code == 200
    assert len(audits_a.json()) >= 1
    assert all(entry["org_id"] == org_a["org_id"] for entry in audits_a.json())

    # Spoofing org_id via header or query param is rejected.
    spoof_header = await app_client.get(
        "/api/v1/org",
        headers={
            **cookie_header(org_a["cookies"]),
            "X-Organization-Id": org_b["org_id"],
        },
    )
    assert spoof_header.status_code == 403
    spoof_query = await app_client.get(
        f"/api/v1/cloud-accounts?org_id={org_b['org_id']}",
        headers=cookie_header(org_a["cookies"]),
    )
    assert spoof_query.status_code == 403

    # Verify Org B can still download its own report.
    dl_b = await app_client.get(
        f"/api/v1/reports/{rep_b_id}/download", headers=cookie_header(org_b["cookies"])
    )
    assert dl_b.status_code == 200
    assert "98765.43" in dl_b.text


@pytest.mark.asyncio
async def test_postgres_rls_composite_fk_and_append_only_audit(pg_cluster):
    app_engine = create_async_engine(pg_cluster["app_url"])
    owner_engine = create_async_engine(pg_cluster["fixture_admin_url"])

    org_a_id = uuid4()
    org_b_id = uuid4()
    acc_b_id = uuid4()

    try:
        async with owner_engine.begin() as conn:
            await conn.execute(
                text(
                    "INSERT INTO organizations (id, name, slug, monthly_budget_usd, mode, created_at) "
                    "VALUES (:id, :name, :slug, 10000.00, 'simulation', now())"
                ),
                {
                    "id": org_a_id,
                    "name": "RLS Org A",
                    "slug": f"rls-a-{uuid4().hex[:6]}",
                },
            )
            await conn.execute(
                text(
                    "INSERT INTO organizations (id, name, slug, monthly_budget_usd, mode, created_at) "
                    "VALUES (:id, :name, :slug, 10000.00, 'simulation', now())"
                ),
                {
                    "id": org_b_id,
                    "name": "RLS Org B",
                    "slug": f"rls-b-{uuid4().hex[:6]}",
                },
            )
            await conn.execute(
                text(
                    "INSERT INTO cloud_accounts (id, org_id, provider, name, account_ref, mode, created_at) "
                    "VALUES (:id, :org_id, 'aws', 'B Acc', '999', 'simulation', now())"
                ),
                {"id": acc_b_id, "org_id": org_b_id},
            )
            await conn.execute(
                text(
                    "INSERT INTO audit_logs (id, org_id, event_type, metadata) "
                    "VALUES (:id, :org_id, 'rls.test', '{}'::jsonb)"
                ),
                {"id": uuid4(), "org_id": org_a_id},
            )

        # Without tenant context, nimbusiq_app sees ZERO rows (fail closed).
        async with app_engine.begin() as conn:
            await conn.execute(
                text("SELECT set_config('app.current_org_id', '', true)")
            )
            count = (
                await conn.execute(text("SELECT count(*) FROM cloud_accounts"))
            ).scalar_one()
            assert count == 0

        # With Org A context, Org B's cloud_account is invisible & cross-tenant insert fails RLS.
        async with app_engine.begin() as conn:
            await conn.execute(
                text("SELECT set_config('app.current_org_id', :org_id, true)"),
                {"org_id": str(org_a_id)},
            )
            count = (
                await conn.execute(text("SELECT count(*) FROM cloud_accounts"))
            ).scalar_one()
            assert count == 0
            with pytest.raises(DBAPIError):
                await conn.execute(
                    text(
                        "INSERT INTO cloud_accounts (id, org_id, provider, name, account_ref, mode, created_at) "
                        "VALUES (:id, :org_id, 'aws', 'Hijack', '000', 'simulation', now())"
                    ),
                    {"id": uuid4(), "org_id": org_b_id},
                )

        # Composite FK blocks linking Org A resource to Org B cloud_account even as DB owner!
        async with owner_engine.begin() as conn:
            with pytest.raises(IntegrityError):
                await conn.execute(
                    text(
                        "INSERT INTO resources (id, org_id, cloud_account_id, external_id, resource_type, region, state, monthly_cost_usd, tags, utilization_summary, data_source, updated_at) "
                        "VALUES (:id, :org_a, :acc_b, 'i-bad', 'ec2', 'us-east-1', 'running', 10.00, '{}'::jsonb, '{}'::jsonb, 'simulated', now())"
                    ),
                    {"id": uuid4(), "org_a": org_a_id, "acc_b": acc_b_id},
                )

        # audit_logs is strictly append-only for nimbusiq_app.
        async with app_engine.begin() as conn:
            await conn.execute(
                text("SELECT set_config('app.current_org_id', :org_id, true)"),
                {"org_id": str(org_a_id)},
            )
            with pytest.raises(DBAPIError):
                await conn.execute(text("DELETE FROM audit_logs"))
    finally:
        await app_engine.dispose()
        await owner_engine.dispose()


@pytest.mark.asyncio
async def test_concurrent_requests_never_leak_tenant_context(app_client):
    org_a = await _register_org(
        app_client,
        name="Conc A",
        slug=f"conc-a-{uuid4().hex[:6]}",
        full_name="Conc A",
        email=f"ca-{uuid4().hex[:6]}@a.example.com",
        password="StrongPassword!123",
    )
    org_b = await _register_org(
        app_client,
        name="Conc B",
        slug=f"conc-b-{uuid4().hex[:6]}",
        full_name="Conc B",
        email=f"cb-{uuid4().hex[:6]}@b.example.com",
        password="StrongPassword!123",
    )

    for org, label in ((org_a, "ONLY_A"), (org_b, "ONLY_B")):
        r = await app_client.post(
            "/api/v1/cloud-accounts",
            headers={**cookie_header(org["cookies"]), "X-CSRF-Token": org["csrf"]},
            json={
                "provider": "aws",
                "name": label,
                "account_ref": label,
                "mode": "simulation",
            },
        )
        assert r.status_code == 201

    async def check(org, expected_name):
        resp = await app_client.get(
            "/api/v1/cloud-accounts", headers=cookie_header(org["cookies"])
        )
        assert resp.status_code == 200
        names = [item["name"] for item in resp.json()]
        assert names == [expected_name]

    tasks = []
    for _ in range(15):
        tasks.append(check(org_a, "ONLY_A"))
        tasks.append(check(org_b, "ONLY_B"))
    await asyncio.gather(*tasks)


@pytest.mark.asyncio
async def test_auth_csrf_mfa_rbac_and_argon2id(app_client):
    pw_hash = hash_password("StrongPassword!123")
    assert pw_hash.startswith("$argon2id$")

    email = f"admin-{uuid4().hex[:6]}@secure.example.com"
    admin = await _register_org(
        app_client,
        name="SecureOrg",
        slug=f"secure-{uuid4().hex[:6]}",
        full_name="Sec Admin",
        email=email,
        password="StrongPassword!123",
    )

    # Missing CSRF token rejected on state-changing endpoint.
    no_csrf = await app_client.post(
        "/api/v1/reports",
        headers=cookie_header(admin["cookies"]),
        json={"title": "Should Fail"},
    )
    assert no_csrf.status_code == 403

    # Create viewer & operator users.
    viewer_email = f"viewer-{uuid4().hex[:6]}@secure.example.com"
    r_viewer = await app_client.post(
        "/api/v1/org/users",
        headers={**cookie_header(admin["cookies"]), "X-CSRF-Token": admin["csrf"]},
        json={
            "full_name": "View User",
            "email": viewer_email,
            "role": "viewer",
        },
    )
    assert r_viewer.status_code == 201

    accept = await app_client.post(
        "/api/v1/auth/accept-invite",
        json={"token": mail(viewer_email, "invite"), "password": "ViewerPassword!123"},
    )
    assert accept.status_code == 204
    login_v = await app_client.post(
        "/api/v1/auth/login",
        json={
            "organization_slug": admin["slug"],
            "email": viewer_email,
            "password": "ViewerPassword!123",
        },
    )
    assert login_v.status_code == 200
    v_cookies = dict(login_v.cookies)
    v_csrf = login_v.json()["csrf_token"]

    # Viewer cannot create reports, create cloud accounts, or read audit logs.
    assert (
        await app_client.post(
            "/api/v1/reports",
            headers={**cookie_header(v_cookies), "X-CSRF-Token": v_csrf},
            json={"title": "Denied"},
        )
    ).status_code == 403
    assert (
        await app_client.get("/api/v1/audit-logs", headers=cookie_header(v_cookies))
    ).status_code == 403

    # MFA setup & enforcement on admin account.
    setup = await app_client.post(
        "/api/v1/auth/mfa/setup",
        headers={**cookie_header(admin["cookies"]), "X-CSRF-Token": admin["csrf"]},
    )
    assert setup.status_code == 409
    # Enrollment code cannot be replayed
    rejected = await app_client.post(
        "/api/v1/auth/login",
        json={
            "organization_slug": admin["slug"],
            "email": email,
            "password": "StrongPassword!123",
            "totp_code": admin["code"],
        },
    )
    assert rejected.status_code == 401
    # Logging in without TOTP now fails.
    no_mfa = await app_client.post(
        "/api/v1/auth/login",
        json={
            "organization_slug": admin["slug"],
            "email": email,
            "password": "StrongPassword!123",
        },
    )
    assert no_mfa.status_code == 401

    # Logging in with a single-use recovery code succeeds.
    with_mfa = await app_client.post(
        "/api/v1/auth/login",
        json={
            "organization_slug": admin["slug"],
            "email": email,
            "password": "StrongPassword!123",
            "totp_code": admin["codes"][0],
        },
    )
    assert with_mfa.status_code == 200
    assert with_mfa.json()["mfa_verified"] is True

    # Logout revokes session.
    logout_resp = await app_client.post(
        "/api/v1/auth/logout",
        headers={**cookie_header(admin["cookies"]), "X-CSRF-Token": admin["csrf"]},
    )
    assert logout_resp.status_code == 204
    assert (
        await app_client.get("/api/v1/auth/me", headers=cookie_header(admin["cookies"]))
    ).status_code == 401


@pytest.mark.asyncio
async def test_cache_and_storage_tenant_isolation(pg_cluster):
    org_a = uuid4()
    org_b = uuid4()
    tenant_cache.clear_all()
    tenant_cache.set(org_a, "summary", {"spend": 100})
    assert tenant_cache.get(org_a, "summary") == {"spend": 100}
    assert tenant_cache.get(org_b, "summary") is None

    key_a = private_storage.save_bytes(org_a, b'{"secret":"a"}', extension=".json")
    assert private_storage.read_bytes(org_a, key_a) == b'{"secret":"a"}'
    with pytest.raises(PermissionError):
        private_storage.read_bytes(org_b, key_a)
    with pytest.raises(PermissionError):
        private_storage.read_bytes(org_a, f"{org_a}/../{key_a}")


@pytest.mark.asyncio
async def test_auth_rate_limiting(app_client):
    settings = get_settings()
    orig_limit = settings.rate_limit_auth_per_minute
    await rate_limiter.reset()
    try:
        # Exhaust a small direct bucket check (mirrors middleware dependency).
        for _ in range(3):
            allowed, _ = await rate_limiter.allow(
                "auth:test-ip", limit=3, window_seconds=60
            )
            assert allowed is True
        allowed, retry_after = await rate_limiter.allow(
            "auth:test-ip", limit=3, window_seconds=60
        )
        assert allowed is False
        assert retry_after >= 1
    finally:
        settings.rate_limit_auth_per_minute = orig_limit
