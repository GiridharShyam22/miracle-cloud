from fastapi import APIRouter, Depends, Request, Response

from app.api.deps import (
    clear_session_cookies,
    client_ip,
    enforce_auth_rate_limit,
    get_current_principal,
    set_session_cookies,
)
from app.schemas.dto import (
    AuthUserResponse,
    ForgotRequest,
    LoginRequest,
    MfaVerifyRequest,
    RegisterRequest,
    TokenRequest,
)
from app.services import auth_service as auth
from app.services.authz_service import AuthPrincipal

router = APIRouter(
    prefix="/auth",
    tags=["Authentication"],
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
    return AuthUserResponse.model_validate(p, from_attributes=True).model_copy(
        update={"csrf_token": csrf}
    )


@router.get("/me")
async def me(p: AuthPrincipal = Depends(get_current_principal)) -> AuthUserResponse:
    return AuthUserResponse.model_validate(p, from_attributes=True)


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
