"""Short-lived, single-use approval tokens bound strictly to exact SHA-256 plan hashes."""

from __future__ import annotations

import hashlib
import secrets
import threading
import time
from dataclasses import dataclass

DEFAULT_TTL_SECONDS = 300


@dataclass
class _ApprovalRecord:
    token_hash: str
    plan_hash: str
    expires_at: float
    used: bool = False


class ApprovalStore:
    def __init__(self) -> None:
        self._records: dict[str, _ApprovalRecord] = {}
        self._lock = threading.Lock()

    @staticmethod
    def _hash_token(raw_token: str) -> str:
        return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()

    def issue(self, plan_hash: str, *, ttl_seconds: int = DEFAULT_TTL_SECONDS) -> tuple[str, int]:
        cleaned_hash = plan_hash.strip().lower()
        if len(cleaned_hash) != 64:
            raise ValueError("plan_hash must be a 64-character SHA-256 hex digest.")
        ttl = max(10, min(int(ttl_seconds), 900))
        raw_token = secrets.token_urlsafe(32)
        token_hash = self._hash_token(raw_token)
        with self._lock:
            self._records[token_hash] = _ApprovalRecord(
                token_hash=token_hash,
                plan_hash=cleaned_hash,
                expires_at=time.monotonic() + ttl,
            )
        return raw_token, ttl

    def consume(self, raw_token: str, expected_plan_hash: str) -> tuple[bool, str]:
        if not raw_token or not expected_plan_hash:
            return False, "Missing approval token or plan hash."
        token_hash = self._hash_token(raw_token)
        with self._lock:
            record = self._records.get(token_hash)
            if record is None:
                return False, "Approval token not found."
            if record.used:
                return False, "Approval token has already been used (replay blocked)."
            if time.monotonic() > record.expires_at:
                return False, "Approval token has expired."
            if record.plan_hash != expected_plan_hash.strip().lower():
                return False, "Approval token does not match this plan_hash (tamper detected)."
            record.used = True
            return True, "Approval token verified and consumed."


approval_store = ApprovalStore()
