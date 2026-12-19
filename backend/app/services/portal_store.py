"""Lightweight file-backed store for Admin Portal cross-workspace directory,
cloud integration requests, and generated report metadata.

Postgres RLS stays strictly enforced on all tenant tables. Only non-sensitive
summary metadata is mirrored here so the dedicated Miracle Admin Portal can
display user details, generated reports, and incoming requests cleanly.
"""

from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from app.core.config import get_settings

_LOCK = threading.Lock()


def _utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _path(filename: str) -> Path:
    root = get_settings().storage_path / "portal"
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    return root / filename


def _read_list(filename: str) -> list[dict[str, Any]]:
    path = _path(filename)
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except (OSError, json.JSONDecodeError):
        return []


def _write_list(filename: str, rows: list[dict[str, Any]]) -> None:
    path = _path(filename)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(rows, indent=2), encoding="utf-8")
    tmp.chmod(0o600)
    tmp.replace(path)


def upsert_user_record(
    *,
    user_id: str,
    org_id: str,
    org_name: str,
    org_slug: str,
    email: str,
    full_name: str,
    role: str,
    is_active: bool = True,
    mfa_enabled: bool = False,
    last_login_at: str | None = None,
) -> None:
    with _LOCK:
        rows = _read_list("users.json")
        now = _utcnow_iso()
        for row in rows:
            if row.get("user_id") == user_id:
                row["org_name"] = org_name or row.get("org_name", "")
                row["org_slug"] = org_slug or row.get("org_slug", "")
                row["full_name"] = full_name or row.get("full_name", "")
                row["role"] = role or row.get("role", "owner")
                row["is_active"] = is_active
                row["mfa_enabled"] = mfa_enabled
                if last_login_at:
                    row["last_login_at"] = last_login_at
                row["updated_at"] = now
                _write_list("users.json", rows)
                return
        rows.append(
            {
                "user_id": user_id,
                "org_id": org_id,
                "org_name": org_name,
                "org_slug": org_slug,
                "email": email.lower(),
                "full_name": full_name,
                "role": role,
                "is_active": is_active,
                "mfa_enabled": mfa_enabled,
                "last_login_at": last_login_at or now,
                "created_at": now,
                "updated_at": now,
            }
        )
        _write_list("users.json", rows)


def list_user_records() -> list[dict[str, Any]]:
    with _LOCK:
        rows = _read_list("users.json")
        return sorted(rows, key=lambda r: r.get("updated_at", ""), reverse=True)


def record_report_metadata(
    *,
    report_id: str,
    org_id: str,
    org_name: str,
    org_slug: str,
    created_by_email: str,
    created_by_name: str,
    title: str,
    data_source: str,
    created_at: str,
) -> None:
    with _LOCK:
        rows = _read_list("reports.json")
        if any(r.get("id") == report_id for r in rows):
            return
        rows.append(
            {
                "id": report_id,
                "org_id": org_id,
                "org_name": org_name,
                "org_slug": org_slug,
                "created_by_email": created_by_email,
                "created_by_name": created_by_name,
                "title": title,
                "data_source": data_source,
                "created_at": created_at,
            }
        )
        _write_list("reports.json", rows)


def remove_report_metadata(report_id: str) -> None:
    with _LOCK:
        rows = [r for r in _read_list("reports.json") if r.get("id") != report_id]
        _write_list("reports.json", rows)


def list_report_records() -> list[dict[str, Any]]:
    with _LOCK:
        rows = _read_list("reports.json")
        return sorted(rows, key=lambda r: r.get("created_at", ""), reverse=True)


def create_request_record(
    *,
    org_id: str,
    org_name: str,
    org_slug: str,
    user_id: str,
    user_email: str,
    user_name: str,
    provider: str,
    request_type: str,
    account_ref: str,
    details: str,
) -> dict[str, Any]:
    with _LOCK:
        rows = _read_list("requests.json")
        record = {
            "id": str(uuid4()),
            "org_id": org_id,
            "org_name": org_name,
            "org_slug": org_slug,
            "user_id": user_id,
            "user_email": user_email,
            "user_name": user_name,
            "provider": provider,
            "request_type": request_type,
            "account_ref": account_ref,
            "details": details,
            "status": "pending",
            "admin_note": "",
            "created_at": _utcnow_iso(),
            "updated_at": _utcnow_iso(),
        }
        rows.append(record)
        _write_list("requests.json", rows)
        return record


def list_request_records(org_id: str | None = None) -> list[dict[str, Any]]:
    with _LOCK:
        rows = _read_list("requests.json")
        if org_id is not None:
            rows = [r for r in rows if r.get("org_id") == org_id]
        return sorted(rows, key=lambda r: r.get("created_at", ""), reverse=True)


def update_request_status(
    request_id: str, status: str, admin_note: str = ""
) -> dict[str, Any] | None:
    with _LOCK:
        rows = _read_list("requests.json")
        for row in rows:
            if row.get("id") == request_id:
                row["status"] = status
                row["admin_note"] = admin_note
                row["updated_at"] = _utcnow_iso()
                _write_list("requests.json", rows)
                return row
        return None
