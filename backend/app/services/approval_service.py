"""Admin decisions and simulated operations. No cloud or model clients."""

from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select, text, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import (
    AnalysisRun,
    ApprovalDecision,
    CloudAccount,
    ExecutionLog,
    Recommendation,
)
from app.services import cloud_data
from app.services.audit_service import record_audit_event
from app.services.authz_service import AuthPrincipal, require_permission

R = Recommendation
D = ApprovalDecision
E = ExecutionLog


def queue(org: UUID):
    return (
        select(R, D, CloudAccount.name)
        .join(AnalysisRun, R.analysis_run_id == AnalysisRun.id)
        .join(CloudAccount, AnalysisRun.cloud_account_id == CloudAccount.id)
        .outerjoin(D, D.recommendation_id == R.id)
        .where(
            R.org_id == org,
            AnalysisRun.org_id == org,
            *cloud_data.eligible(org),
            R.data_source == "simulated",
            AnalysisRun.data_source == "simulated",
            CloudAccount.encrypted_credentials.is_(None),
            CloudAccount.read_role_arn.is_(None),
            CloudAccount.exec_role_arn.is_(None),
        )
    )


def item(r, d, name):
    return {
        **{
            k: getattr(r, k)
            for k in (
                "id",
                "org_id",
                "resource_id",
                "analysis_run_id",
                "action_type",
                "title",
                "risk_level",
                "performance_impact",
                "reasoning",
                "evidence",
                "status",
                "created_at",
                "data_source",
            )
        },
        "account": name,
        "decision_id": d.id if d else None,
        "decided_at": d.decided_at if d else None,
        "decided_by": d.decided_by_user_id if d else None,
        "comment": d.comment if d else None,
        "estimated_monthly_savings_usd": float(r.estimated_monthly_savings_usd),
        "verified_monthly_savings_usd": float(r.verified_monthly_savings_usd)
        if r.verified_monthly_savings_usd is not None
        else None,
    }


async def list_approvals(db, org, status, limit, offset, run):
    stmt = queue(org)
    if status == "pending_approval":
        stmt = stmt.where(R.status.in_(["advisory", "pending_approval"]))
    elif status:
        stmt = stmt.where(R.status == status)
    if run:
        stmt = stmt.where(R.analysis_run_id == run)
    rows = await db.execute(
        stmt.order_by(R.created_at.desc(), R.id).limit(limit).offset(offset)
    )
    return [item(*row) for row in rows]


async def summary(db, org, account):
    stmt = queue(org)
    if account:
        await cloud_data.account(db, org, account)
        stmt = stmt.where(CloudAccount.id == account)
    rows = stmt.with_only_columns(R.status, R.verified_monthly_savings_usd).subquery()
    groups = await db.execute(
        select(
            rows.c.status, func.count(), func.sum(rows.c.verified_monthly_savings_usd)
        ).group_by(rows.c.status)
    )
    result = {
        "pending": 0,
        "approved": 0,
        "executed": 0,
        "blocked": 0,
        "failed": 0,
        "verified_usd": "0.00",
    }
    for status, count, amount in groups:
        if status in ("advisory", "pending_approval"):
            result["pending"] += count
        elif status in result:
            result[status] = count
        if status == "executed":
            result["verified_usd"] = str(amount or "0.00")
    return result


async def list_executions(db: AsyncSession, limit=100, offset=0):
    return list(
        await db.scalars(
            select(E)
            .where(E.mode == "simulation")
            .order_by(E.executed_at.desc(), E.id)
            .limit(limit)
            .offset(offset)
        )
    )


async def transition(
    db: AsyncSession,
    actor: AuthPrincipal,
    rid: UUID,
    verb: str,
    comment=None,
    approval=None,
    ip=None,
):
    require_permission(actor, "execute" if verb == "execute" else "approve")
    org = actor.org_id
    stmt = queue(org).where(R.id == rid)
    account_id = await db.scalar(stmt.with_only_columns(CloudAccount.id))
    if not account_id:
        raise HTTPException(404, "Recommendation unavailable")
    await cloud_data.account(db, org, account_id, lock=True)
    result = await db.scalar(
        text("SELECT simulation_gate(:actor,:sid,:rid,:verb,:note,:approval)"),
        {
            "actor": actor.user_id,
            "sid": actor.session_id,
            "rid": rid,
            "verb": verb,
            "note": comment,
            "approval": approval,
        },
    )
    if "error" in result:
        code = result["error"]
        raise HTTPException(
            code,
            {
                403: "Active admin MFA required",
                404: "Recommendation unavailable",
                409: "Decision or approval is no longer valid",
            }[code],
        )
    row = (await db.execute(stmt.execution_options(populate_existing=True))).one()
    ex = await db.get(E, UUID(result["execution_id"])) if verb == "execute" else None
    event = ("execution." if ex else "approval.") + result["status"]
    await record_audit_event(
        db,
        org_id=org,
        actor_user_id=actor.user_id,
        entity_type="recommendation",
        entity_id=rid,
        event_type=event,
        ip_address=ip,
        metadata={
            **result,
            "mode": "simulation",
            "role": actor.role,
            "outcome": result["status"],
            "action": row[0].action_type,
            "resource_id": str(row[0].resource_id),
            "verified_usd": str(row[0].verified_monthly_savings_usd)
            if ex and ex.status == "verified"
            else None,
        },
    )
    return {"recommendation": item(*row), "execution": ex}


async def decide_recommendation(
    db, *, actor, recommendation_id, decision, comment, ip_address=None
):
    if decision not in ("approved", "rejected"):
        raise HTTPException(422, "Invalid decision")
    return await transition(
        db, actor, recommendation_id, decision, comment=comment, ip=ip_address
    )
