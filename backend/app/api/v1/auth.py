from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import select

from app.api.deps import (
    clear_session_cookies,
    client_ip,
    enforce_auth_rate_limit,
    get_current_principal,
    set_session_cookies,
)
from app.core.config import get_settings
from app.core.database import tenant_session
from app.models.entities import Organization
from app.schemas.dto import (
    AuthUserResponse,
    ForgotRequest,
    LoginRequest,
    MfaVerifyRequest,
    RegisterRequest,
    TokenRequest,
)
from app.services import auth_service as auth
from app.services import portal_store
from app.services.authz_service import AuthPrincipal

router = APIRouter(
    prefix="/auth",
    tags=["Authentication"],
)


async def _auth_response(
    p: AuthPrincipal, csrf: str | None = None
) -> AuthUserResponse:
    settings = get_settings()
    org_name = ""
    org_slug = ""
    async with tenant_session(p.org_id) as db:
        org = await db.scalar(select(Organization).where(Organization.id == p.org_id))
        if org is not None:
            org_name = org.name
            org_slug = org.slug
    is_admin = org_slug.lower() == settings.admin_org_slug.lower() and (
        p.email.lower() == settings.admin_email.lower()
        or p.role in ("owner", "org_admin")
    )
    if csrf is not None:
        portal_store.upsert_user_record(
            user_id=str(p.user_id),
            org_id=str(p.org_id),
            org_name=org_name,
            org_slug=org_slug,
            email=p.email,
            full_name=p.full_name,
            role=p.role,
            is_active=True,
            mfa_enabled=p.mfa_enabled,
        )
    updates = {
        "org_name": org_name,
        "org_slug": org_slug,
        "is_portal_admin": is_admin,
    }
    if csrf is not None:
        updates["csrf_token"] = csrf
    return AuthUserResponse.model_validate(p, from_attributes=True).model_copy(
        update=updates
    )


@router.post(
    "/register", dependencies=[Depends(enforce_auth_rate_limit)], status_code=202
)
async def register(payload: RegisterRequest):
    await auth.register_organization(payload)


@router.post(
    "/verify-email", dependencies=[Depends(enforce_auth_rate_limit)], status_code=204
)
async def verify(payload: TokenRequest):
    await auth.consume(payload, "verify")


@router.post(
    "/accept-invite", dependencies=[Depends(enforce_auth_rate_limit)], status_code=204
)
async def accept(payload: TokenRequest):
    await auth.consume(payload, "invite")


@router.post(
    "/forgot-password", dependencies=[Depends(enforce_auth_rate_limit)], status_code=202
)
async def forgot(payload: ForgotRequest):
    await auth.forgot(payload)


@router.post(
    "/reset-password", dependencies=[Depends(enforce_auth_rate_limit)], status_code=204
)
async def reset(payload: TokenRequest):
    await auth.consume(payload, "reset")


@router.post("/login", dependencies=[Depends(enforce_auth_rate_limit)])
async def login(
    payload: LoginRequest, request: Request, response: Response
) -> AuthUserResponse:
    p, token, csrf = await auth.authenticate_user(payload, client_ip(request))
    set_session_cookies(response, token, csrf)
    return await _auth_response(p, csrf=csrf)


@router.get("/me")
async def me(p: AuthPrincipal = Depends(get_current_principal)) -> AuthUserResponse:
    return await _auth_response(p)


@router.post("/logout", status_code=204)
@router.post("/logout-all", status_code=204)
async def logout(
    request: Request,
    response: Response,
    p: AuthPrincipal = Depends(get_current_principal),
):
    await auth.revoke_session(p, request.url.path.endswith("-all"))
    clear_session_cookies(response)


@router.post("/mfa/setup", dependencies=[Depends(enforce_auth_rate_limit)])
async def setup(p: AuthPrincipal = Depends(get_current_principal)):
    return {"provisioning_uri": await auth.initiate_mfa_setup(p)}


@router.post("/mfa/verify", dependencies=[Depends(enforce_auth_rate_limit)])
async def confirm(
    payload: MfaVerifyRequest,
    response: Response,
    p: AuthPrincipal = Depends(get_current_principal),
):
    codes, token, csrf = await auth.confirm_mfa_setup(p, payload.totp_code)
    set_session_cookies(response, token, csrf)
    return {"recovery_codes": codes, "csrf_token": csrf}
