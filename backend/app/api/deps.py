from collections.abc import AsyncGenerator
from uuid import UUID

from fastapi import Depends, Header, HTTPException, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import tenant_session
from app.core.rate_limit import rate_limiter
from app.core.security import constant_time_compare, hash_token
from app.services.auth_service import resolve_session_token
from app.services.authz_service import AuthPrincipal, require_permission

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


async def enforce_auth_rate_limit(request: Request) -> None:
    ip = client_ip(request) or "unknown"
    limit = get_settings().rate_limit_auth_per_minute
    allowed, retry_after = await rate_limiter.allow(
        f"auth:{ip}", limit=limit, window_seconds=60
    )
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many authentication attempts. Please try again later.",
            headers={"Retry-After": str(retry_after)},
        )


def set_session_cookies(response: Response, raw_token: str, raw_csrf: str) -> None:
    settings = get_settings()
    max_age = settings.session_ttl_hours * 3600
    response.set_cookie(
        key=settings.session_cookie_name,
        value=raw_token,
        max_age=max_age,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        path="/",
    )
    # CSRF cookie is intentionally readable by JS for double-submit header verification.
    response.set_cookie(
        key=settings.csrf_cookie_name,
        value=raw_csrf,
        max_age=max_age,
        httponly=False,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        path="/",
    )


def clear_session_cookies(response: Response) -> None:
    settings = get_settings()
    response.delete_cookie(key=settings.session_cookie_name, path="/")
    response.delete_cookie(key=settings.csrf_cookie_name, path="/")


async def get_current_principal(
    request: Request,
    x_csrf_token: str | None = Header(default=None, alias="X-CSRF-Token"),
) -> AuthPrincipal:
    settings = get_settings()
    raw_token = request.cookies.get(settings.session_cookie_name)
    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
        )

    principal = await resolve_session_token(raw_token)
    if principal is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session is invalid or expired",
        )

    # Enforce per-user API rate limit.
    allowed, retry_after = await rate_limiter.allow(
        f"api:{principal.org_id}:{principal.user_id}",
        limit=settings.rate_limit_api_per_minute,
        window_seconds=60,
    )
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded",
            headers={"Retry-After": str(retry_after)},
        )

    # Reject state-changing requests missing a valid CSRF token bound to the session.
    if request.method not in SAFE_METHODS:
        if not x_csrf_token or not constant_time_compare(
            hash_token(x_csrf_token), principal.csrf_token_hash
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="CSRF token missing or invalid",
            )

    # Reject client-supplied organization spoofing attempts immediately.
    header_org = request.headers.get("X-Organization-Id")
    query_org = request.query_params.get("org_id")
    for supplied in (header_org, query_org):
        if supplied is not None:
            try:
                supplied_uuid = UUID(supplied)
            except ValueError as exc:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Invalid organization identifier",
                ) from exc
            if supplied_uuid != principal.org_id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Cross-organization access denied",
                )

    if request.url.path not in {
        "/api/v1/auth/" + route
        for route in ("me", "logout", "logout-all", "mfa/setup", "mfa/verify")
    }:
        require_permission(principal, "read")
    return principal


def authorize(permission: str):
    async def _checker(
        principal: AuthPrincipal = Depends(get_current_principal),
    ) -> AuthPrincipal:
        require_permission(principal, permission)
        return principal

    return _checker


async def get_tenant_db(
    principal: AuthPrincipal = Depends(get_current_principal),
) -> AsyncGenerator[AsyncSession, None]:
    async with tenant_session(principal.org_id) as session:
        from app.services.auth_service import recheck

        await recheck(session, principal)
        yield session
