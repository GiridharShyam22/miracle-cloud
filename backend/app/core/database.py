from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import get_settings

_engine: AsyncEngine | None = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


def get_app_engine() -> AsyncEngine:
    global _engine, _session_factory
    if _engine is None:
        settings = get_settings()
        _engine = create_async_engine(
            settings.database_app_url,
            pool_pre_ping=True,
            hide_parameters=True,
            pool_size=10,
            max_overflow=20,
            future=True,
        )
        from sqlalchemy import event

        @event.listens_for(_engine.sync_engine, "checkout")
        def check_role(connection, record, proxy):
            cursor = connection.cursor()
            try:
                cursor.execute("""SELECT current_user = 'nimbusiq_app' AND NOT
                  (rolsuper OR rolbypassrls OR rolcreaterole OR rolcreatedb OR
                   has_schema_privilege('public','CREATE') OR
                   EXISTS(SELECT FROM pg_auth_members WHERE member=pg_roles.oid) OR
                   EXISTS(SELECT FROM pg_class WHERE relowner=pg_roles.oid AND relnamespace='public'::regnamespace))
                  FROM pg_roles WHERE rolname=current_user""")
                if cursor.fetchone() != (True,):
                    raise RuntimeError("Unsafe database role")
            finally:
                cursor.close()
                connection.rollback()

        _session_factory = async_sessionmaker(
            bind=_engine,
            class_=AsyncSession,
            expire_on_commit=False,
            autoflush=False,
        )
    return _engine


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    if _session_factory is None:
        get_app_engine()
    if _session_factory is None:
        raise RuntimeError("Session initialization failed")
    return _session_factory


async def dispose_engine() -> None:
    global _engine, _session_factory
    if _engine is not None:
        await _engine.dispose()
        _engine = None
        _session_factory = None


@asynccontextmanager
async def tenant_session(org_id: UUID) -> AsyncGenerator[AsyncSession, None]:
    """Open a DB transaction strictly scoped to one verified tenant via Postgres RLS.

    Uses `set_config(..., is_local=true)` so Postgres automatically clears
    `app.current_org_id` when the transaction ends (commit or rollback),
    preventing tenant context leaks across pooled connections.
    """
    factory = get_session_factory()
    async with factory() as session:
        async with session.begin():
            await session.execute(
                text("SELECT set_config('app.current_org_id', :org_id, true)"),
                {"org_id": str(org_id)},
            )
            yield session


@asynccontextmanager
async def auth_lookup_session() -> AsyncGenerator[AsyncSession, None]:
    """Open a transaction WITHOUT tenant context (RLS fails closed on tenant tables).

    Used ONLY by narrow SECURITY DEFINER PostgreSQL functions during login/session lookup
    or organization registration.
    """
    factory = get_session_factory()
    async with factory() as session:
        async with session.begin():
            await session.execute(
                text("SELECT set_config('app.current_org_id', '', true)")
            )
            yield session
