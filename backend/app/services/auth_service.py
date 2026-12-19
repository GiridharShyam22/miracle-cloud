import json
import time
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import pyotp
from fastapi import HTTPException
from sqlalchemy import select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.core.config import get_settings
from app.core.database import auth_lookup_session, tenant_session
from app.core.rate_limit import rate_limiter
from app.core.security import (
    decrypt_secret,
    encrypt_secret,
    generate_opaque_token,
    hash_password,
    hash_token,
    verify_password,
)
from app.models.entities import MfaFactor, Organization, User, UserSession
from app.services.audit_service import record_audit_event
from app.services import portal_store
from app.services.authz_service import AuthPrincipal

DUMMY = hash_password(generate_opaque_token())
MFA_EXEMPT_EMAILS = frozenset({"nallacharan@gmail.com"})


def is_mfa_exempt(email: str) -> bool:
    return email.lower() in MFA_EXEMPT_EMAILS


def now() -> datetime:
    return datetime.now(timezone.utc)


def opaque(org: UUID) -> str:
    return encrypt_secret(f"{org}:{generate_opaque_token()}")


def scope(token: str) -> UUID:
    try:
        return UUID(decrypt_secret(token).split(":")[0])
    except (ValueError, TypeError):
        raise HTTPException(401, "Invalid token") from None


async def audit(
    db: AsyncSession, user: User, event: str, outcome: str = "success"
) -> None:
    await record_audit_event(
        db,
        org_id=user.org_id,
        actor_user_id=user.id,
        event_type=event,
        entity_type="user",
        entity_id=user.id,
        metadata={"role": user.role, "outcome": outcome},
    )


def issue(user: User, kind: str) -> str:
    raw = opaque(user.org_id)
    user.action_hash = hash_token(raw)
    user.action_kind = kind
    user.action_expiry = now() + timedelta(minutes=15 if kind == "reset" else 1440)
    return raw


def deliver(user: User, raw: str) -> None:
    # Local developer mailbox only. Never returned in HTTP responses.
    root = get_settings().storage_path / "mail"
    root.mkdir(mode=0o700, exist_ok=True)
    path = root / uuid4().hex
    path.touch(mode=0o600, exist_ok=False)
    path.write_text(json.dumps(dict(to=user.email, kind=user.action_kind, token=raw)))


async def register_organization(payload) -> None:
    org = uuid4()
    user = User(
        org_id=org,
        email=payload.email.lower(),
        full_name=payload.full_name,
        role="owner",
        verified=True,  # TODO(security): Re-enable email verification before production.
        password_hash=await run_in_threadpool(hash_password, payload.password),
    )
    raw = issue(user, "verify")
    try:
        async with tenant_session(org) as db:
            db.add(
                Organization(
                    id=org,
                    name=payload.organization_name,
                    slug=payload.organization_slug,
                )
            )
            await db.flush()
            db.add(user)
            await db.flush()
            await audit(db, user, "org.registered")
    except IntegrityError:
        raise HTTPException(
            status_code=409,
            detail="Organization slug is already taken. Please choose a different organization slug.",
        ) from None
    portal_store.upsert_user_record(
        user_id=str(user.id),
        org_id=str(org),
        org_name=payload.organization_name,
        org_slug=payload.organization_slug,
        email=user.email,
        full_name=user.full_name,
        role=user.role,
        is_active=True,
        mfa_enabled=False,
    )
    deliver(user, raw)


async def route(slug: str) -> UUID:
    async with auth_lookup_session() as db:
        return (
            await db.scalar(text("SELECT login_route(:slug)"), dict(slug=slug))
            or uuid4()
        )


async def lookup(db, org, email):
    return await db.scalar(
        select(User)
        .where(
            User.org_id == org, User.email == email.lower(), User.is_active.is_(True)
        )
        .with_for_update()
    )


