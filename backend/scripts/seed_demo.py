"""Development-only demo workspace seeder for local testing.

Security rules:
- Refuses to run unless ENVIRONMENT=development.
- Never hardcodes passwords in source code: reads DEMO_PASSWORD from env or
  generates a strong random password and prints it once to stdout.
- Uses the exact same tenant-scoped RLS session & registration path as the API.
"""

from __future__ import annotations

import asyncio
import os
import secrets
import sys
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import select, text  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.core.database import auth_lookup_session, dispose_engine, tenant_session  # noqa: E402
from app.models.entities import CloudAccount, Organization  # noqa: E402
from app.services.auth_service import register_organization  # noqa: E402


async def main() -> None:
    os.chdir(BACKEND_DIR)
    settings = get_settings()
    if settings.environment != "development":
        raise SystemExit(
            f"Refusing to seed demo account in ENVIRONMENT={settings.environment!r}."
        )

    slug = os.environ.get("DEMO_ORG_SLUG", "demo-cloud")
    email = os.environ.get("DEMO_EMAIL", "admin@demo-nimbusiq.example.com").lower()
    password = os.environ.get("DEMO_PASSWORD") or f"Demo-{secrets.token_urlsafe(14)}"

    try:
        async with auth_lookup_session() as db:
            existing_org = await db.scalar(
                text("SELECT login_route(:slug)"), {"slug": slug}
            )
        if existing_org is not None:
            print(f"Demo organization '{slug}' already exists. Nothing changed.")
            return

        payload = SimpleNamespace(
            organization_name="NimbusIQ Demo Corp",
            organization_slug=slug,
            full_name="Demo Owner",
            email=email,
            password=password,
        )
        await register_organization(payload)

        async with auth_lookup_session() as db:
            org_id = await db.scalar(
                text("SELECT login_route(:slug)"), {"slug": slug}
            )
        if org_id is None:
            raise SystemExit("Failed to create demo organization.")

        async with tenant_session(org_id) as db:
            org = await db.scalar(
                select(Organization).where(Organization.id == org_id)
            )
            if org is not None:
                org.monthly_budget_usd = Decimal("15000.00")
            db.add(
                CloudAccount(
                    org_id=org_id,
                    provider="aws",
                    name="AWS Demo Sandbox",
                    account_ref="123456789012",
                    mode="simulation",
                )
            )
    finally:
        await dispose_engine()

    print("Demo workspace created (local development only):")
    print(f"  Organization slug: {slug}")
    print(f"  Email:             {email}")
    print(f"  Password:          {password}")
    print("  Role:              owner")
    print("  Cloud account:     AWS Demo Sandbox (123456789012, simulation)")


if __name__ == "__main__":
    asyncio.run(main())
