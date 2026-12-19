import os
import secrets
import shutil
import socket
import subprocess
import tempfile
from pathlib import Path

import pytest
import pytest_asyncio
from alembic.config import Config
from cryptography.fernet import Fernet
from httpx import ASGITransport, AsyncClient

from alembic import command

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Cluster(dict):
    def __repr__(self):
        return "<disposable PostgreSQL cluster>"


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="session")
def pg_cluster():
    """Spin up a real temporary PostgreSQL cluster to verify genuine RLS & composite FKs."""
    tmp_dir = Path(tempfile.mkdtemp(prefix="nimbusiq_pgtest_"))
    data_dir = tmp_dir / "data"
    socket_dir = tmp_dir / "sock"
    storage_dir = tmp_dir / "storage"
    socket_dir.mkdir(parents=True)
    storage_dir.mkdir(parents=True)
    port = _free_port()
    pw = secrets.token_urlsafe()
    runtime_pw = secrets.token_urlsafe()
    pwfile = tmp_dir / "pw"
    pwfile.write_text(pw)
    log_file = tmp_dir / "postgres.log"

    pg_bin = Path("/opt/homebrew/opt/postgresql@18/bin")
    initdb = str(pg_bin / "initdb") if (pg_bin / "initdb").exists() else "initdb"
    pg_ctl = str(pg_bin / "pg_ctl") if (pg_bin / "pg_ctl").exists() else "pg_ctl"

    subprocess.run(
        [
            initdb,
            "-D",
            str(data_dir),
            "-U",
            "postgres",
            "--auth=scram-sha-256",
            "--pwfile=" + str(pwfile),
            "--encoding=UTF8",
            "--no-locale",
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    subprocess.run(
        [
            pg_ctl,
            "-D",
            str(data_dir),
            "-l",
            str(log_file),
            "-o",
            f"-h 127.0.0.1 -p {port} -k {socket_dir}",
            "start",
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    try:
        import psycopg
        from psycopg import sql

        migrator_pw = secrets.token_urlsafe()
        with psycopg.connect(
            host="127.0.0.1",
            port=port,
            dbname="postgres",
            user="postgres",
            password=pw,
            autocommit=True,
        ) as conn:
            for name, password in [
                ("nimbusiq_app", runtime_pw),
                ("nimbusiq_migrator", migrator_pw),
            ]:
                conn.execute(
                    sql.SQL("CREATE ROLE {} LOGIN NOINHERIT PASSWORD {}").format(
                        sql.Identifier(name), sql.Literal(password)
                    )
                )
            conn.execute("CREATE DATABASE nimbusiq_test OWNER nimbusiq_migrator")
        fixture_admin_url = (
            f"postgresql+asyncpg://postgres:{pw}@127.0.0.1:{port}/nimbusiq_test"
        )
        app_url = f"postgresql+asyncpg://nimbusiq_app:{runtime_pw}@127.0.0.1:{port}/nimbusiq_test"

        os.environ["ENVIRONMENT"] = "testing"
        os.environ["GROQ_ENABLE_HELP"] = "false"
        os.environ["GROQ_ENABLE_AGENTS"] = "false"
        os.environ["GROQ_API_KEY"] = ""
        os.environ["DATABASE_MIGRATION_URL"] = (
            f"postgresql+asyncpg://nimbusiq_migrator:{migrator_pw}@127.0.0.1:{port}/nimbusiq_test"
        )
        os.environ["DATABASE_APP_URL"] = app_url
        os.environ["NIMBUSIQ_ENCRYPTION_KEY"] = Fernet.generate_key().decode("utf-8")
        os.environ["PRIVATE_STORAGE_DIR"] = str(storage_dir)
        os.environ["COOKIE_SECURE"] = "false"
        os.environ["RATE_LIMIT_AUTH_PER_MINUTE"] = "200"
        os.environ["RATE_LIMIT_API_PER_MINUTE"] = "500"

        from app.core.config import get_settings

        get_settings.cache_clear()

        alembic_cfg = Config(str(BACKEND_DIR / "alembic.ini"))
        alembic_cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
        command.upgrade(alembic_cfg, "head")

        yield Cluster(
            {
                "port": port,
                "fixture_admin_url": fixture_admin_url,
                "app_url": app_url,
                "storage_dir": storage_dir,
            }
        )
    finally:
        subprocess.run(
            [pg_ctl, "-D", str(data_dir), "-m", "immediate", "stop"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        shutil.rmtree(tmp_dir, ignore_errors=True)


@pytest_asyncio.fixture()
async def app_client(pg_cluster):
    from app.core.config import get_settings
    from app.core.database import dispose_engine
    from app.core.rate_limit import rate_limiter

    get_settings.cache_clear()
    from app.main import create_app

    await dispose_engine()
    await rate_limiter.reset()
    app = create_app()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        yield client
    await dispose_engine()