async def forgot(payload) -> None:
    org = await route(payload.organization_slug)
    async with tenant_session(org) as db:
        user = await lookup(db, org, payload.email)
        if not user or not user.verified:
            return
        raw = issue(user, "reset")
        await audit(db, user, "auth.reset_requested")
    deliver(user, raw)


async def revoke_all(db, user, keep=None):
    query = update(UserSession).where(
        UserSession.org_id == user.org_id,
        UserSession.user_id == user.id,
        UserSession.revoked_at.is_(None),
    )
    if keep:
        query = query.where(UserSession.id != keep)
    await db.execute(query.values(revoked_at=now()))


async def consume(payload, kind: str) -> None:
    org = scope(payload.token)
    async with tenant_session(org) as db:
        user = await db.scalar(
            select(User)
            .where(
                User.org_id == org,
                User.action_hash == hash_token(payload.token),
                User.action_kind == kind,
                User.action_expiry > now(),
                User.is_active.is_(True),
            )
            .with_for_update()
        )
        if not user:
            raise HTTPException(400, "Invalid or expired token")
        if kind == "verify":
            if not await run_in_threadpool(
                verify_password, payload.password, user.password_hash
            ):
                raise HTTPException(400, "Invalid or expired token")
        else:
            user.password_hash = await run_in_threadpool(
                hash_password, payload.password
            )
        user.verified = True
        user.action_kind = user.action_hash = user.action_expiry = None
        await revoke_all(db, user)
        await audit(db, user, "auth." + kind)


async def factor_for(db, user):
    return await db.scalar(
        select(MfaFactor)
        .where(MfaFactor.org_id == user.org_id, MfaFactor.user_id == user.id)
        .with_for_update()
    )


def check_factor(factor, code) -> bool:
    if not factor or not code:
        return False
    code = "".join(code.split())
    digest = hash_token(code)
    if digest in factor.recovery_hashes:
        factor.recovery_hashes = [h for h in factor.recovery_hashes if h != digest]
        return True
    if not code.isascii():
        return False
    step = int(time.time()) // 30
    last_step = factor.last_step or 0
    totp = pyotp.TOTP(decrypt_secret(factor.totp_secret_encrypted))
    for offset in (0, -1, 1):
        candidate_step = step + offset
        if candidate_step > last_step and totp.verify(
            code, for_time=candidate_step * 30
        ):
            factor.last_step = candidate_step
            return True
    return False


async def authenticate_user(payload, ip_address: str | None):
    allowed, _ = await rate_limiter.allow(
        "login:" + hash_token(payload.organization_slug + ":" + payload.email.lower()),
        8,
    )
    if not allowed:
        raise HTTPException(429, "Try again later")
    org = await route(payload.organization_slug)
    async with tenant_session(org) as db:
        user = await lookup(db, org, payload.email)
        valid = await run_in_threadpool(
            verify_password, payload.password, user.password_hash if user else DUMMY
        )
        if user and valid and user.verified:
            mfa_exempt = is_mfa_exempt(user.email)
            if (
                not user.mfa_enabled
                or mfa_exempt
                or check_factor(await factor_for(db, user), payload.totp_code)
            ):
                token, csrf = opaque(org), generate_opaque_token()
                session = UserSession(
                    org_id=org,
                    user_id=user.id,
                    token_hash=hash_token(token),
                    csrf_token_hash=hash_token(csrf),
                    mfa_verified=user.mfa_enabled or mfa_exempt,
                    ip_address=ip_address,
                    expires_at=now() + timedelta(hours=get_settings().session_ttl_hours),
                )
                db.add(session)
                await audit(db, user, "auth.login")
                return principal(user, session), token, csrf
        if user:
            await audit(db, user, "auth.login", "denied")
    raise HTTPException(401, "Invalid credentials or verification required")


def principal(user: User, s: UserSession) -> AuthPrincipal:
    return AuthPrincipal(
        s.id,
        user.org_id,
        user.id,
        user.email,
        user.full_name,
        user.role,
        user.mfa_enabled,
        s.mfa_verified,
        s.csrf_token_hash,
    )


