"""In-process task boundary. Never reconstruct a principal from task payloads."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import tenant_session
from app.services.auth_service import recheck
from app.services.authz_service import AuthPrincipal, require_permission


@asynccontextmanager
async def analysis_scope(actor: AuthPrincipal) -> AsyncIterator[AsyncSession]:
    """Keep scope short. Return only the authorized snapshot to the analysis task."""
    async with tenant_session(actor.org_id) as db:
        await recheck(db, actor)
        require_permission(actor, "analyze")
        yield db
