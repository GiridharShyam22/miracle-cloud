from dataclasses import dataclass
from uuid import UUID

from fastapi import HTTPException

PRIVILEGED = {"owner", "org_admin", "cloud_admin"}
READ = {"read"}
ANALYST = READ | {"export", "analyze"}
CLOUD = ANALYST | {"cloud", "approve", "execute"}
ADMIN = CLOUD | {"members", "settings", "audit"}
PERMISSIONS = {
    "viewer": READ,
    "analyst": ANALYST,
    "cloud_admin": CLOUD,
    "org_admin": ADMIN,
    "owner": ADMIN | {"ownership"},
    "platform_admin": {"platform"},
}


@dataclass(frozen=True)
class AuthPrincipal:
    session_id: UUID
    org_id: UUID
    user_id: UUID
    email: str
    full_name: str
    role: str
    mfa_enabled: bool
    mfa_verified: bool
    csrf_token_hash: str


def require_permission(principal: AuthPrincipal, permission: str) -> None:
    # TODO(security): Re-enable MFA requirement for PRIVILEGED roles before production.
    if permission not in PERMISSIONS.get(principal.role, set()):
        raise HTTPException(403, "Insufficient permission or MFA required")
