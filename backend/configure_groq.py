"""Rotate the local Groq key without shell history, argv or browser storage."""

import getpass
import os
from pathlib import Path
import re
import sys
from dotenv import dotenv_values, set_key

if __name__ == "__main__":
    path = Path(__file__).resolve().with_name(".env")
    if not sys.stdin.isatty() or not path.is_file() or path.is_symlink():
        raise SystemExit("Run in a terminal after local database initialization.")
    os.umask(0o077)
    key = getpass.getpass("New Groq key (hidden): ").strip()
    if not re.fullmatch(r"gsk_[A-Za-z0-9_-]{20,}", key) or key == dotenv_values(
        path
    ).get("GROQ_API_KEY"):
        raise SystemExit("Use a newly issued Groq key.")
    set_key(path, "GROQ_API_KEY", key)
    set_key(path, "GROQ_ENABLE_HELP", "true")
    set_key(path, "GROQ_ENABLE_AGENTS", "true")
    path.chmod(0o600)
    print(
        "Restart the API. Groq explanations are enabled for requested runs and glossary help."
    )
