"""Development-only demo workspace seeder for local testing.

Security rules:
- Refuses to run unless ENVIRONMENT=development.
- Never hardcodes passwords in source code: reads DEMO_PASSWORD from env or
  generates a strong random password and prints it once to stdout.
- Does NOT run automatically on app startup.
"""

from __future__ import annotations

import asyncio
import os
import secrets
import sys
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import select  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.models.entities import CloudAccount, Organization, User  # noqa: E402


async def main() -> None:
    settings = get_settings()
    if settings.environment != "development":
        raise SystemExit(
            f"Refusing to seed demo account in ENVIRONMENT={settings.environment!r}."
        )

    admin_url = os.environ.get("DATABASE_MIGRATION_URL")
    if not admin_url:
        raise SystemExit(
            "Set DATABASE_MIGRATION_URL in your shell before running this local seed script."
        )

    slug = os.environ.get("DEMO_ORG_SLUG", "demo-cloud")
    email = os.environ.get("DEMO_EMAIL", "admin@demo.nimbusiq.local").lower()
    password = os.environ.get("DEMO_PASSWORD") or f"Demo-{secrets.token_urlsafe(12)}"

    engine = create_async_engine(admin_url)
    factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

    try:
        async with factory() as db:
            async with db.begin():
                existing = await db.scalar(select(Organization).where(Organization.slug == slug))
                if existing is not None:
                    print(f"Demo organization '{slug}' already exists. Nothing changed.")
                    return

                org_id = uuid4()
                user_id = uuid4()
                db.add(
                    Organization(
                        id=org_id,
                        name="NimbusIQ Demo Corp",
                        slug=slug,
                        monthly_budget_usd=Decimal("15000.00"),
                        mode="simulation",
                    )
                )
                await db.flush()
                db.add(
                    User(
                        id=user_id,
                        org_id=org_id,
                        email=email,
                        full_name="Demo Owner",
                        password_hash=hash_password(password),
                        role="owner",
                        is_active=True,
                        verified=True,
                        mfa_enabled=False,
                    )
                )
                await db.flush()
                db.add(
                    CloudAccount(
                        org_id=org_id,
                        provider="aws",
                        name="AWS Simulation Sandbox",
                        account_ref="123456789012",
                        mode="simulation",
                    )
                )
    finally:
        await engine.dispose()

    print("Demo workspace created (local development only):")
    print(f"  Organization slug: {slug}")
    print(f"  Email:             {email}")
    print(f"  Password:          {password}")
    print("  Role:              owner (MFA not yet enabled — you will be prompted on login)")


if __name__ == "__main__":
    asyncio.run(main())
