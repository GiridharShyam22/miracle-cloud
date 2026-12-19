from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.api.deps import authorize, client_ip, get_current_principal, get_tenant_db
from app.cloud.live_aws import (
    LiveAWS,
    build_read_only_policy,
    build_trust_policy,
    generate_external_id,
    is_live_aws_configured,
    validate_aws_role_inputs,
)
from app.core.config import get_settings
from app.models.entities import CloudAccount, Organization
from app.schemas.dto import CloudAccountCreateRequest, CloudAccountResponse, StrictModel
from app.services.audit_service import record_audit_event
from app.services.authz_service import AuthPrincipal

router = APIRouter(prefix="/cloud-accounts", tags=["Cloud Accounts"])


class LiveAwsConnectRequest(StrictModel):
    name: str = Field(min_length=2, max_length=160)
    account_id: str = Field(min_length=12, max_length=12)
    read_role_arn: str = Field(min_length=20, max_length=255)
    external_id: str = Field(min_length=16, max_length=128)
    region: str = Field(default="us-east-1", min_length=4, max_length=32)


def _to_response(acc: CloudAccount) -> CloudAccountResponse:
    return CloudAccountResponse(
        id=acc.id,
        last_synced_at=acc.last_synced_at,
        org_id=acc.org_id,
        provider=acc.provider,
        name=acc.name,
        account_ref=acc.account_ref,
        mode=acc.mode,
        has_credentials=bool(acc.encrypted_credentials),
        read_role_arn=acc.read_role_arn,
        exec_role_arn=acc.exec_role_arn,
        created_at=acc.created_at,
    )


@router.get("", response_model=list[CloudAccountResponse])
async def list_cloud_accounts(
    principal: AuthPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_tenant_db, scope="function"),
    offset: int = Query(0, ge=0, le=100000),
    limit: int = Query(100, ge=1, le=100),
) -> list[CloudAccountResponse]:
    rows = (
        (
            await db.execute(
                select(CloudAccount)
                .where(
                    CloudAccount.org_id == principal.org_id,
                    CloudAccount.mode.in_(("simulation", "live")),
                    CloudAccount.provider == "aws",
                )
                .offset(offset)
                .limit(limit)
                .order_by(CloudAccount.created_at.desc())
            )
        )
        .scalars()
        .all()
    )
    return [_to_response(a) for a in rows]


@router.get("/{account_id}", response_model=CloudAccountResponse)
async def get_cloud_account(
    account_id: UUID,
    principal: AuthPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_tenant_db, scope="function"),
) -> CloudAccountResponse:
    acc = (
        await db.execute(
            select(CloudAccount)
            .where(
                CloudAccount.org_id == principal.org_id,
                CloudAccount.mode == "simulation",
                CloudAccount.provider == "aws",
            )
            .where(CloudAccount.id == account_id)
        )
    ).scalar_one_or_none()
    if acc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Cloud account not found"
        )
    return _to_response(acc)


@router.post(
    "", response_model=CloudAccountResponse, status_code=status.HTTP_201_CREATED
)
async def create_cloud_account(
    payload: CloudAccountCreateRequest,
    request: Request,
    principal: AuthPrincipal = Depends(authorize("cloud")),
    db: AsyncSession = Depends(get_tenant_db, scope="function"),
) -> CloudAccountResponse:
    # Serialize registration per organization so retrying a reference cannot double spend.
    await db.scalar(
        select(Organization.id)
        .where(Organization.id == principal.org_id)
        .with_for_update()
    )
    reference = payload.account_ref.strip()
    if len(reference) < 3 or len(payload.name.strip()) < 2:
        raise HTTPException(422, "Invalid account label or reference")
    existing = await db.scalar(
        select(CloudAccount.id).where(
            CloudAccount.org_id == principal.org_id,
            CloudAccount.account_ref == reference,
            CloudAccount.mode == "simulation",
            CloudAccount.provider == "aws",
        )
    )
    if existing:
        raise HTTPException(409, "Simulation reference already exists")
    acc = CloudAccount(
        org_id=principal.org_id,
        provider=payload.provider,
        name=payload.name,
        account_ref=reference,
        mode=payload.mode,
    )
    db.add(acc)
    await db.flush()
    await record_audit_event(
        db,
        org_id=principal.org_id,
        actor_user_id=principal.user_id,
        event_type="cloud_account.created",
        entity_type="cloud_account",
        entity_id=acc.id,
        ip_address=client_ip(request),
        metadata={
            "provider": acc.provider,
            "mode": acc.mode,
            "has_credentials": False,
        },
    )
    return _to_response(acc)


