from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import case, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.cloud.live_aws import LiveAWS
from app.cloud.simulation import SimulatedAWS, SnapshotProvider
from app.core.config import get_settings
from app.models.entities import BillingRecord as Bill
from app.models.entities import CloudAccount as Account
from app.models.entities import MonitoringMetric as Metric
from app.models.entities import Resource
from app.services.audit_service import record_audit_event
from app.services.authz_service import AuthPrincipal, require_permission

provider: SnapshotProvider = SimulatedAWS()
VISIBLE_SOURCES = ("simulated", "aws_live")


def eligible(org: UUID):
    return (
        Account.org_id == org,
        Account.mode.in_(("simulation", "live")),
        Account.provider == "aws",
    )


async def account(
    db: AsyncSession, org: UUID, key: UUID, *, lock: bool = False
) -> Account:
    stmt = select(Account).where(*eligible(org), Account.id == key)
    row = await db.scalar(stmt.with_for_update() if lock else stmt)
    if row is None:
        raise HTTPException(404, "Account unavailable")
    return row


async def sync(db: AsyncSession, actor: AuthPrincipal, key: UUID) -> dict:
    require_permission(actor, "cloud")
    org = actor.org_id
    acc = await account(db, org, key, lock=True)
    now = datetime.now(timezone.utc)
    end = now.date() - timedelta(days=1)

    if acc.mode == "live":
        if not acc.read_role_arn or not acc.external_id:
            raise HTTPException(
                409, "Live AWS account requires both read_role_arn and external_id"
            )
        min_hours = get_settings().aws_cost_explorer_min_interval_hours
        if acc.last_synced_at and (now - acc.last_synced_at) < timedelta(hours=min_hours):
            raise HTTPException(
                429,
                f"Live AWS Cost Explorer sync is rate-limited to once every {min_hours} hours to avoid AWS API fees.",
            )
        live = LiveAWS(acc.read_role_arn, acc.external_id, region=acc.aws_region)
        try:
            data = await run_in_threadpool(live.snapshot, acc.account_ref, end)
        except RuntimeError as exc:
            raise HTTPException(502, str(exc)) from exc
        data_source = "aws_live"
        event_type = "cloud_account.live_sync"
    else:
        if any([acc.encrypted_credentials, acc.read_role_arn, acc.exec_role_arn]):
            raise HTTPException(409, "Use a credential-free simulation account")
        data = await run_in_threadpool(provider.snapshot, acc.account_ref, end)
        data_source = "simulated"
        event_type = "cloud_account.simulated_sync"

    scope = dict(org_id=org, cloud_account_id=key, data_source=data_source)
    ids: dict[str, UUID] = {}
    if data.resources:
        statement = insert(Resource).values(
            [dict(**scope, **row, updated_at=now) for row in data.resources]
        )
        upsert = statement.on_conflict_do_update(
            index_elements=["org_id", "cloud_account_id", "external_id", "data_source"],
            set_={
                "utilization_summary": statement.excluded.utilization_summary,
                "updated_at": statement.excluded.updated_at,
                "monthly_cost_usd": case(
                    (
                        Resource.state.in_(["scheduled", "resized", "archived"]),
                        Resource.monthly_cost_usd,
                    ),
                    else_=statement.excluded.monthly_cost_usd,
                ),
            },
        )
        ids = dict(
            (await db.execute(upsert.returning(Resource.external_id, Resource.id))).all()
        )
    if data.billing:
        await db.execute(
            insert(Bill)
            .values([dict(**scope, **row) for row in data.billing])
            .on_conflict_do_nothing(
                index_elements=[
                    "org_id",
                    "cloud_account_id",
                    "usage_date",
                    "service_name",
                    "data_source",
                ]
            )
        )
    for start in range(0, len(data.metrics), 500):
        rows = []
        for sample in data.metrics[start : start + 500]:
            values = sample.copy()
            ext_id = values.pop("external_id")
            resource_id = ids.get(ext_id)
            if resource_id is None:
                continue
            rows.append(
                dict(
                    org_id=org,
                    resource_id=resource_id,
                    data_source=data_source,
                    **values,
                )
            )
        if rows:
            await db.execute(
                insert(Metric)
                .values(rows)
                .on_conflict_do_nothing(
                    index_elements=["org_id", "resource_id", "observed_on"]
                )
            )
    acc.last_synced_at = now
    summary = dict(
        data_source=data_source,
        version=1,
        through=end.isoformat(),
        resources=len(ids),
        billing_records=len(data.billing),
        samples=len(data.metrics),
    )
    await record_audit_event(
        db,
        org_id=org,
        actor_user_id=actor.user_id,
        event_type=event_type,
        entity_type="cloud_account",
        entity_id=key,
        metadata=summary,
    )
    return summary


