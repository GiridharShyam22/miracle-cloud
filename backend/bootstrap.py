"""Initialize a private local cluster. Never attaches to an existing PostgreSQL service."""

import os
import subprocess
import sys
from pathlib import Path
from secrets import token_urlsafe

import psycopg
from cryptography.fernet import Fernet
from psycopg import sql

root = Path(__file__).resolve().parent
local = root / ".local"
cluster = local / "pg"
env = root / ".env"
os.chdir(root)
os.umask(0o077)


def control(action):
    subprocess.run(
        ["pg_ctl", "-D", str(cluster), "-l", str(local / "server.log"), action],
        check=True,
    )


def initialize():
    if env.exists() or cluster.exists():
        raise SystemExit("Refusing to overwrite existing .env or cluster")
    local.mkdir(exist_ok=True, mode=0o700)
    admin, migrator, runtime = [token_urlsafe(32) for _ in range(3)]
    password = local / "admin"
    with password.open("x") as f:
        f.write(admin)
    subprocess.run(
        [
            "initdb",
            "-D",
            str(cluster),
            "-U",
            "postgres",
            "--auth=scram-sha-256",
            "--pwfile=" + str(password),
            "--no-locale",
            "--encoding=UTF8",
        ],
        check=True,
    )
    with (cluster / "postgresql.conf").open("a") as f:
        f.write(
            "\nlisten_addresses='127.0.0.1'\nport=55438\nunix_socket_directories=''\n"
        )
    control("start")
    with psycopg.connect(
        host="127.0.0.1",
        port=55438,
        user="postgres",
        password=admin,
        dbname="postgres",
        autocommit=True,
    ) as conn:
        for name, pw in [("nimbusiq_migrator", migrator), ("nimbusiq_app", runtime)]:
            conn.execute(
                sql.SQL("CREATE ROLE {} LOGIN NOINHERIT PASSWORD {}").format(
                    sql.Identifier(name), sql.Literal(pw)
                )
            )
        conn.execute("CREATE DATABASE nimbusiq OWNER nimbusiq_migrator")
    suffix = "@127.0.0.1:55438/nimbusiq"
    url = f"postgresql+asyncpg://nimbusiq_migrator:{migrator}" + suffix
    (local / "migration-url").write_text(url)
    with env.open("x") as out:
        out.write(
            f"DATABASE_APP_URL=postgresql+asyncpg://nimbusiq_app:{runtime}{suffix}\n"
        )
        out.write(
            "NIMBUSIQ_ENCRYPTION_KEY="
            + Fernet.generate_key().decode()
            + "\nPRIVATE_STORAGE_DIR=.local/private\n"
        )
    migrate()


def migrate():
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        check=True,
        env={
            **os.environ,
            "DATABASE_MIGRATION_URL": (local / "migration-url").read_text(),
        },
    )


if __name__ == "__main__":
    match sys.argv[1:]:
        case ["init"]:
            initialize()
        case ["migrate"]:
            migrate()
        case ["start" | "stop" as action]:
            control(action)
        case _:
            raise SystemExit("Usage: bootstrap.py init|start|stop|migrate")
