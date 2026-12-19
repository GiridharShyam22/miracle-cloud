from datetime import datetime
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field

RoleType = Literal["viewer", "analyst", "cloud_admin", "org_admin", "owner"]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RegisterRequest(StrictModel):
    organization_name: str = Field(min_length=2, max_length=160)
    organization_slug: str = Field(
        min_length=2, max_length=120, pattern=r"^[a-z0-9][a-z0-9-]*[a-z0-9]$"
    )
    full_name: str = Field(min_length=2, max_length=160)
    email: EmailStr
    password: str = Field(min_length=15, max_length=128)


class ForgotRequest(StrictModel):
    organization_slug: str = Field(min_length=2, max_length=120)
    email: EmailStr


class TokenRequest(StrictModel):
    token: str = Field(min_length=20, max_length=500)
    password: str = Field(min_length=15, max_length=128)


class LoginRequest(ForgotRequest):
    password: str = Field(min_length=1, max_length=128)
    totp_code: str | None = Field(
        default=None, min_length=6, max_length=24, pattern=r"^[A-Za-z0-9_-]+$"
    )


class MfaVerifyRequest(StrictModel):
    totp_code: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")


class AuthUserResponse(BaseModel):
    user_id: UUID
    org_id: UUID
    email: EmailStr
    full_name: str
    role: RoleType
    mfa_enabled: bool
    mfa_verified: bool
    csrf_token: str | None = None
    org_name: str = ""
    org_slug: str = ""
    is_portal_admin: bool = False


class MfaSetupResponse(BaseModel):
    provisioning_uri: str
    secret_preview: str


class OrganizationResponse(BaseModel):
    id: UUID
    name: str
    slug: str
    monthly_budget_usd: Decimal
    mode: str
    created_at: datetime


class OrganizationUpdateRequest(StrictModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    monthly_budget_usd: Decimal | None = Field(
        default=None, gt=0, max_digits=14, decimal_places=2
    )


class CreateOrgUserRequest(StrictModel):
    full_name: str = Field(min_length=2, max_length=160)
    email: EmailStr
    role: Literal["viewer", "analyst", "cloud_admin", "org_admin"] = "viewer"


class UpdateUserRoleRequest(StrictModel):
    role: Literal["viewer", "analyst", "cloud_admin", "org_admin"]


class UserSummaryResponse(BaseModel):
    id: UUID
    org_id: UUID
    email: EmailStr
    full_name: str
    role: RoleType
    is_active: bool
    mfa_enabled: bool
    created_at: datetime


class CloudAccountCreateRequest(StrictModel):
    provider: Literal["aws"] = "aws"
    name: str = Field(min_length=2, max_length=160)
    account_ref: str = Field(min_length=3, max_length=128)
    mode: Literal["simulation"] = "simulation"


class CloudAccountResponse(BaseModel):
    last_synced_at: datetime | None
    id: UUID
    org_id: UUID
    provider: str
    name: str
    account_ref: str
    mode: str
    has_credentials: bool
    read_role_arn: str | None
    exec_role_arn: str | None
    created_at: datetime


class ReportCreateRequest(StrictModel):
    title: str = Field(min_length=2, max_length=200)
    payload: dict[str, Any] = Field(default_factory=dict)
    data_source: Literal["simulated", "aws_live"] = "simulated"


class ReportResponse(BaseModel):
    id: UUID
    org_id: UUID
    title: str
    data_source: str
    created_at: datetime


class AuditLogResponse(BaseModel):
    id: UUID
    org_id: UUID
    actor_user_id: UUID | None
    event_type: str
    entity_type: str | None
    entity_id: UUID | None
    ip_address: str | None
    metadata: dict[str, Any]
    created_at: datetime
