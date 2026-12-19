from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import authorize, client_ip, get_current_principal, get_tenant_db
from app.models.entities import CloudAccount, Organization
from app.schemas.dto import CloudAccountCreateRequest, CloudAccountResponse
from app.services.audit_service import record_audit_event
from app.services.authz_service import AuthPrincipal

router = APIRouter(prefix="/cloud-accounts", tags=["Cloud Accounts"])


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
                    CloudAccount.mode == "simulation",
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
