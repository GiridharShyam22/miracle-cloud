from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import authorize, get_tenant_db
from app.models.entities import AuditLog
from app.schemas.dto import AuditLogResponse
from app.services.authz_service import AuthPrincipal

router = APIRouter(prefix="/audit-logs", tags=["Audit Logs"])


@router.get("", response_model=list[AuditLogResponse])
async def list_audit_logs(
    offset: int = Query(0, ge=0, le=100000),
    limit: int = Query(default=100, ge=1, le=100),
    principal: AuthPrincipal = Depends(authorize("audit")),
    db: AsyncSession = Depends(get_tenant_db, scope="function"),
) -> list[AuditLogResponse]:
    rows = (
        (
            await db.execute(
                select(AuditLog)
                .where(AuditLog.org_id == principal.org_id)
                .order_by(AuditLog.created_at.desc())
                .offset(offset)
                .limit(limit)
            )
        )
        .scalars()
        .all()
    )
    return [
        AuditLogResponse(
            id=row.id,
            org_id=row.org_id,
            actor_user_id=row.actor_user_id,
            event_type=row.event_type,
            entity_type=row.entity_type,
            entity_id=row.entity_id,
            ip_address=row.ip_address,
            metadata=row.event_metadata,
            created_at=row.created_at,
        )
        for row in rows
    ]
