"""Login brute-force protection and the security log (CC-14 D2, D3)."""

import logging

from app.core.rate_limit import RateLimiter, RateLimitSettings, rate_limited

LOGIN_WINDOW_SECONDS = 60

# Separate logger so operators can route security events (failed logins, throttling) on their own.
security_log = logging.getLogger("app.security")


def enforce_login_rate_limit(
    limiter: RateLimiter, limits: RateLimitSettings, *, email: str, client_ip: str
) -> None:
    """Count one attempt against the email and the client IP; raise 429 when either is over.

    Every attempt counts, successful or not, so a correct guess after the limit is still refused.
    The IP is ``request.client.host``: behind a proxy, run uvicorn with ``--proxy-headers`` and
    ``--forwarded-allow-ips`` so it is the real client, not the proxy.
    """
    limit = limits.login_attempts_per_minute
    for scope, key in (("email", email), ("ip", client_ip)):
        retry_after = limiter.hit(f"login-{scope}:{key}", limit=limit, window_seconds=LOGIN_WINDOW_SECONDS)
        if retry_after is not None:
            security_log.warning(
                "Login rate limit reached",
                extra={"event": "LOGIN_RATE_LIMITED", "limit_scope": scope, "email": email, "client_ip": client_ip},
            )
            raise rate_limited(retry_after, "Too many sign-in attempts. Try again in a minute.")


def log_failed_login(*, email: str, client_ip: str, user_found: bool) -> None:
    """Write a failed sign-in to the security log. Never logs the password."""
    security_log.warning(
        "Login failed",
        extra={"event": "LOGIN_FAILED", "email": email, "client_ip": client_ip, "user_found": user_found},
    )
