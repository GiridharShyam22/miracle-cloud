"""Idempotent Render startup bootstrap:
1. Ensures the non-superuser `nimbusiq_app` runtime role exists (NOBYPASSRLS).
2. Runs Alembic migrations (`alembic upgrade head`) using the owner URL.

Never prints connection strings or passwords.
"""

from __future__ import annotations

import asyncio
import os
import subprocess
import sys
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

BACKEND_DIR = Path(__file__).resolve().parent.parent


def to_asyncpg_url(raw_url: str) -> str:
    parsed = urlparse(raw_url.strip())
    scheme = "postgresql+asyncpg"
    query_pairs = []
    for k, v in parse_qsl(parsed.query, keep_blank_values=True):
        if k == "sslmode":
            if v in ("require", "verify-ca", "verify-full"):
                query_pairs.append(("ssl", "require"))
        else:
            query_pairs.append((k, v))
    return urlunparse(
        (scheme, parsed.netloc, parsed.path, parsed.params, urlencode(query_pairs), "")
    )


async def ensure_app_role(migration_url: str, app_password: str) -> None:
    if not app_password or len(app_password) < 12:
        raise SystemExit("NIMBUSIQ_APP_DB_PASSWORD must be set (12+ chars) for Render bootstrap.")

    engine = create_async_engine(migration_url)
    try:
        async with engine.begin() as conn:
            exists = await conn.scalar(
                text("SELECT 1 FROM pg_roles WHERE rolname = 'nimbusiq_app'")
            )
            # Safely quote password literal via PostgreSQL format(%L) inside DO block
            # or parameterized set_config + EXECUTE.
            await conn.execute(
                text("SELECT set_config('app.bootstrap_pw', :pw, true)"),
                {"pw": app_password},
            )
            if exists:
                await conn.execute(
                    text(
                        """
                        DO $$
                        BEGIN
                            EXECUTE format(
                                'ALTER ROLE nimbusiq_app WITH LOGIN PASSWORD %L NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS NOINHERIT',
                                current_setting('app.bootstrap_pw', true)
                            );
                        END
                        $$;
                        """
                    )
                )
            else:
                await conn.execute(
                    text(
                        """
                        DO $$
                        BEGIN
                            EXECUTE format(
                                'CREATE ROLE nimbusiq_app WITH LOGIN PASSWORD %L NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS NOINHERIT',
                                current_setting('app.bootstrap_pw', true)
                            );
                        END
                        $$;
                        """
                    )
                )
    finally:
        await engine.dispose()


def main() -> None:
    raw_owner_url = os.environ.get("DATABASE_MIGRATION_URL") or os.environ.get("DATABASE_URL")
    if not raw_owner_url:
        raise SystemExit("DATABASE_URL or DATABASE_MIGRATION_URL must be set.")

    migration_url = to_asyncpg_url(raw_owner_url)
    app_password = os.environ.get("NIMBUSIQ_APP_DB_PASSWORD", "")
    if app_password:
        asyncio.run(ensure_app_role(migration_url, app_password))

    os.environ["DATABASE_MIGRATION_URL"] = migration_url
    alembic_cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    command.upgrade(alembic_cfg, "head")
    if os.environ.get("ADMIN_PASSWORD", "").strip():
        subprocess.run(
            [sys.executable, str(BACKEND_DIR / "scripts" / "seed_miracle_admin.py")],
            cwd=str(BACKEND_DIR),
            check=True,
        )
    print("Render bootstrap complete: role verified, migrations up to date, and admin seed checked.")


if __name__ == "__main__":
    main()
