"""In-process daily scheduler started from the app lifespan (CC-14 D5).

Every worker runs this loop; the advisory lock in ``run_daily_job`` makes sure only one of
them does the work. A failed run is logged and the loop carries on to the next day.
"""

import asyncio
import logging
from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.jobs.config import SchedulerSettings
from app.jobs.daily import last_run_date, run_daily_job, seconds_until_next_run, should_catch_up

logger = logging.getLogger(__name__)


async def _run_once(
    session_factory: async_sessionmaker[AsyncSession],
    settings: SchedulerSettings,
    tz: ZoneInfo,
    *,
    catch_up: bool,
) -> None:
    try:
        async with session_factory() as db:
            if catch_up:
                last = await last_run_date(db, tz)
                if not should_catch_up(last, datetime.now(tz), settings.scheduler_run_at):
                    return
                logger.warning("Daily job missed today's run; catching up now")
            await run_daily_job(db, actor_email=settings.scheduler_actor_email)
    except Exception:
        logger.exception("Daily job failed")


async def scheduler_loop(
    session_factory: async_sessionmaker[AsyncSession],
    settings: SchedulerSettings,
    business_timezone: str,
) -> None:
    """Catch up if today's run was missed, then run every day at SCHEDULER_RUN_AT."""
    tz = ZoneInfo(business_timezone)
    logger.info(
        "Scheduler started",
        extra={"run_at": settings.scheduler_run_at.isoformat(), "timezone": business_timezone},
    )
    await _run_once(session_factory, settings, tz, catch_up=True)
    while True:
        delay = seconds_until_next_run(datetime.now(tz), settings.scheduler_run_at)
        await asyncio.sleep(delay)
        await _run_once(session_factory, settings, tz, catch_up=False)
