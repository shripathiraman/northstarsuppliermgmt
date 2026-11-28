"""Pytest fixtures providing savepoint-isolated DB sessions."""

from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from freezegun import freeze_time
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session

from app.auth.security import create_access_token
from app.config import get_settings
from app.db.session import get_db
from app.main import app
from app.models.user import User


@pytest.fixture(autouse=True)
def frozen_clock():
    """Freeze business clock to the seed baseline (2026-11-28 10:00 CET)."""
    with freeze_time("2026-11-28 09:00:00+00:00"):
        yield


@pytest.fixture()
def db_session() -> Generator[Session]:
    """Run each test inside a rolled-back outer DB transaction with savepoints."""
    settings = get_settings()
    engine = create_engine(
        settings.database_url,
        connect_args={"options": f"-csearch_path={settings.db_schema},public"},
    )
    connection = engine.connect()
    outer_tx = connection.begin()
    session = Session(bind=connection, join_transaction_mode="create_savepoint")

    @event.listens_for(session, "after_transaction_end")
    def _restart_savepoint(sess, trans):
        if trans.nested and not trans._parent.nested:
            sess.begin_nested()

    try:
        yield session
    finally:
        session.close()
        outer_tx.rollback()
        connection.close()
        engine.dispose()


@pytest.fixture()
def client(db_session: Session) -> Generator[TestClient]:
    """FastAPI TestClient wired to the rolled-back DB session."""

    def _override_db():
        yield db_session

    app.dependency_overrides[get_db] = _override_db
    with TestClient(app) as tc:
        yield tc
    app.dependency_overrides.clear()


@pytest.fixture()
def auth_headers(db_session: Session):
    """Helper returning Authorization headers for any seeded user by email."""

    def _for(email: str) -> dict[str, str]:
        user = db_session.scalar(select(User).where(User.email == email))
        assert user is not None, f"Seed user not found: {email}"
        token, _ = create_access_token(user.id, user.role.value)
        return {"Authorization": f"Bearer {token}"}

    return _for
