"""In-memory, per-process rate limiting (CC-14 D2).

Counters live in this process only. With several workers each keeps its own, so the effective
limit is (limit x workers); acceptable for a pilot, Redis is the later step.
"""

import threading
import time
from collections import deque
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core.config import BACKEND_DIR
from app.core.exceptions import AppError

# Above this many keys, a hit sweeps out keys whose windows are empty (bounds memory when
# an attacker rotates emails or IPs).
_SWEEP_THRESHOLD = 10_000


class RateLimitSettings(BaseSettings):
    """Limits are settings so operations can tune them without a release."""

    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    login_attempts_per_minute: int = 5
    llm_requests_per_minute: int = 10
    llm_requests_per_day: int = 200


@lru_cache
def get_rate_limit_settings() -> RateLimitSettings:
    """Return cached rate-limit settings (a dependency, so tests can override it)."""
    return RateLimitSettings()


class RateLimiter:
    """Sliding-window limiter keyed by an arbitrary string.

    ``hit`` records the attempt and returns None when it is allowed, or returns the number of
    seconds until the next attempt would be allowed. Rejected attempts are not recorded, so a
    blocked client is not locked out for longer than the window.
    """

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def hit(self, key: str, *, limit: int, window_seconds: float) -> float | None:
        now = time.monotonic()
        with self._lock:
            if len(self._hits) > _SWEEP_THRESHOLD:
                self._sweep(now, window_seconds)
            hits = self._hits.setdefault(key, deque())
            while hits and now - hits[0] >= window_seconds:
                hits.popleft()
            if len(hits) >= limit:
                return max(window_seconds - (now - hits[0]), 1.0)
            hits.append(now)
            return None

    def _sweep(self, now: float, window_seconds: float) -> None:
        stale = [k for k, h in self._hits.items() if not h or now - h[-1] >= window_seconds]
        for key in stale:
            del self._hits[key]

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


_limiter = RateLimiter()


def get_rate_limiter() -> RateLimiter:
    """Process-wide limiter (a dependency, so tests can override or reset it)."""
    return _limiter


def rate_limited(retry_after_seconds: float, message: str) -> AppError:
    """Build the standard 429 RATE_LIMITED error with a Retry-After header."""
    return AppError(
        429,
        "RATE_LIMITED",
        message,
        headers={"Retry-After": str(max(1, int(retry_after_seconds + 0.999)))},
    )
