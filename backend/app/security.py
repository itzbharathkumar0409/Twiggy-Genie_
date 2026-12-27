"""Password hashing, JWT creation/verification, confirmation hashing, and rate limiting."""

from __future__ import annotations

import hashlib
import secrets
import threading
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from typing import Any

import bcrypt
import jwt

from app.config import get_settings
from app.errors import AppError


def hash_password(password: str) -> str:
    if len(password) < 6:
        raise AppError(
            code="WEAK_PASSWORD",
            message="Password must be at least 6 characters long.",
            hint="Choose a stronger password.",
            status_code=400,
        )
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except Exception:
        return False


def create_access_token(user_id: str, token_version: int = 1, is_eval: bool = False) -> str:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    payload: dict[str, Any] = {
        "sub": user_id,
        "tv": token_version,
        "eval": is_eval,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.jwt_expire_minutes)).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict[str, Any]:
    settings = get_settings()
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    except jwt.ExpiredSignatureError as exc:
        raise AppError(
            code="TOKEN_EXPIRED",
            message="Authentication token has expired.",
            hint="Log in again or request a fresh eval token.",
            status_code=401,
        ) from exc
    except jwt.InvalidTokenError as exc:
        raise AppError(
            code="INVALID_TOKEN",
            message="Authentication token is invalid.",
            hint="Provide a valid Bearer token in the Authorization header.",
            status_code=401,
        ) from exc

    if not payload.get("sub"):
        raise AppError(
            code="INVALID_TOKEN",
            message="Authentication token missing subject.",
            hint="Provide a valid Bearer token.",
            status_code=401,
        )
    return payload


def generate_confirmation_token() -> tuple[str, str]:
    """Return (raw_confirmation_id, sha256_hex_hash)."""
    raw = f"cfm_{secrets.token_urlsafe(24)}"
    return raw, hash_confirmation_token(raw)


def hash_confirmation_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


class SlidingWindowRateLimiter:
    """Thread-safe in-memory sliding-window rate limiter (per client key)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._buckets: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str, limit: int, window_seconds: int = 60) -> None:
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            bucket = self._buckets[key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= limit:
                raise AppError(
                    code="RATE_LIMITED",
                    message=f"Rate limit exceeded ({limit} requests per {window_seconds}s).",
                    hint="Wait briefly and retry.",
                    status_code=429,
                )
            bucket.append(now)

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()


eval_rate_limiter = SlidingWindowRateLimiter()