async def visible_accounts(db: AsyncSession, org: UUID, key: UUID | None):
    stmt = select(Account.id).where(*eligible(org), Account.last_synced_at.is_not(None))
    if key is not None:
        await account(db, org, key)
        stmt = stmt.where(Account.id == key)
    return stmt


async def billing(db: AsyncSession, org: UUID, key: UUID | None, days: int) -> dict:
    accounts = await visible_accounts(db, org, key)
    today = datetime.now(timezone.utc).date()
    start = today - timedelta(days=days)
    month_start = today.replace(day=1)
    rows = await db.execute(
        select(Bill.usage_date, Bill.service_name, func.sum(Bill.cost_usd))
        .where(
            Bill.org_id == org,
            Bill.cloud_account_id.in_(accounts),
            Bill.data_source.in_(VISIBLE_SOURCES),
            Bill.usage_date >= min(start, month_start),
            Bill.usage_date < today,
        )
        .group_by(Bill.usage_date, Bill.service_name)
        .order_by(Bill.usage_date, Bill.service_name)
    )
    services: dict[str, Decimal] = defaultdict(Decimal)
    daily: dict[date, Decimal] = defaultdict(Decimal)
    mtd = Decimal(0)
    for day, name, cost in rows:
        if day >= month_start:
            mtd += cost
        if day >= start:
            daily[day] += cost
            services[name] += cost
    count = await db.scalar(
        select(func.count())
        .select_from(Resource)
        .where(
            Resource.org_id == org,
            Resource.cloud_account_id.in_(accounts),
            Resource.data_source.in_(VISIBLE_SOURCES),
        )
    )
    return dict(
        data_source="simulated",
        currency="USD",
        days=days,
        total_usd=str(sum(daily.values(), Decimal(0))),
        month_to_date_usd=str(mtd),
        resources=count,
        daily=[{"date": d, "cost_usd": str(cost)} for d, cost in daily.items()],
        services=[
            {"service": name, "cost_usd": str(cost)}
            for name, cost in sorted(services.items(), key=lambda item: -item[1])
        ],
    )


async def inventory(
    db: AsyncSession,
    org: UUID,
    key: UUID | None,
    service: str | None,
    offset: int,
    limit: int,
) -> dict:
    accounts = await visible_accounts(db, org, key)
    stmt = select(Resource).where(
        Resource.org_id == org,
        Resource.cloud_account_id.in_(accounts),
        Resource.data_source.in_(VISIBLE_SOURCES),
    )
    if service:
        stmt = stmt.where(Resource.resource_type == service)
    rows = (
        await db.scalars(
            stmt.order_by(Resource.resource_type, Resource.id)
            .offset(offset)
            .limit(limit + 1)
        )
    ).all()
    return dict(
        data_source="simulated",
        has_more=len(rows) > limit,
        items=[
            dict(
                id=r.id,
                account_id=r.cloud_account_id,
                external_id=r.external_id,
                service=r.resource_type,
                model=r.instance_type,
                region=r.region,
                state=r.state,
                tags=r.tags,
                cost_usd=str(r.monthly_cost_usd),
                latest=r.utilization_summary,
                updated_at=r.updated_at,
            )
            for r in rows[:limit]
        ],
    )


async def history(db: AsyncSession, org: UUID, resource: UUID, days: int) -> dict:
    accounts = await visible_accounts(db, org, None)
    target = await db.scalar(
        select(Resource).where(
            Resource.org_id == org,
            Resource.id == resource,
            Resource.cloud_account_id.in_(accounts),
            Resource.data_source.in_(VISIBLE_SOURCES),
        )
    )
    if target is None:
        raise HTTPException(404, "Resource unavailable")
    rows = await db.execute(
        select(
            Metric.observed_on,
            Metric.cpu_pct,
            Metric.memory_pct,
            Metric.network_mb,
            Metric.storage_gb,
            Metric.iops,
        )
        .where(
            Metric.org_id == org,
            Metric.resource_id == resource,
            Metric.data_source.in_(VISIBLE_SOURCES),
        )
        .order_by(Metric.observed_on.desc())
        .limit(days)
    )
    return dict(
        data_source="simulated",
        resource_id=resource,
        items=list(reversed([dict(r) for r in rows.mappings()])),
    )
