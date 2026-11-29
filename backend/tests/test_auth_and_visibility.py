"""Tests for US-1 (Auth, JWT expiry, and VISIBILITY_MODE ALL vs SCOPED)."""

from freezegun import freeze_time
from sqlalchemy import select

from app.auth.config import AuthSettings, get_auth_settings
from app.contracts.models import Contract, ContractVersion


async def test_login_success_and_15min_expiry(client):
    """AC-1.1: Valid sign-in returns 15-minute (900s) bearer JWT and user summary."""
    resp = await client.post(
        "/api/v1/auth/login",
        json={"email": "meera.iyer@northstar.test", "password": "Northstar#2026"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == 900
    assert body["user"]["full_name"] == "Meera Iyer"
    assert body["user"]["role"] == "PROCUREMENT"

    me = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {body['access_token']}"},
    )
    assert me.status_code == 200
    assert me.json()["email"] == "meera.iyer@northstar.test"


async def test_login_wrong_password_and_unknown_email(client):
    """AC-1.4: Wrong password or unknown email returns generic 401 UNAUTHORIZED."""
    r1 = await client.post(
        "/api/v1/auth/login",
        json={"email": "meera.iyer@northstar.test", "password": "wrong"},
    )
    r2 = await client.post(
        "/api/v1/auth/login",
        json={"email": "nobody@northstar.test", "password": "wrong"},
    )
    assert r1.status_code == 401
    assert r2.status_code == 401
    assert r1.json()["error"]["code"] == "UNAUTHORIZED"
    assert r1.json()["error"]["message"] == r2.json()["error"]["message"]


async def test_expired_jwt_rejected(client):
    """AC-1.5: Token older than 15 minutes returns 401 UNAUTHORIZED."""
    with freeze_time("2026-11-28 09:00:00+00:00"):
        login = await client.post(
            "/api/v1/auth/login",
            json={"email": "meera.iyer@northstar.test", "password": "Northstar#2026"},
        )
        token = login.json()["access_token"]

    with freeze_time("2026-11-28 09:16:00+00:00"):
        resp = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert resp.status_code == 401
        assert resp.json()["error"]["code"] == "UNAUTHORIZED"


async def test_missing_token_rejected(client):
    """AC-1.7: Protected endpoints return 401 without Bearer token."""
    for path in ("/api/v1/auth/me", "/api/v1/workspace/summary", "/api/v1/contracts", "/api/v1/suppliers"):
        resp = await client.get(path)
        assert resp.status_code == 401
        assert resp.json()["error"]["code"] == "UNAUTHORIZED"


async def test_visibility_mode_all_shows_all_contracts(client, db_session, auth_headers, monkeypatch):
    """AC-1.8: Under VISIBILITY_MODE=ALL, users see all non-confidential contracts (plus assigned confidential)."""
    monkeypatch.setattr(get_auth_settings(), "visibility_mode", "ALL")
    c5 = await db_session.scalar(select(Contract).where(Contract.contract_ref == "NS-2026-0005"))
    assert c5 is not None

    expected_totals = {
        "daniel.weber@northstar.test": 7,
        "nina.patel@northstar.test": 8,
    }
    for email, exp_total in expected_totals.items():
        listed = await client.get("/api/v1/contracts", headers=auth_headers(email))
        assert listed.status_code == 200
        assert listed.json()["total"] == exp_total

        detail = await client.get(f"/api/v1/contracts/{c5.id}", headers=auth_headers(email))
        assert detail.status_code == 200


async def test_visibility_mode_scoped_counts_and_404(client, db_session, auth_headers, monkeypatch):
    """AC-1.2, AC-1.6, AC-1.9, AC-4.8: SCOPED mode enforces personal visibility and ignores query overrides."""
    settings = get_auth_settings()
    monkeypatch.setattr(settings, "visibility_mode", "SCOPED")

    c5 = await db_session.scalar(select(Contract).where(Contract.contract_ref == "NS-2026-0005"))
    assert c5 is not None

    expected = {
        "meera.iyer@northstar.test": (7, 3, 2, 2),
        "daniel.weber@northstar.test": (2, 1, 2, 1),
        "sofia.marques@northstar.test": (3, 2, 2, 0),
        "lucas.klein@northstar.test": (1, 1, 1, 0),
        "kavya.rao@northstar.test": (5, 3, 0, 1),
        "tom.becker@northstar.test": (3, 0, 0, 1),
        "nina.patel@northstar.test": (1, 0, 1, 0),
        "admin@northstar.test": (8, 3, 0, 2),
    }

    for email, (vis, due, await_me, risk) in expected.items():
        hdr = auth_headers(email)
        summary = await client.get("/api/v1/workspace/summary", headers=hdr)
        assert summary.status_code == 200
        s = summary.json()
        assert (s["due_soon"], s["awaiting_me"], s["at_risk"]) == (due, await_me, risk)

        lst = await client.get("/api/v1/contracts?visibility=ALL", headers=hdr)
        assert lst.status_code == 200
        assert lst.json()["total"] == vis

    # AC-1.6 & AC-6.7: Daniel cannot see C5 detail or file under SCOPED
    daniel_hdr = auth_headers("daniel.weber@northstar.test")
    r_detail = await client.get(f"/api/v1/contracts/{c5.id}", headers=daniel_hdr)
    assert r_detail.status_code == 404
    assert r_detail.json()["error"]["code"] == "CONTRACT_NOT_FOUND"

    c5_ver_id = await db_session.scalar(select(ContractVersion.id).where(ContractVersion.contract_id == c5.id).order_by(ContractVersion.version_no.desc()).limit(1))
    r_file = await client.get(f"/api/v1/contracts/{c5.id}/versions/{c5_ver_id}/file", headers=daniel_hdr)
    assert r_file.status_code == 404
    assert r_file.json()["error"]["code"] == "CONTRACT_NOT_FOUND"

    # AC-4.8: Daniel searching 'meridian' under SCOPED returns 0 results
    r_search = await client.get("/api/v1/contracts?q=meridian", headers=daniel_hdr)
    assert r_search.status_code == 200
    assert r_search.json()["total"] == 0


def test_visibility_mode_defaults_to_scoped(monkeypatch):
    """OD-9: AuthSettings falls back to SCOPED when VISIBILITY_MODE is unset."""
    monkeypatch.delenv("VISIBILITY_MODE", raising=False)
    settings = AuthSettings(_env_file=None, jwt_secret_key="test-secret")
    assert settings.visibility_mode == "SCOPED"
