"""Explicit browser integration suite. No access to development identities or mail."""

import os
import subprocess
import sys
from pathlib import Path
from tests.conftest import _free_port


def test_browser(pg_cluster):
    api_port, web_port = _free_port(), _free_port()
    origin = f"http://127.0.0.1:{web_port}"
    env = {
        **os.environ,
        "GROQ_API_KEY": "",
        "GROQ_ENABLE_HELP": "false",
        "CORS_ORIGINS": origin,
    }
    env.pop("DATABASE_MIGRATION_URL", None)
    api = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "app.main:app",
            "--host",
            "127.0.0.1",
            "--no-access-log",
            "--port",
            str(api_port),
        ],
        env=env,
    )
    try:
        ui_env = {
            k: v
            for k, v in os.environ.items()
            if k in ("HOME", "PATH", "TMPDIR", "SHELL", "LANG")
        }
        ui_env.update(
            NIMBUS_PORT=str(api_port),
            WEB_PORT=str(web_port),
            TEST_MAIL=str(pg_cluster["storage_dir"] / "mail"),
            TEST_PYTHON=sys.executable,
        )
        subprocess.run(
            ["npm", "run", "browser"],
            cwd=Path(__file__).resolve().parents[2] / "frontend",
            env=ui_env,
            check=True,
            timeout=150,
        )
    finally:
        api.terminate()
        api.wait(timeout=10)
