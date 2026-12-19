"""Reauthorize on both sides of computation. No database transaction spans inference."""

from collections import defaultdict
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.analytics import Snapshot
from app.agents.workflow import analyze
from app.core.config import get_settings
from app.core.rate_limit import rate_limiter
from app.models.entities import (
    AgentRunLog,
    AnalysisRun,
    BillingRecord,
    CloudAccount,
    MonitoringMetric,
    Organization,
    Recommendation,
    Resource,
)
from app.services import cloud_data
from app.services.audit_service import record_audit_event
from app.services.authz_service import AuthPrincipal
from app.services.groq_service import groq_service
from app.services.job_scope import analysis_scope


async def version(db: AsyncSession, org: UUID, key: UUID):
    acc = await cloud_data.account(db, org, key, lock=True)
    if not acc.last_synced_at:
        raise HTTPException(409, "Sync the account before analyzing it.")
    if acc.mode == "simulation" and acc.last_synced_at.date() != datetime.now(UTC).date():
        raise HTTPException(409, "Sync the simulation today before analyzing it.")
    budget = await db.scalar(
        select(Organization.monthly_budget_usd)
        .where(Organization.id == org)
        .with_for_update()
    )
    count = await db.scalar(
        select(func.count()).select_from(CloudAccount).where(*cloud_data.eligible(org))
    )
    inventory_version = await db.scalar(
        select(func.max(Resource.updated_at)).where(
            Resource.org_id == org, Resource.cloud_account_id == key
        )
    )
    source = "aws_live" if acc.mode == "live" else "simulated"
    return acc.last_synced_at, budget, count, inventory_version, source


async def load(db: AsyncSession, org: UUID, key: UUID, stamp: tuple) -> Snapshot:
    synced, budget, count, _, source = stamp
    end = synced.date() - timedelta(days=1)
    bills = (
        await db.execute(
            select(
                BillingRecord.usage_date,
                BillingRecord.service_name,
                BillingRecord.cost_usd,
            )
            .where(
                BillingRecord.org_id == org,
                BillingRecord.cloud_account_id == key,
                BillingRecord.data_source == source,
                BillingRecord.usage_date.between(end - timedelta(days=89), end),
            )
            .order_by(BillingRecord.usage_date, BillingRecord.service_name)
        )
    ).all()
    if source == "simulated":
        coverage = defaultdict(set)
        for day, name, cost in bills:
            coverage[day].add(name)
        if len(coverage) != 90 or any(
            names != {"EC2", "EBS", "RDS", "S3", "ALB"} for names in coverage.values()
        ):
            raise HTTPException(409, "Incomplete simulation billing. Sync again.")
    rows = (
        await db.scalars(
            select(Resource)
            .where(
                Resource.org_id == org,
                Resource.cloud_account_id == key,
                Resource.data_source == source,
            )
            .order_by(Resource.id)
        )
    ).all()
    if source == "simulated" and not rows:
        raise HTTPException(409, "No simulated resources. Sync again.")
    if source == "aws_live" and not rows and not bills:
        raise HTTPException(
            409,
            "No live AWS billing or resources were found in the synced region yet. Confirm Cost Explorer is enabled and resources exist in the selected region.",
        )
    samples = defaultdict(list)
    if rows:
        M = MonitoringMetric
        points = await db.execute(
            select(
                M.resource_id, M.cpu_pct, M.memory_pct, M.network_mb, M.storage_gb, M.iops
            )
            .where(
                M.org_id == org,
                M.resource_id.in_([r.id for r in rows]),
                M.data_source == source,
                M.observed_on.between(end - timedelta(days=29), end),
            )
            .order_by(M.observed_on)
        )
        for point in points.mappings():
            samples[point["resource_id"]].append(dict(point))
    # For live AWS, distribute service-level Cost Explorer spend across matching resources
    # when per-resource monthly_cost_usd is not populated (0.00).
    live_service_cost: dict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))
    live_service_count: dict[str, int] = defaultdict(int)
    if source == "aws_live":
        cutoff_30 = end - timedelta(days=29)
        for day, svc_name, cost in bills:
            if day >= cutoff_30 and cost and cost > 0:
                live_service_cost[svc_name] += Decimal(str(cost))
        for r in rows:
            live_service_count[r.resource_type] += 1

    # Modest fallback on-demand monthly USD estimates (used only if Cost Explorer has $0 yet)
    _FALLBACK_COST = {
        "EC2": Decimal("30.00"),
        "EBS": Decimal("10.00"),
        "RDS": Decimal("65.00"),
        "S3": Decimal("5.00"),
        "ALB": Decimal("22.00"),
    }

    resources = []
    for r in rows:
        env = r.tags.get("Environment") or ("live" if source == "aws_live" else None)
        explicit_protect = any(
            str(k).lower()
            in (
                "critical",
                "criticality",
                "protected",
                "dr",
                "donotstop",
                "production",
                "backup",
            )
            for k in r.tags
        )
        protected = (
            explicit_protect
            if source == "aws_live"
            else (env not in ("staging", "development") or explicit_protect)
        )
        res_cost = r.monthly_cost_usd
        cost_basis = "reported"
        if source == "aws_live" and (res_cost is None or res_cost <= 0):
            svc_total = live_service_cost.get(r.resource_type, Decimal("0.00"))
            svc_n = live_service_count.get(r.resource_type, 1)
            if svc_total > 0:
                res_cost = (svc_total / Decimal(svc_n)).quantize(Decimal("0.01"))
                cost_basis = "cost_explorer_allocated"
            else:
                if r.resource_type == "EBS" and r.utilization_summary.get("storage_gb"):
                    gb = Decimal(str(r.utilization_summary["storage_gb"]))
                    res_cost = (gb * Decimal("0.08")).quantize(Decimal("0.01"))
                else:
                    res_cost = _FALLBACK_COST.get(r.resource_type, Decimal("15.00"))
                cost_basis = "estimated_baseline"
        resources.append(
            {
                "id": str(r.id),
                "external_id": r.external_id,
                "service": r.resource_type,
                "model": r.instance_type,
                "state": r.state,
                "cost": res_cost,
                "cost_basis": cost_basis,
                "live": source == "aws_live",
                "environment": env if not protected else "protected",
                "protected": protected,
                "samples": samples[r.id],
            }
        )
    return Snapshot(
        end=end,
        budget=budget,
        account_count=count,
        bills=[tuple(x) for x in bills],
        resources=resources,
    )


