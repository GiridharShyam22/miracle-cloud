from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import AuditLog


async def record_audit_event(
    session: AsyncSession,
    *,
    org_id: UUID,
    actor_user_id: UUID | None,
    event_type: str,
    entity_type: str | None = None,
    entity_id: UUID | None = None,
    ip_address: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> AuditLog:
    entry = AuditLog(
        org_id=org_id,
        actor_user_id=actor_user_id,
        event_type=event_type,
        entity_type=entity_type,
        entity_id=entity_id,
        ip_address=ip_address,
        event_metadata={
            "role": session.info.get("role"),
            "outcome": "success",
            **(metadata or {}),
        },
    )
    session.add(entry)
    await session.flush()
    return entry
