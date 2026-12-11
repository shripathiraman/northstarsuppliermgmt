"""Per-user limits on the endpoints that can call the paid LLM (CC-14 D2).

Shared by POST /assistant/turn and POST /rag/query: one budget per user across both.
"""

import logging
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from fastapi import Depends

from app.auth.dependencies import get_current_user
from app.contracts.config import get_contract_settings
from app.core.rate_limit import (
    RateLimiter,
    RateLimitSettings,
    get_rate_limit_settings,
    get_rate_limiter,
    rate_limited,
)
from app.users.models import User

MINUTE_SECONDS = 60
DAY_SECONDS = 24 * 60 * 60

security_log = logging.getLogger("app.security")


def _seconds_until_business_midnight() -> float:
    tz = ZoneInfo(get_contract_settings().business_timezone)
    now = datetime.now(tz)
    midnight = datetime.combine(now.date() + timedelta(days=1), time.min, tzinfo=tz)
    return (midnight - now).total_seconds()


async def enforce_llm_quota(
    current_user: User = Depends(get_current_user),
    limiter: RateLimiter = Depends(get_rate_limiter),
    limits: RateLimitSettings = Depends(get_rate_limit_settings),
) -> None:
    """Raise 429 RATE_LIMITED when the user is over the per-minute or per-business-day limit."""
    tz = ZoneInfo(get_contract_settings().business_timezone)
    business_day = datetime.now(tz).date().isoformat()
    user_key = str(current_user.id)

    retry_after = limiter.hit(
        f"llm-minute:{user_key}", limit=limits.llm_requests_per_minute, window_seconds=MINUTE_SECONDS
    )
    if retry_after is None:
        # The day key changes at business midnight, so the cap resets then.
        day_retry = limiter.hit(
            f"llm-day:{user_key}:{business_day}",
            limit=limits.llm_requests_per_day,
            window_seconds=DAY_SECONDS,
        )
        if day_retry is not None:
            retry_after = _seconds_until_business_midnight()
            security_log.warning(
                "Daily assistant limit reached",
                extra={"event": "LLM_DAILY_LIMIT", "user_id": user_key},
            )
            raise rate_limited(retry_after, "Daily question limit reached. It resets at midnight.")
        return

    security_log.info(
        "Assistant rate limit reached", extra={"event": "LLM_RATE_LIMITED", "user_id": user_key}
    )
    raise rate_limited(retry_after, "Too many questions in a short time. Try again in a minute.")