def summarize(result):
    plan = result["plan"]
    return {
        "version": 1,
        "through": str(result["snapshot"]["end"]),
        "billing": result["billing"],
        "monitoring": {
            k: v for k, v in result["monitoring"].items() if k != "findings"
        },
        "forecast": result["forecast"],
        "brief": result["narrative"],
        "estimated_monthly_usd": plan["estimated_monthly_usd"],
        "conflicts": plan["conflicts"],
        "opportunities": len(plan["items"]),
        "execution_enabled": False,
    }


async def run(actor: AuthPrincipal, key: UUID, requested: bool) -> UUID:
    org = actor.org_id
    run_id = uuid4()
    started = datetime.now(UTC)
    enabled = (
        requested and get_settings().groq_enable_agents and groq_service.is_configured
    )
    async with analysis_scope(actor) as db:
        stamp = await version(db, org, key)
        if not (await rate_limiter.allow(f"analysis:{org}", 6))[0]:
            raise HTTPException(429, "Analysis limit reached. Try again in a minute.")
        snapshot = await load(db, org, key, stamp)
        await record_audit_event(
            db,
            org_id=org,
            actor_user_id=actor.user_id,
            event_type="analysis.started",
            entity_type="analysis_run",
            entity_id=run_id,
            metadata={
                "account": str(key),
                "groq_requested": requested,
                "groq_enabled": enabled,
            },
        )
    result = await analyze(snapshot, enabled)
    summary = summarize(result)
    source = stamp[4]
    async with analysis_scope(actor) as db:
        if await version(db, org, key) != stamp:
            raise HTTPException(409, "Inputs changed. Run analysis again.")
        db.add(
            AnalysisRun(
                id=run_id,
                org_id=org,
                cloud_account_id=key,
                triggered_by_user_id=actor.user_id,
                started_at=started,
                completed_at=datetime.now(UTC),
                status="completed",
                data_source=source,
                unified_summary=summary,
            )
        )
        await db.flush()
        outputs = {
            "billing": summary["billing"],
            "monitoring": summary["monitoring"],
            "forecast": summary["forecast"],
            "optimization": {"options": len(result["optimization"])},
            "plan": summary["brief"],
        }
        for name, output in outputs.items():
            db.add(
                AgentRunLog(
                    org_id=org,
                    analysis_run_id=run_id,
                    agent_name="coordinator" if name == "plan" else name,
                    status="completed",
                    llm_mode=summary["brief"]["source"] if name == "plan" else "python",
                    input_summary={"through": summary["through"]},
                    output_payload=output,
                    latency_ms=result[name + "_ms"],
                )
            )
        for rank, item in enumerate(result["plan"]["items"], 1):
            db.add(
                Recommendation(
                    org_id=org,
                    analysis_run_id=run_id,
                    resource_id=UUID(item["resource_id"]),
                    action_type=item["action"],
                    title=item["title"],
                    estimated_monthly_savings_usd=Decimal(item["estimate"]),
                    risk_level=item["risk"],
                    performance_impact=item["impact"],
                    reasoning=item["reason"],
                    evidence={
                        **item["evidence"],
                        "rank": rank,
                        "baseline": item["cost"],
                        "rate": item["rate"],
                        "resource": item["external_id"],
                    },
                    proposed_action_payload={},
                    status="advisory",
                    data_source=source,
                )
            )
        await record_audit_event(
            db,
            org_id=org,
            actor_user_id=actor.user_id,
            event_type="analysis.completed",
            entity_type="analysis_run",
            entity_id=run_id,
            metadata={
                "source": summary["brief"]["source"],
                "count": summary["opportunities"],
            },
        )
    return run_id