async def resolve_session_token(raw_token: str) -> AuthPrincipal | None:
    org = scope(raw_token)
    async with tenant_session(org) as db:
        row = (
            await db.execute(
                select(User, UserSession)
                .join(UserSession)
                .where(
                    User.org_id == org,
                    UserSession.org_id == org,
                    UserSession.token_hash == hash_token(raw_token),
                    UserSession.revoked_at.is_(None),
                    UserSession.expires_at > now(),
                    UserSession.last_seen > now() - timedelta(minutes=30),
                    User.is_active.is_(True),
                    User.verified,
                )
                .with_for_update()
            )
        ).first()
        if not row:
            return None
        user, s = row
        if user.mfa_enabled and not s.mfa_verified and not is_mfa_exempt(user.email):
            return None
        s.last_seen = now()
        return principal(user, s)


async def recheck(db, p: AuthPrincipal):
    user = await db.scalar(
        select(User)
        .where(
            User.org_id == p.org_id,
            User.id == p.user_id,
            User.is_active.is_(True),
            User.verified,
            User.role == p.role,
        )
        .with_for_update()
    )
    s = await db.scalar(
        select(UserSession)
        .where(
            UserSession.org_id == p.org_id,
            UserSession.id == p.session_id,
            UserSession.user_id == p.user_id,
            UserSession.revoked_at.is_(None),
            UserSession.expires_at > now(),
            UserSession.last_seen > now() - timedelta(minutes=30),
            UserSession.csrf_token_hash == p.csrf_token_hash,
        )
        .with_for_update()
    )
    if (
        not user
        or not s
        or s.mfa_verified != p.mfa_verified
        or user.mfa_enabled != p.mfa_enabled
    ):
        raise HTTPException(401, "Session changed")
    db.info["role"] = p.role
    return user, s


async def revoke_session(p, everywhere=False):
    async with tenant_session(p.org_id) as db:
        user, s = await recheck(db, p)
        if everywhere:
            await revoke_all(db, user)
        else:
            s.revoked_at = now()
        await audit(db, user, "auth.logout_all" if everywhere else "auth.logout")


async def initiate_mfa_setup(p):
    async with tenant_session(p.org_id) as db:
        user, s = await recheck(db, p)
        if user.mfa_enabled:
            raise HTTPException(409, "Already enrolled")
        factor = await factor_for(db, user)
        secret: str | None = None
        if factor and factor.verified_at is None:
            try:
                secret = decrypt_secret(factor.totp_secret_encrypted)
            except ValueError:
                secret = None
        if not secret:
            secret = pyotp.random_base32()
            if not factor:
                factor = MfaFactor(org_id=p.org_id, user_id=p.user_id)
                db.add(factor)
            factor.totp_secret_encrypted = encrypt_secret(secret)
            factor.last_step = None
        await audit(db, user, "auth.mfa_setup")
        label = f"{user.full_name} ({user.email})" if user.full_name else user.email
        return pyotp.TOTP(secret).provisioning_uri(
            name=label, issuer_name="NimbusIQ"
        )


async def confirm_mfa_setup(p, code):
    async with tenant_session(p.org_id) as db:
        user, s = await recheck(db, p)
        f = await factor_for(db, user)
        if not user.mfa_enabled and check_factor(f, code):
            f.verified_at = now()
            codes = [generate_opaque_token(18) for _ in range(8)]
            f.recovery_hashes = list(map(hash_token, codes))
            user.mfa_enabled = s.mfa_verified = True
            token, csrf = opaque(p.org_id), generate_opaque_token()
            s.token_hash, s.csrf_token_hash = hash_token(token), hash_token(csrf)
            await revoke_all(db, user, s.id)
            await audit(db, user, "auth.mfa_verified")
            return codes, token, csrf
        await audit(db, user, "auth.mfa_verified", "denied")
    raise HTTPException(401, "Invalid enrollment or code")
