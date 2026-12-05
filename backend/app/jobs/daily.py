"""Daily job: reminders and escalations, then housekeeping (CC-14 D5).

Run by the in-process scheduler (``app.jobs.scheduler``) or by hand / from cron:

    python -m app.jobs.daily
"""

import asyncio
import logging
import sys
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import delete, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import AuditEvent
from app.core.concurrency import IdempotencyKey
from app.core.enums import AuditAction, UserRole
from app.notifications import service as notification_service
from app.users.models import User

logger = logging.getLogger(__name__)

# Postgres advisory lock id for the daily job: only one worker or process runs it at a time.
DAILY_JOB_LOCK_KEY = 7_420_141_206
_ALLOWED_ACTOR_ROLES = (UserRole.PROCUREMENT, UserRole.ADMIN)


class JobConfigError(RuntimeError):
    """The job cannot run with the current configuration."""


@dataclass(frozen=True)
class DailyJobResult:
    reminders: dict[str, Any]
    idempotency_keys_purged: int


def seconds_until_next_run(now_local: datetime, run_at: time) -> float:
    """Seconds from ``now_local`` (tz-aware) to the next ``run_at`` wall-clock time.

    Compared in UTC so daylight-saving days count as 23 or 25 hours.
    """
    tz = now_local.tzinfo
    target = datetime.combine(now_local.date(), run_at, tzinfo=tz)
    if target <= now_local:
        target = datetime.combine(now_local.date() + timedelta(days=1), run_at, tzinfo=tz)
    return (target.astimezone(UTC) - now_local.astimezone(UTC)).total_seconds()


def should_catch_up(last_run: date | None, now_local: datetime, run_at: time) -> bool:
    """True when today's run time has passed and no run has happened today (e.g. after downtime)."""
    if now_local.time() < run_at:
        return False
    return last_run is None or last_run < now_local.date()


async def last_run_date(db: AsyncSession, tz: ZoneInfo) -> date | None:
    """Business date of the most recent reminders run (scheduled or manual)."""
    last = await db.scalar(
        select(func.max(AuditEvent.occurred_at)).where(AuditEvent.action == AuditAction.REMINDERS_RUN)
    )
    return last.astimezone(tz).date() if last else None


async def _load_actor(db: AsyncSession, actor_email: str) -> User:
    actor = None
    if actor_email.strip():
        actor = await db.scalar(
            select(User).where(func.lower(User.email) == actor_email.strip().lower(), User.active.is_(True))
        )
    if actor is None or actor.role not in _ALLOWED_ACTOR_ROLES:
        raise JobConfigError(
            "SCHEDULER_ACTOR_EMAIL must name an active PROCUREMENT or ADMIN user."
        )
    return actor


async def run_daily_job(db: AsyncSession, *, actor_email: str) -> DailyJobResult | None:
    """Run reminders and purge expired idempotency keys in one transaction.

    Returns None (and logs) when another runner holds the lock. The lock is transaction-scoped,
    so it is released on commit or rollback.
    """
    locked = await db.scalar(
        text("SELECT pg_try_advisory_xact_lock(:key)"), {"key": DAILY_JOB_LOCK_KEY}
    )
    if not locked:
        logger.info("Daily job skipped: another runner holds the lock")
        return None

    actor = await _load_actor(db, actor_email)
    logger.info("Daily job started", extra={"actor_email": actor.email})

    reminders = await notification_service.run_reminders(db, actor)
    purged = await db.execute(
        delete(IdempotencyKey).where(IdempotencyKey.expires_at < datetime.now(UTC))
    )
    purged_count = purged.rowcount or 0
    await db.commit()

    logger.info(
        "Daily job finished",
        extra={
            "run_date": reminders["run_date"].isoformat(),
            "milestone_notifications": reminders["milestone_notifications"],
            "escalation_notifications": reminders["escalation_notifications"],
            "emails_logged": reminders["emails_logged"],
            "duplicates_skipped": reminders["duplicates_skipped"],
            "idempotency_keys_purged": purged_count,
        },
    )
    return DailyJobResult(reminders=reminders, idempotency_keys_purged=purged_count)


async def _main() -> int:
    from app.core.config import get_core_settings
    from app.core.database import AsyncSessionLocal, engine
    from app.core.observability import configure_logging
    from app.jobs.config import get_scheduler_settings

    core = get_core_settings()
    configure_logging(core.log_level, core.log_format)
    try:
        async with AsyncSessionLocal() as db:
            result = await run_daily_job(db, actor_email=get_scheduler_settings().scheduler_actor_email)
    except JobConfigError as exc:
        logger.error("Daily job not run: %s", exc)
        return 2
    except Exception:
        logger.exception("Daily job failed")
        return 1
    finally:
        await engine.dispose()
    return 0 if result is not None else 3


if __name__ == "__main__":
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    sys.exit(asyncio.run(_main()))