@router.post("/aws/live/prepare")
async def prepare_live_aws(
    principal: AuthPrincipal = Depends(authorize("cloud")),
):
    settings = get_settings()
    external_id = generate_external_id()
    nimbus_id = settings.nimbus_aws_account_id.strip()
    return {
        "configured": is_live_aws_configured(),
        "nimbus_aws_account_id": nimbus_id,
        "external_id": external_id,
        "region": settings.nimbus_aws_region or "us-east-1",
        "cost_explorer_min_interval_hours": settings.aws_cost_explorer_min_interval_hours,
        "read_only_policy": build_read_only_policy(),
        "trust_policy": build_trust_policy(nimbus_id, external_id),
    }


@router.post(
    "/aws/live",
    response_model=CloudAccountResponse,
    status_code=status.HTTP_201_CREATED,
)
async def connect_live_aws(
    payload: LiveAwsConnectRequest,
    request: Request,
    principal: AuthPrincipal = Depends(authorize("cloud")),
    db: AsyncSession = Depends(get_tenant_db, scope="function"),
) -> CloudAccountResponse:
    try:
        account_id, role_arn, external_id = validate_aws_role_inputs(
            payload.account_id, payload.read_role_arn, payload.external_id
        )
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc

    if not is_live_aws_configured():
        raise HTTPException(
            503,
            "Live AWS connector is not yet configured on the server. "
            "Set NIMBUS_AWS_ACCOUNT_ID, NIMBUS_AWS_ACCESS_KEY_ID, and NIMBUS_AWS_SECRET_ACCESS_KEY.",
        )

    await db.scalar(
        select(Organization.id)
        .where(Organization.id == principal.org_id)
        .with_for_update()
    )
    existing = await db.scalar(
        select(CloudAccount.id).where(
            CloudAccount.org_id == principal.org_id,
            CloudAccount.account_ref == account_id,
            CloudAccount.mode == "live",
            CloudAccount.provider == "aws",
        )
    )
    if existing:
        raise HTTPException(409, "This live AWS account is already connected.")

    # Verify read-only STS AssumeRole succeeds before saving
    live = LiveAWS(role_arn=role_arn, external_id=external_id, region=payload.region)
    try:
        identity = await run_in_threadpool(live.verify)
    except RuntimeError as exc:
        raise HTTPException(400, f"Could not assume AWS role: {exc}") from exc

    if identity.get("account") and identity["account"] != account_id:
        raise HTTPException(
            400, "Assumed role identity did not match the provided AWS Account ID."
        )

    acc = CloudAccount(
        org_id=principal.org_id,
        provider="aws",
        name=payload.name.strip(),
        account_ref=account_id,
        mode="live",
        read_role_arn=role_arn,
        external_id=external_id,
        aws_region=payload.region.strip(),
    )
    db.add(acc)
    await db.flush()
    await record_audit_event(
        db,
        org_id=principal.org_id,
        actor_user_id=principal.user_id,
        event_type="cloud_account.live_connected",
        entity_type="cloud_account",
        entity_id=acc.id,
        ip_address=client_ip(request),
        metadata={
            "provider": "aws",
            "mode": "live",
            "account_ref": account_id,
            "has_credentials": False,
        },
    )
    return _to_response(acc)


@router.delete("/{account_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_cloud_account(
    account_id: UUID,
    request: Request,
    principal: AuthPrincipal = Depends(authorize("cloud")),
    db: AsyncSession = Depends(get_tenant_db, scope="function"),
) -> None:
    acc = (
        await db.execute(
            select(CloudAccount)
            .where(
                CloudAccount.org_id == principal.org_id,
                CloudAccount.mode.in_(("simulation", "live")),
                CloudAccount.provider == "aws",
            )
            .where(CloudAccount.id == account_id)
        )
    ).scalar_one_or_none()
    if acc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Cloud account not found"
        )
    await db.delete(acc)
    await record_audit_event(
        db,
        org_id=principal.org_id,
        actor_user_id=principal.user_id,
        event_type="cloud_account.deleted",
        entity_type="cloud_account",
        entity_id=account_id,
        ip_address=client_ip(request),
    )