def history_query(org: UUID):
    return (
        select(AnalysisRun)
        .join(CloudAccount)
        .where(
            *cloud_data.eligible(org),
            AnalysisRun.org_id == org,
            AnalysisRun.status == "completed",
            AnalysisRun.data_source.in_(("simulated", "aws_live")),
            AnalysisRun.unified_summary["version"].as_integer() == 1,
        )
    )


async def get_run(db: AsyncSession, org: UUID, key: UUID) -> AnalysisRun:
    row = await db.scalar(history_query(org).where(AnalysisRun.id == key))
    if row is None:
        raise HTTPException(404, "Analysis unavailable")
    return row


def header(row: AnalysisRun):
    return {
        "id": row.id,
        "account_id": row.cloud_account_id,
        "started_at": row.started_at,
        "completed_at": row.completed_at,
        "data_source": row.data_source,
        "status": row.status,
        "opportunities": row.unified_summary["opportunities"],
        "estimated_monthly_usd": row.unified_summary["estimated_monthly_usd"],
    }


async def steps(db: AsyncSession, org: UUID, key: UUID):
    await get_run(db, org, key)
    rows = await db.scalars(
        select(AgentRunLog)
        .where(AgentRunLog.org_id == org, AgentRunLog.analysis_run_id == key)
        .order_by(AgentRunLog.created_at)
        .limit(5)
    )
    return [
        {
            "agent": r.agent_name,
            "mode": r.llm_mode,
            "status": r.status,
            "latency_ms": r.latency_ms,
            "output": r.output_payload,
        }
        for r in rows
    ]


async def recommendations(
    db: AsyncSession, org: UUID, key: UUID, limit: int, offset: int
):
    await get_run(db, org, key)
    rows = await db.scalars(
        select(Recommendation)
        .where(
            Recommendation.org_id == org,
            Recommendation.analysis_run_id == key,
            Recommendation.data_source.in_(("simulated", "aws_live")),
        )
        .order_by(Recommendation.evidence["rank"].as_integer())
        .offset(offset)
        .limit(limit)
    )
    return [
        {
            "id": r.id,
            "resource_id": r.resource_id,
            "title": r.title,
            "action": r.action_type,
            "estimate": str(r.estimated_monthly_savings_usd),
            "evidence": r.evidence,
            "risk": r.risk_level,
            "impact": r.performance_impact,
            "reason": r.reasoning,
            "status": r.status,
            "data_source": r.data_source,
        }
        for r in rows
    ]
