"""Pytest fixtures providing savepoint-isolated async DB sessions and AsyncClient."""

import asyncio
import os
import sys
from collections.abc import AsyncGenerator

os.environ.setdefault("NORTHSTAR_DISABLE_FASTEMBED", "1")
# Never call Groq from pytest, even when backend/.env sets ANSWER_PROVIDER=groq.
os.environ["ANSWER_PROVIDER"] = "extractive"

import httpx
import pytest
from freezegun import freeze_time
from httpx import ASGITransport
from sqlalchemy import event, select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.auth.security import create_access_token
from app.core.config import get_core_settings
from app.core.database import get_db
from app.core.rate_limit import get_rate_limiter
from app.main import app
from app.users.models import User

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())


@pytest.fixture(autouse=True)
def reset_rate_limits():
    """CC-14: rate-limit counters are process-wide; start every test with none."""
    get_rate_limiter().reset()
    yield
    get_rate_limiter().reset()


@pytest.fixture(autouse=True)
def frozen_clock():
    """Freeze business clock to the seed baseline (2026-11-28 10:00 CET)."""
    with freeze_time("2026-11-28 09:00:00+00:00"):
        yield


@pytest.fixture()
async def db_session() -> AsyncGenerator[AsyncSession]:
    """Run each test inside a rolled-back outer DB transaction with savepoints."""
    settings = get_core_settings()
    test_db_url = os.environ.get("TEST_DATABASE_URL") or settings.database_url
    engine = create_async_engine(
        test_db_url,
        connect_args={"options": f"-csearch_path={settings.db_schema},public"},
    )
    connection = await engine.connect()
    outer_tx = await connection.begin()
    session = AsyncSession(
        bind=connection,
        join_transaction_mode="create_savepoint",
        expire_on_commit=False,
    )

    @event.listens_for(session.sync_session, "after_transaction_end")
    def _restart_savepoint(sess, trans):
        if trans.nested and not trans._parent.nested:
            sess.begin_nested()

    try:
        yield session
    finally:
        await session.close()
        await outer_tx.rollback()
        await connection.close()
        await engine.dispose()


@pytest.fixture()
async def client(db_session: AsyncSession) -> AsyncGenerator[httpx.AsyncClient]:
    """FastAPI httpx.AsyncClient wired to the rolled-back async DB session."""

    async def _override_db():
        yield db_session

    app.dependency_overrides[get_db] = _override_db
    async with httpx.AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as ac:
        yield ac
    app.dependency_overrides.clear()


@pytest.fixture()
async def auth_headers(db_session: AsyncSession):
    """Helper returning Authorization headers for any seeded user by email."""
    users = (await db_session.scalars(select(User))).all()
    by_email = {u.email: u for u in users}

    def _for(email: str) -> dict[str, str]:
        user = by_email.get(email)
        assert user is not None, f"Seed user not found: {email}"
        token, _ = create_access_token(user.id, user.role.value)
        return {"Authorization": f"Bearer {token}"}

    return _for
