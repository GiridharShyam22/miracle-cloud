"""Phase 6 tests: Approval workflow, pre-flight safety guards, verified savings, and tenant isolation."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.security import hash_token
from app.models.entities import (
    AnalysisRun,
    CloudAccount,
    Organization,
    Recommendation,
    Resource,
    User,
    UserSession,
)
from app.services import approval_service
from app.services.authz_service import AuthPrincipal


async def _seed_org_and_recs(pg_cluster, slug_prefix: str):
    owner_engine = create_async_engine(pg_cluster["fixture_admin_url"])
    owner_factory = async_sessionmaker(
        bind=owner_engine, class_=AsyncSession, expire_on_commit=False
    )
    org_id = uuid4()
    session_id = uuid4()
    user_id = uuid4()
    account_id = uuid4()
    run_id = uuid4()
    safe_res_id = uuid4()
    prod_res_id = uuid4()
    safe_rec_id = uuid4()
    prod_rec_id = uuid4()
    reject_rec_id = uuid4()

    try:
        async with owner_factory() as conn:
            async with conn.begin():
                conn.add(
                    Organization(
                        id=org_id,
                        name=slug_prefix,
                        slug=f"{slug_prefix}-{uuid4().hex[:6]}",
                        monthly_budget_usd=Decimal("10000.00"),
                        mode="simulation",
                    )
                )
                await conn.flush()
                conn.add(
                    User(
                        id=user_id,
                        org_id=org_id,
                        email=f"{slug_prefix}-{uuid4().hex[:6]}@example.com",
                        full_name="Owner",
                        password_hash="hash",
                        role="owner",
                        is_active=True,
                        verified=True,
                        mfa_enabled=True,
                    )
                )
                await conn.flush()
                conn.add(
                    UserSession(
                        id=session_id,
                        org_id=org_id,
                        user_id=user_id,
                        mfa_verified=True,
                        expires_at=datetime.now(UTC) + timedelta(hours=1),
                        token_hash=hash_token(str(session_id)),
                        csrf_token_hash=hash_token("csrf"),
                    )
                )
                conn.add(
                    CloudAccount(
                        last_synced_at=datetime.now(UTC),
                        id=account_id,
                        org_id=org_id,
                        provider="aws",
                        name="Sim AWS",
                        account_ref="111122223333",
                        mode="simulation",
                    )
                )
                await conn.flush()
                conn.add_all(
                    [
                        Resource(
                            id=safe_res_id,
                            org_id=org_id,
                            cloud_account_id=account_id,
                            external_id="i-dev-idle",
                            resource_type="EC2",
                            region="us-east-1",
                            state="running",
                            monthly_cost_usd=Decimal("250.00"),
                            tags={"Environment": "development"},
                            utilization_summary={},
                            data_source="simulated",
                        ),
                        Resource(
                            id=prod_res_id,
                            org_id=org_id,
                            cloud_account_id=account_id,
                            external_id="i-prod-api",
                            resource_type="EC2",
                            region="us-east-1",
                            state="running",
                            monthly_cost_usd=Decimal("900.00"),
                            tags={"Environment": "production"},
                            utilization_summary={},
                            data_source="simulated",
                        ),
                    ]
                )
                await conn.flush()
                conn.add(
                    AnalysisRun(
                        id=run_id,
                        org_id=org_id,
                        cloud_account_id=account_id,
                        triggered_by_user_id=user_id,
                        status="completed",
                        data_source="simulated",
                        unified_summary={},
                    )
                )
                await conn.flush()
                conn.add_all(
                    [
                        Recommendation(
                            id=safe_rec_id,
                            org_id=org_id,
                            analysis_run_id=run_id,
                            resource_id=safe_res_id,
                            action_type="schedule",
                            title="Schedule idle dev EC2",
                            estimated_monthly_savings_usd=Decimal("100.00"),
                            risk_level="low",
                            performance_impact="minimal",
                            reasoning="Evidence-based test",
                            evidence={
                                "environment": "development",
                                "state": "running",
                                "resource": "i-dev-idle",
                                "baseline": "250.00",
                            },
                            proposed_action_payload={},
                            status="pending_approval",
                            data_source="simulated",
                        ),
                        Recommendation(
                            id=prod_rec_id,
                            org_id=org_id,
                            analysis_run_id=run_id,
                            resource_id=prod_res_id,
                            action_type="schedule",
                            title="Schedule prod API (must block)",
                            estimated_monthly_savings_usd=Decimal("900.00"),
                            risk_level="high",
                            performance_impact="high",
                            reasoning="Should be blocked by guard",
                            evidence={},
                            proposed_action_payload={},
                            status="pending_approval",
                            data_source="simulated",
                        ),
                        Recommendation(
                            id=reject_rec_id,
                            org_id=org_id,
                            analysis_run_id=run_id,
                            resource_id=None,
                            action_type="archive_storage",
                            title="Archive old report",
                            estimated_monthly_savings_usd=Decimal("50.00"),
                            risk_level="low",
                            performance_impact="minimal",
                            reasoning="Optional archive",
                            evidence={},
                            proposed_action_payload={},
                            status="pending_approval",
                            data_source="simulated",
                        ),
                    ]
                )
    finally:
        await owner_engine.dispose()

    actor = AuthPrincipal(
        session_id=session_id,
        org_id=org_id,
        user_id=user_id,
        email="owner@example.com",
        full_name="Owner",
        role="owner",
        mfa_enabled=True,
        mfa_verified=True,
        csrf_token_hash=hash_token("csrf"),
    )
    return actor, safe_rec_id, prod_rec_id, reject_rec_id


@pytest.mark.asyncio
async def test_approval_execution_preflight_guard_and_cross_tenant_isolation(
    pg_cluster,
):
    org_a, safe_rec, prod_rec, reject_rec = await _seed_org_and_recs(
        pg_cluster, "phase6a"
    )
    org_b, _, _, _ = await _seed_org_and_recs(pg_cluster, "phase6b")

    app_engine = create_async_engine(pg_cluster["app_url"])
    factory = async_sessionmaker(
        bind=app_engine, class_=AsyncSession, expire_on_commit=False
    )

    try:
        # 1. Cross-tenant isolation: Org B cannot approve Org A's recommendation.
        async with factory() as db:
            async with db.begin():
                await db.execute(
                    text("SELECT set_config('app.current_org_id', :org, true)"),
                    {"org": str(org_b.org_id)},
                )
                with pytest.raises(HTTPException) as exc:
                    await approval_service.decide_recommendation(
                        db,
                        actor=org_b,
                        recommendation_id=safe_rec,
                        decision="approved",
                        comment="hijack",
                    )
                assert exc.value.status_code == 404

        # 2. Safe non-prod resource executes in simulation mode & records verified savings separately.
        async with factory() as db:
            async with db.begin():
                await db.execute(
                    text("SELECT set_config('app.current_org_id', :org, true)"),
                    {"org": str(org_a.org_id)},
                )
                res = await approval_service.decide_recommendation(
                    db,
                    actor=org_a,
                    recommendation_id=safe_rec,
                    decision="approved",
                    comment="Safe dev box",
                )
                assert (
                    res["recommendation"]["status"] == "approved"
                    and res["execution"] is None
                )
                res = await approval_service.transition(
                    db,
                    org_a,
                    safe_rec,
                    "execute",
                    approval=res["recommendation"]["decision_id"],
                )
                assert res["recommendation"]["status"] == "executed"
                assert res["recommendation"]["verified_monthly_savings_usd"] == 100.0
                assert res["execution"].status == "verified"
                assert res["execution"].mode == "simulation"
                assert res["execution"].verification_result["new_state"] == "scheduled"

        # 3. Re-deciding an already-executed recommendation fails with 409 Conflict.
        async with factory() as db:
            async with db.begin():
                await db.execute(
                    text("SELECT set_config('app.current_org_id', :org, true)"),
                    {"org": str(org_a.org_id)},
                )
                with pytest.raises(HTTPException) as exc:
                    await approval_service.decide_recommendation(
                        db,
                        actor=org_a,
                        recommendation_id=safe_rec,
                        decision="rejected",
                        comment="too late",
                    )
                assert exc.value.status_code == 409

        # 4. Protected production resource is BLOCKED by deterministic pre-flight guard.
        async with factory() as db:
            async with db.begin():
                await db.execute(
                    text("SELECT set_config('app.current_org_id', :org, true)"),
                    {"org": str(org_a.org_id)},
                )
                res = await approval_service.decide_recommendation(
                    db,
                    actor=org_a,
                    recommendation_id=prod_rec,
                    decision="approved",
                    comment="Try prod stop",
                )
                assert (
                    res["recommendation"]["status"] == "approved"
                    and res["execution"] is None
                )
                res = await approval_service.transition(
                    db,
                    org_a,
                    prod_rec,
                    "execute",
                    approval=res["recommendation"]["decision_id"],
                )
                assert res["recommendation"]["status"] == "blocked"
                assert res["recommendation"]["verified_monthly_savings_usd"] is None
                assert res["execution"].status == "blocked"
                assert any(
                    "production" in r.lower()
                    for r in res["execution"].pre_check_result["reasons"]
                )

        # 5. Rejection records rejected status with zero execution log.
        async with factory() as db:
            async with db.begin():
                await db.execute(
                    text("SELECT set_config('app.current_org_id', :org, true)"),
                    {"org": str(org_a.org_id)},
                )
                res = await approval_service.decide_recommendation(
                    db,
                    actor=org_a,
                    recommendation_id=reject_rec,
                    decision="rejected",
                    comment="Keep for compliance",
                )
                assert res["recommendation"]["status"] == "rejected"
                assert res["execution"] is None

        # 6. Org B sees only its own executions (zero from Org A).
        async with factory() as db:
            async with db.begin():
                await db.execute(
                    text("SELECT set_config('app.current_org_id', :org, true)"),
                    {"org": str(org_b.org_id)},
                )
                execs_b = await approval_service.list_executions(db)
                assert execs_b == []

        # 7. Org A sees 2 execution records (1 verified, 1 blocked).
        async with factory() as db:
            async with db.begin():
                await db.execute(
                    text("SELECT set_config('app.current_org_id', :org, true)"),
                    {"org": str(org_a.org_id)},
                )
                execs_a = await approval_service.list_executions(db)
                assert len(execs_a) == 2
                assert {e.status for e in execs_a} == {"verified", "blocked"}
    finally:
        await app_engine.dispose()
