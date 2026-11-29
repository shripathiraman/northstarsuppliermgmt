"""Tests for US-12 / CC-03: in-app notifications and simulated email log."""

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.notifications.models import EmailLog, Notification
from app.users.models import User


async def _user(db_session, email: str) -> User:
    user = await db_session.scalar(select(User).where(User.email == email))
    assert user is not None
    return user


async def test_ac_12_3_dedupe_key_unique_per_user(db_session):
    """AC-12.3 (T0): (user_id, dedupe_key) is unique in notifications and email_log."""
    meera = await _user(db_session, "meera.iyer@northstar.test")

    db_session.add(
        Notification(user_id=meera.id, event_type="ESCALATION", title="t", body="b", dedupe_key="k1")
    )
    db_session.add(
        EmailLog(
            to_user_id=meera.id,
            to_email=meera.email,
            subject="s",
            body_preview="b",
            event_type="ESCALATION",
            dedupe_key="k1",
        )
    )
    await db_session.flush()
    stored = await db_session.scalar(select(Notification).where(Notification.dedupe_key == "k1"))
    assert stored.version == 1 and stored.read_at is None
    email = await db_session.scalar(select(EmailLog).where(EmailLog.dedupe_key == "k1"))
    assert email.status == "SIMULATED"

    nested = await db_session.begin_nested()
    db_session.add(
        Notification(user_id=meera.id, event_type="ESCALATION", title="t", body="b", dedupe_key="k1")
    )
    with pytest.raises(IntegrityError):
        await db_session.flush()
    await nested.rollback()
