"""Fingerprinting and deduplication."""

from __future__ import annotations

import base64
import hashlib
from typing import Optional


def hash_to_base64(data: str | bytes) -> str:
    """SHA-256 hash of data, encoded as Base64."""
    if isinstance(data, str):
        data = data.encode("utf-8")
    h = hashlib.sha256(data).digest()
    return base64.b64encode(h).decode("ascii")


class InMemoryFingerprintStore:
    """In-memory store for activity fingerprints to deduplicate."""

    def __init__(self, hasher: None = None) -> None:
        self._store: dict[str, object] = {}
        self._hasher = hasher or hash_to_base64

    def make_fingerprint(self, *parts: str) -> str:
        """Build a fingerprint from key parts (e.g. project_id, sha, path)."""
        combined = "|".join(str(p) for p in parts)
        return self._hasher(combined)

    def try_get_duplicate(self, fingerprint: str, value: object) -> Optional[object]:
        """If fingerprint exists, return stored value; else return None."""
        return self._store.get(fingerprint)

    def remember(self, fingerprint: str, value: object) -> None:
        """Store fingerprint -> value."""
        self._store[fingerprint] = value
