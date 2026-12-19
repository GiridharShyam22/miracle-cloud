"""Endpoints for User Portal integration requests and dedicated Miracle Admin Portal."""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_principal, get_tenant_db
from app.core.config import get_settings
from app.models.entities import Organization, Report, User
from app.schemas.dto import StrictModel
from app.services import portal_store
from app.services.authz_service import AuthPrincipal

router = APIRouter(tags=["Portal"])


class CreatePortalRequest(StrictModel):
    provider: Literal["aws", "azure", "gcp", "oci", "other"] = "aws"
    request_type: Literal["cloud_integration", "report_access", "support"] = (
        "cloud_integration"
    )
    account_ref: str = Field(default="", max_length=160)
    details: str = Field(min_length=5, max_length=2000)


class UpdatePortalRequest(StrictModel):
    status: Literal["approved", "rejected", "reviewed", "pending"]
    admin_note: str = Field(default="", max_length=1000)


async def _org_info(db: AsyncSession, principal: AuthPrincipal) -> tuple[str, str]:
    org = await db.scalar(
        select(Organization).where(Organization.id == principal.org_id)
    )
    return (org.name if org else "", org.slug if org else "")


def _require_portal_admin(org_slug: str, principal: AuthPrincipal) -> None:
    settings = get_settings()
    if org_slug.lower() != settings.admin_org_slug.lower() or (
        principal.email.lower() != settings.admin_email.lower()
        and principal.role not in ("owner", "org_admin")
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin portal access required",
        )


@router.get("/requests")
async def list_my_requests(
    principal: AuthPrincipal = Depends(get_current_principal),
):
    return {"items": portal_store.list_request_records(org_id=str(principal.org_id))}


@router.post("/requests", status_code=status.HTTP_201_CREATED)
async def create_request(
    payload: CreatePortalRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_tenant_db, scope="function"),
):
    org_name, org_slug = await _org_info(db, principal)
    record = portal_store.create_request_record(
        org_id=str(principal.org_id),
        org_name=org_name,
        org_slug=org_slug,
        user_id=str(principal.user_id),
        user_email=principal.email,
        user_name=principal.full_name,
        provider=payload.provider,
        request_type=payload.request_type,
        account_ref=payload.account_ref.strip(),
        details=payload.details.strip(),
    )
    return record


@router.get("/admin/overview")
async def admin_overview(
    principal: AuthPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_tenant_db, scope="function"),
):
    org_name, org_slug = await _org_info(db, principal)
    _require_portal_admin(org_slug, principal)

    # Ensure current org users and reports are reflected in the portal view
    db_users = (
        await db.execute(
            select(User)
            .where(User.org_id == principal.org_id)
            .order_by(User.created_at.desc())
        )
    ).scalars().all()
    for u in db_users:
        portal_store.upsert_user_record(
            user_id=str(u.id),
            org_id=str(u.org_id),
            org_name=org_name,
            org_slug=org_slug,
            email=u.email,
            full_name=u.full_name,
            role=u.role,
            is_active=bool(u.is_active),
            mfa_enabled=bool(u.mfa_enabled),
        )

    db_reports = (
        await db.execute(
            select(Report)
            .where(Report.org_id == principal.org_id)
            .order_by(Report.created_at.desc())
        )
    ).scalars().all()
    user_map = {str(u.id): u for u in db_users}
    for r in db_reports:
        creator = user_map.get(str(r.created_by_user_id)) if r.created_by_user_id else None
        portal_store.record_report_metadata(
            report_id=str(r.id),
            org_id=str(r.org_id),
            org_name=org_name,
            org_slug=org_slug,
            created_by_email=creator.email if creator else principal.email,
            created_by_name=creator.full_name if creator else principal.full_name,
            title=r.title,
            data_source=r.data_source,
            created_at=r.created_at.isoformat(),
        )

    return {
        "organization": {"name": org_name, "slug": org_slug},
        "users": portal_store.list_user_records(),
        "reports": portal_store.list_report_records(),
        "requests": portal_store.list_request_records(),
    }


@router.patch("/admin/requests/{request_id}")
async def update_request(
    request_id: str,
    payload: UpdatePortalRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_tenant_db, scope="function"),
):
    _, org_slug = await _org_info(db, principal)
    _require_portal_admin(org_slug, principal)
    updated = portal_store.update_request_status(
        request_id, payload.status, payload.admin_note.strip()
    )
    if updated is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Request not found"
        )
    return updated
