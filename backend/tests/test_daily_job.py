"""CC-14 T7: scheduled daily job (AC-24.14 to AC-24.17)."""

import logging
import os
import uuid
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.audit import AuditEvent
from app.core.concurrency import IdempotencyKey
from app.core.config import get_core_settings
from app.core.enums import AuditAction
from app.jobs.daily import (
    DAILY_JOB_LOCK_KEY,
    JobConfigError,
    run_daily_job,
    seconds_until_next_run,
    should_catch_up,
)
from app.users.models import User

SEED_MILESTONE_RECIPIENTS = 11  # same baseline as tests/test_notifications.py (2026-11-28)
LUX = ZoneInfo("Europe/Luxembourg")
MEERA = "meera.iyer@northstar.test"


async def _user(db, email: str) -> User:
    user = await db.scalar(select(User).where(User.email == email))
    assert user is not None
    return user


async def _runs_by(db, actor: User) -> int:
    return await db.scalar(
        select(func.count(AuditEvent.id)).where(
            AuditEvent.action == AuditAction.REMINDERS_RUN, AuditEvent.actor_user_id == actor.id
        )
    )


async def test_ac_24_14_daily_job_runs_reminders_as_configured_actor(db_session):
    meera = await _user(db_session, MEERA)
    before = await _runs_by(db_session, meera)

    result = await run_daily_job(db_session, actor_email=MEERA)

    assert result is not None
    reminders = result.reminders
    assert reminders["run_date"] == date(2026, 11, 28)
    assert reminders["milestone_notifications"] + reminders["duplicates_skipped"] == SEED_MILESTONE_RECIPIENTS
    assert await _runs_by(db_session, meera) == before + 1


async def test_ac_24_15_second_run_same_day_creates_no_duplicates(db_session):
    await run_daily_job(db_session, actor_email=MEERA)
    second = await run_daily_job(db_session, actor_email=MEERA)
    assert second is not None
    assert second.reminders["milestone_notifications"] == 0
    assert second.reminders["emails_logged"] == 0


async def test_ac_24_14_actor_must_be_active_procurement_or_admin(db_session):
    with pytest.raises(JobConfigError, match="SCHEDULER_ACTOR_EMAIL"):
        await run_daily_job(db_session, actor_email="kavya.rao@northstar.test")
    with pytest.raises(JobConfigError, match="SCHEDULER_ACTOR_EMAIL"):
        await run_daily_job(db_session, actor_email="nobody@northstar.test")
    with pytest.raises(JobConfigError, match="SCHEDULER_ACTOR_EMAIL"):
        await run_daily_job(db_session, actor_email="")


def _key(actor: User, expires_at: datetime) -> IdempotencyKey:
    return IdempotencyKey(
        actor_user_id=actor.id,
        method="POST",
        path="/api/v1/test",
        idempotency_key=uuid.uuid4().hex,
        request_hash="0" * 64,
        status_code=201,
        response_body={},
        expires_at=expires_at,
    )


async def test_ac_24_16_expired_idempotency_keys_are_purged(db_session):
    meera = await _user(db_session, MEERA)
    now = datetime.now(UTC)  # frozen: 2026-11-28 09:00 UTC
    expired, live = _key(meera, now - timedelta(minutes=1)), _key(meera, now + timedelta(hours=1))
    db_session.add_all([expired, live])
    await db_session.flush()

    result = await run_daily_job(db_session, actor_email=MEERA)

    assert result is not None
    assert result.idempotency_keys_purged >= 1
    remaining = set(
        await db_session.scalars(select(IdempotencyKey.id).where(IdempotencyKey.id.in_([expired.id, live.id])))
    )
    assert remaining == {live.id}


async def test_ac_24_17_job_skips_when_another_runner_holds_the_lock(db_session, caplog):
    settings = get_core_settings()
    engine = create_async_engine(os.environ.get("TEST_DATABASE_URL") or settings.database_url)
    try:
        async with engine.connect() as other:
            await other.execute(select(func.pg_advisory_lock(DAILY_JOB_LOCK_KEY)))
            try:
                with caplog.at_level(logging.INFO, logger="app.jobs.daily"):
                    result = await run_daily_job(db_session, actor_email=MEERA)
            finally:
                await other.execute(select(func.pg_advisory_unlock(DAILY_JOB_LOCK_KEY)))
    finally:
        await engine.dispose()

    assert result is None
    assert any("skipped" in r.getMessage().lower() for r in caplog.records)


@pytest.mark.parametrize(
    ("now_local", "expected_seconds"),
    [
        (datetime(2026, 11, 28, 5, 0, tzinfo=LUX), 3600),  # later today
        (datetime(2026, 11, 28, 6, 0, tzinfo=LUX), 86400),  # exactly now: next day
        (datetime(2026, 11, 28, 7, 30, tzinfo=LUX), 81000),  # tomorrow 06:00
    ],
)
def test_seconds_until_next_run(now_local, expected_seconds):
    assert seconds_until_next_run(now_local, time(6, 0)) == expected_seconds


def test_seconds_until_next_run_across_dst_change():
    # 25 Oct 2026: clocks go back in Luxembourg, so 06:00 to 06:00 is 25 hours.
    now_local = datetime(2026, 10, 24, 6, 0, tzinfo=LUX)
    assert seconds_until_next_run(now_local, time(6, 0)) == 25 * 3600


@pytest.mark.parametrize(
    ("last_run", "now_local", "expected"),
    [
        (None, datetime(2026, 11, 28, 7, 0, tzinfo=LUX), True),  # never ran, past run time
        (date(2026, 11, 27), datetime(2026, 11, 28, 7, 0, tzinfo=LUX), True),  # missed today
        (date(2026, 11, 28), datetime(2026, 11, 28, 7, 0, tzinfo=LUX), False),  # already ran
        (date(2026, 11, 27), datetime(2026, 11, 28, 5, 0, tzinfo=LUX), False),  # not due yet
    ],
)
def test_should_catch_up_after_a_missed_run(last_run, now_local, expected):
    assert should_catch_up(last_run, now_local, time(6, 0)) is expected


async def test_scheduler_logs_a_failed_run_and_keeps_going(caplog):
    from app.jobs.config import SchedulerSettings
    from app.jobs.scheduler import _run_once

    class _BrokenFactory:
        def __call__(self):
            raise ConnectionRefusedError("database down")

    settings = SchedulerSettings(_env_file=None, scheduler_actor_email=MEERA)
    with caplog.at_level(logging.ERROR, logger="app.jobs.scheduler"):
        await _run_once(_BrokenFactory(), settings, LUX, catch_up=False)  # must not raise
    assert any(r.getMessage() == "Daily job failed" and r.exc_info for r in caplog.records)


def test_scheduler_run_at_parses_hh_mm():
    from app.jobs.config import SchedulerSettings

    assert SchedulerSettings(_env_file=None, scheduler_run_at="07:15").scheduler_run_at == time(7, 15)
