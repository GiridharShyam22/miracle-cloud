from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import authorize, client_ip, get_current_principal, get_tenant_db
from app.models.entities import Organization, User
from app.schemas.dto import (
    CreateOrgUserRequest,
    OrganizationResponse,
    OrganizationUpdateRequest,
    UpdateUserRoleRequest,
    UserSummaryResponse,
)
from app.services.audit_service import record_audit_event
from app.services.auth_service import DUMMY, deliver, issue, revoke_all
from app.services.authz_service import AuthPrincipal

router = APIRouter(prefix="/org", tags=["Organization"])


@router.get("", response_model=OrganizationResponse)
async def get_organization(
    principal: AuthPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_tenant_db, scope="function"),
) -> OrganizationResponse:
    org = (
        await db.execute(
            select(Organization).where(Organization.id == principal.org_id)
        )
    ).scalar_one_or_none()
    if org is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Organization not found"
        )
    return OrganizationResponse.model_validate(org, from_attributes=True)


@router.patch("", response_model=OrganizationResponse)
async def update_organization(
    payload: OrganizationUpdateRequest,
    request: Request,
    principal: AuthPrincipal = Depends(authorize("settings")),
    db: AsyncSession = Depends(get_tenant_db, scope="function"),
) -> OrganizationResponse:
    org = (
        await db.execute(
            select(Organization).where(Organization.id == principal.org_id)
        )
    ).scalar_one_or_none()
    if org is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Organization not found"
        )

    if payload.name is not None:
        org.name = payload.name
    if payload.monthly_budget_usd is not None:
        org.monthly_budget_usd = payload.monthly_budget_usd

    await record_audit_event(
        db,
        org_id=principal.org_id,
        actor_user_id=principal.user_id,
        event_type="org.updated",
        entity_type="organization",
        entity_id=org.id,
        ip_address=client_ip(request),
        metadata=payload.model_dump(exclude_none=True, mode="json"),
    )
    await db.flush()
    return OrganizationResponse.model_validate(org, from_attributes=True)


@router.get("/users", response_model=list[UserSummaryResponse])
async def list_org_users(
    principal: AuthPrincipal = Depends(authorize("members")),
    db: AsyncSession = Depends(get_tenant_db, scope="function"),
    offset: int = Query(0, ge=0, le=100000),
    limit: int = Query(100, ge=1, le=100),
) -> list[UserSummaryResponse]:
    rows = (
        (
            await db.execute(
                select(User)
                .where(User.org_id == principal.org_id)
                .offset(offset)
                .limit(limit)
                .order_by(User.created_at.asc())
            )
        )
        .scalars()
        .all()
    )
    return [UserSummaryResponse.model_validate(u, from_attributes=True) for u in rows]


@router.post(
    "/users", response_model=UserSummaryResponse, status_code=status.HTTP_201_CREATED
)
async def create_org_user(
    payload: CreateOrgUserRequest,
    request: Request,
    principal: AuthPrincipal = Depends(authorize("members")),
    db: AsyncSession = Depends(get_tenant_db, scope="function"),
) -> UserSummaryResponse:
    user = User(
        org_id=principal.org_id,
        email=payload.email.lower(),
        full_name=payload.full_name,
        password_hash=DUMMY,
        role=payload.role,
    )
    if payload.role == "org_admin" and principal.role != "owner":
        raise HTTPException(403, "Owner required")
    raw = issue(user, "invite")
    db.add(user)
    try:
        await db.flush()
    except IntegrityError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A user with this email already exists",
        ) from exc

    await record_audit_event(
        db,
        org_id=principal.org_id,
        actor_user_id=principal.user_id,
        event_type="user.created",
        entity_type="user",
        entity_id=user.id,
        ip_address=client_ip(request),
        metadata={"email": user.email, "role": user.role},
    )
    deliver(user, raw)
    return UserSummaryResponse.model_validate(user, from_attributes=True)


@router.patch("/users/{user_id}/role", response_model=UserSummaryResponse)
async def update_user_role(
    user_id: UUID,
    payload: UpdateUserRoleRequest,
    request: Request,
    principal: AuthPrincipal = Depends(authorize("members")),
    db: AsyncSession = Depends(get_tenant_db, scope="function"),
) -> UserSummaryResponse:
    user = (
        await db.execute(
            select(User)
            .where(User.org_id == principal.org_id)
            .where(User.id == user_id)
            .with_for_update()
        )
    ).scalar_one_or_none()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="User not found"
        )
    if (
        user.id == principal.user_id
        or user.role == "owner"
        or (principal.role != "owner" and "org_admin" in (user.role, payload.role))
    ):
        raise HTTPException(403, "Role change prohibited")
    await revoke_all(db, user)
    old_role = user.role
    user.role = payload.role
    await record_audit_event(
        db,
        org_id=principal.org_id,
        actor_user_id=principal.user_id,
        event_type="user.role_updated",
        entity_type="user",
        entity_id=user.id,
        ip_address=client_ip(request),
        metadata={"from": old_role, "to": payload.role},
    )
    await db.flush()
    return UserSummaryResponse.model_validate(user, from_attributes=True)


@router.delete("/users/{user_id}", status_code=204)
async def deactivate(
    user_id: UUID,
    principal: AuthPrincipal = Depends(authorize("members")),
    db: AsyncSession = Depends(get_tenant_db, scope="function"),
):
    user = await db.scalar(
        select(User)
        .where(User.org_id == principal.org_id, User.id == user_id)
        .with_for_update()
    )
    if not user:
        raise HTTPException(404, "Unknown member")
    if (
        user.id == principal.user_id
        or user.role == "owner"
        or (user.role == "org_admin" and principal.role != "owner")
    ):
        raise HTTPException(403, "Cannot remove member")
    user.is_active = False
    await revoke_all(db, user)
    await record_audit_event(
        db,
        org_id=principal.org_id,
        actor_user_id=principal.user_id,
        event_type="member.disabled",
        entity_type="user",
        entity_id=user.id,
    )
