from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import authorize, get_tenant_db
from app.schemas.dto import StrictModel
from app.services import cloud_data
from app.services.authz_service import AuthPrincipal

router = APIRouter(tags=["Simulated AWS"])
DB = Annotated[AsyncSession, Depends(get_tenant_db, scope="function")]
Reader = Annotated[AuthPrincipal, Depends(authorize("read"))]


class SyncOptions(StrictModel):
    mode: Literal["simulation"] = "simulation"


@router.post("/cloud-accounts/{account_id}/sync")
async def sync_account(
    account_id: UUID,
    db: DB,
    actor: Annotated[AuthPrincipal, Depends(authorize("cloud"))],
    options: SyncOptions = SyncOptions(),
):
    return await cloud_data.sync(db, actor, account_id)


@router.get("/billing/summary")
async def summary(
    db: DB,
    actor: Reader,
    account_id: UUID | None = None,
    days: int = Query(30, ge=1, le=90),
):
    return await cloud_data.billing(db, actor.org_id, account_id, days)


@router.get("/resources")
async def resources(
    db: DB,
    actor: Reader,
    account_id: UUID | None = None,
    service: Literal["EC2", "EBS", "RDS", "S3", "ALB"] | None = None,
    offset: int = Query(0, ge=0, le=100000),
    limit: int = Query(50, ge=1, le=100),
):
    return await cloud_data.inventory(
        db, actor.org_id, account_id, service, offset, limit
    )


@router.get("/resources/{resource_id}/metrics")
async def metrics(
    resource_id: UUID, db: DB, actor: Reader, days: int = Query(30, ge=1, le=30)
):
    return await cloud_data.history(db, actor.org_id, resource_id, days)
