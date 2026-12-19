import re
from pathlib import Path
from uuid import UUID, uuid4

from app.core.config import get_settings

_SAFE_EXT_RE = re.compile(r"^\.[a-z0-9]{1,8}$")


class PrivateTenantStorage:
    """Stores private report files strictly under `<storage_root>/<org_id>/<file_id><ext>`.

    Enforces resolved-path containment checks to block directory traversal.
    """

    def _org_dir(self, org_id: UUID) -> Path:
        root = get_settings().storage_path
        org_dir = (root / str(org_id)).resolve()
        if org_dir != root / str(org_id):
            raise ValueError("Invalid tenant storage path")
        org_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        return org_dir

    def save_bytes(self, org_id: UUID, content: bytes, extension: str = ".json") -> str:
        ext = extension.lower()
        if not _SAFE_EXT_RE.match(ext):
            raise ValueError("Unsupported file extension")
        file_name = f"{uuid4()}{ext}"
        target = (self._org_dir(org_id) / file_name).resolve()
        root = get_settings().storage_path
        if root not in target.parents or target.parent != self._org_dir(org_id):
            raise ValueError("Path traversal blocked")
        target.touch(mode=0o600, exist_ok=False)
        target.write_bytes(content)
        return f"{org_id}/{file_name}"

    def _resolve_verified(self, org_id: UUID, storage_key: str) -> Path:
        if ".." in storage_key or "\\" in storage_key:
            raise PermissionError("Path traversal sequence rejected")
        expected_prefix = f"{org_id}/"
        if not storage_key.startswith(expected_prefix):
            raise PermissionError("Cross-tenant storage key rejected")
        relative = storage_key[len(expected_prefix) :]
        if "/" in relative or not relative:
            raise PermissionError("Invalid storage key structure")
        root = get_settings().storage_path
        org_dir = self._org_dir(org_id)
        candidate = (root / storage_key).resolve()
        if root not in candidate.parents or candidate.parent != org_dir:
            raise PermissionError("Invalid storage key path")
        return candidate

    def read_bytes(self, org_id: UUID, storage_key: str) -> bytes:
        path = self._resolve_verified(org_id, storage_key)
        if not path.is_file():
            raise FileNotFoundError("Report file not found")
        return path.read_bytes()

    def delete(self, org_id: UUID, storage_key: str) -> None:
        path = self._resolve_verified(org_id, storage_key)
        if path.is_file():
            path.unlink()


private_storage = PrivateTenantStorage()
