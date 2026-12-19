import time
from typing import Any
from uuid import UUID


class TenantCache:
    """Tenant-namespaced in-memory cache (Redis-ready interface).

    Every key is unconditionally prefixed with `tenant:{org_id}:` so cross-tenant
    cache hits are structurally impossible.
    """

    def __init__(self) -> None:
        self._store: dict[str, tuple[float, Any]] = {}

    @staticmethod
    def _namespaced_key(org_id: UUID, key: str) -> str:
        if not isinstance(org_id, UUID):
            raise ValueError("org_id must be a verified UUID")
        return f"tenant:{org_id}:{key}"

    def set(self, org_id: UUID, key: str, value: Any, ttl_seconds: int = 300) -> None:
        namespaced = self._namespaced_key(org_id, key)
        self._store[namespaced] = (time.monotonic() + ttl_seconds, value)

    def get(self, org_id: UUID, key: str) -> Any | None:
        namespaced = self._namespaced_key(org_id, key)
        entry = self._store.get(namespaced)
        if entry is None:
            return None
        expires_at, value = entry
        if time.monotonic() >= expires_at:
            self._store.pop(namespaced, None)
            return None
        return value

    def delete(self, org_id: UUID, key: str) -> None:
        namespaced = self._namespaced_key(org_id, key)
        self._store.pop(namespaced, None)

    def clear_all(self) -> None:
        self._store.clear()


tenant_cache = TenantCache()
