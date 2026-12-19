"""Idempotent seeder for the dedicated Miracle Admin / Owner Portal account.

Creates the Miracle organization (`miracle-cloud`) and ensures the owner
account exists, is active, is verified, and has the configured password.
"""

from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path
from types import SimpleNamespace

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import select, text  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.core.database import auth_lookup_session, dispose_engine, tenant_session  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.models.entities import Organization, User  # noqa: E402
from app.services import portal_store  # noqa: E402
from app.services.auth_service import register_organization  # noqa: E402


async def main() -> None:
    os.chdir(BACKEND_DIR)
    settings = get_settings()
    org_name = os.environ.get("ADMIN_ORG_NAME", settings.admin_org_name)
    org_slug = os.environ.get("ADMIN_ORG_SLUG", settings.admin_org_slug)
    email = os.environ.get("ADMIN_EMAIL", settings.admin_email).lower()
    password = os.environ.get("ADMIN_PASSWORD", "").strip()
    if not password:
        raise SystemExit("ADMIN_PASSWORD environment variable must be set.")
    full_name = os.environ.get("ADMIN_FULL_NAME", "Miracle Owner")

    try:
        async with auth_lookup_session() as db:
            org_id = await db.scalar(
                text("SELECT login_route(:slug)"), {"slug": org_slug}
            )

        if org_id is None:
            payload = SimpleNamespace(
                organization_name=org_name,
                organization_slug=org_slug,
                full_name=full_name,
                email=email,
                password=password,
            )
            await register_organization(payload)
            async with auth_lookup_session() as db:
                org_id = await db.scalar(
                    text("SELECT login_route(:slug)"), {"slug": org_slug}
                )
            if org_id is None:
                raise SystemExit("Failed to create Miracle organization.")
            print(f"Created organization '{org_name}' ({org_slug}).")
        else:
            print(f"Organization '{org_slug}' already exists. Verifying owner account...")

        async with tenant_session(org_id) as db:
            org = await db.scalar(
                select(Organization).where(Organization.id == org_id)
            )
            if org is not None:
                org.name = org_name
            user = await db.scalar(
                select(User).where(User.org_id == org_id, User.email == email)
            )
            if user is None:
                existing_owner = await db.scalar(
                    select(User).where(User.org_id == org_id, User.role == "owner")
                )
                role = "org_admin" if existing_owner is not None else "owner"
                user = User(
                    org_id=org_id,
                    email=email,
                    full_name=full_name,
                    role=role,
                    verified=True,
                    password_hash=hash_password(password),
                )
                db.add(user)
                await db.flush()
                print(f"Created admin account '{email}' with role '{role}'.")
            else:
                user.password_hash = hash_password(password)
                user.verified = True
                user.is_active = True
                await db.flush()
                print(f"Updated admin account '{email}' with role '{user.role}'.")

            portal_store.upsert_user_record(
                user_id=str(user.id),
                org_id=str(org_id),
                org_name=org_name,
                org_slug=org_slug,
                email=email,
                full_name=user.full_name,
                role=user.role,
                is_active=True,
                mfa_enabled=bool(user.mfa_enabled),
            )
    finally:
        await dispose_engine()

    print("Miracle Admin Portal account ready:")
    print(f"  Organization: {org_name}")
    print(f"  Slug:         {org_slug}")
    print(f"  Email:        {email}")


if __name__ == "__main__":
    asyncio.run(main())
