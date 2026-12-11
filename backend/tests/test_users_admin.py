"""Tests for ADMIN-only User Management APIs."""

import uuid

from sqlalchemy import select

from app.core.audit import AuditEvent, format_activity_label
from app.core.enums import AuditAction, UserRole
from app.users.models import User


async def test_admin_users_requires_auth_and_admin_role(client, db_session, auth_headers):
    """Non-admin roles and unauthenticated callers are rejected from /api/v1/admin/users."""
    target = await db_session.scalar(select(User).where(User.email == "meera.iyer@northstar.test"))
    assert target is not None

    # Unauthenticated -> 401
    assert (await client.get("/api/v1/admin/users")).status_code == 401
    assert (await client.post("/api/v1/admin/users", json={})).status_code == 401
    assert (await client.get(f"/api/v1/admin/users/{target.id}")).status_code == 401
    assert (await client.patch(f"/api/v1/admin/users/{target.id}", json={})).status_code == 401

    # Non-admin roles -> 403 FORBIDDEN
    for email in (
        "meera.iyer@northstar.test",  # PROCUREMENT
        "daniel.weber@northstar.test",  # LEGAL
        "sofia.marques@northstar.test",  # FINANCE
        "tom.becker@northstar.test",  # BUSINESS_OWNER
    ):
        hdr = auth_headers(email)
        r_list = await client.get("/api/v1/admin/users", headers=hdr)
        assert r_list.status_code == 403
        assert r_list.json()["error"]["code"] == "FORBIDDEN"

        r_get = await client.get(f"/api/v1/admin/users/{target.id}", headers=hdr)
        assert r_get.status_code == 403

        r_post = await client.post(
            "/api/v1/admin/users",
            json={
                "full_name": "Blocked User",
                "email": "blocked@northstar.test",
                "role": "BUSINESS_OWNER",
                "password": "Password#123",
            },
            headers=hdr,
        )
        assert r_post.status_code == 403

        r_patch = await client.patch(
            f"/api/v1/admin/users/{target.id}",
            json={"department": "Ops"},
            headers=hdr,
        )
        assert r_patch.status_code == 403

    # Existing active-user lookup endpoint remains accessible to non-admins
    r_lookup = await client.get("/api/v1/users/lookup", headers=auth_headers("meera.iyer@northstar.test"))
    assert r_lookup.status_code == 200


async def test_admin_create_search_filter_and_duplicate_email(client, db_session, auth_headers):
    """ADMIN can list, search, filter, paginate, and create users with case-insensitive email uniqueness."""
    admin_hdr = auth_headers("admin@northstar.test")

    # List seeded users & ensure password_hash is never exposed
    r_list = await client.get("/api/v1/admin/users?size=100", headers=admin_hdr)
    assert r_list.status_code == 200
    body = r_list.json()
    assert body["total"] >= 8
    emails = {item["email"] for item in body["items"]}
    assert "admin@northstar.test" in emails
    assert "meera.iyer@northstar.test" in emails
    assert all("password_hash" not in item for item in body["items"])

    # Create active user (mixed-case email normalized to lowercase)
    r_create = await client.post(
        "/api/v1/admin/users",
        json={
            "full_name": "  Priya Nair  ",
            "email": "Priya.Nair@Northstar.test",
            "role": "FINANCE",
            "department": "  FP&A  ",
            "password": "Northstar#User2026",
            "active": True,
        },
        headers=admin_hdr,
    )
    assert r_create.status_code == 201
    created = r_create.json()
    assert created["full_name"] == "Priya Nair"
    assert created["email"] == "priya.nair@northstar.test"
    assert created["role"] == "FINANCE"
    assert created["department"] == "FP&A"
    assert created["active"] is True
    assert "password_hash" not in created

    # Audit event USER_CREATED recorded
    created_ev = await db_session.scalar(
        select(AuditEvent).where(
            AuditEvent.entity_type == "USER",
            AuditEvent.entity_id == uuid.UUID(created["id"]),
            AuditEvent.action == AuditAction.USER_CREATED,
        )
    )
    assert created_ev is not None
    assert "priya.nair@northstar.test" in format_activity_label(created_ev)

    # Newly created active user can sign in
    r_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "PRIYA.NAIR@northstar.test", "password": "Northstar#User2026"},
    )
    assert r_login.status_code == 200
    assert r_login.json()["user"]["id"] == created["id"]

    # Create inactive user
    r_inactive = await client.post(
        "/api/v1/admin/users",
        json={
            "full_name": "Liam Carter",
            "email": "liam.carter@northstar.test",
            "role": "SECURITY",
            "department": "",
            "password": "Northstar#User2026",
            "active": False,
        },
        headers=admin_hdr,
    )
    assert r_inactive.status_code == 201
    inactive_user = r_inactive.json()
    assert inactive_user["active"] is False
    assert inactive_user["department"] is None

    # Inactive user cannot sign in and is excluded from GET /api/v1/users/lookup
    assert (
        (await client.post(
            "/api/v1/auth/login",
            json={"email": "liam.carter@northstar.test", "password": "Northstar#User2026"},
        )).status_code
        == 401
    )
    lookup_names = {
        u["full_name"]
        for u in (await client.get("/api/v1/users/lookup", headers=admin_hdr)).json()
    }
    assert "Priya Nair" in lookup_names
    assert "Liam Carter" not in lookup_names

    # Search by name / department / email + filters
    r_q = await client.get("/api/v1/admin/users?q=FP%26A&role=FINANCE&active=true", headers=admin_hdr)
    assert r_q.status_code == 200
    assert [u["email"] for u in r_q.json()["items"]] == ["priya.nair@northstar.test"]

    r_inact_filter = await client.get("/api/v1/admin/users?q=liam&active=false", headers=admin_hdr)
    assert r_inact_filter.status_code == 200
    assert [u["email"] for u in r_inact_filter.json()["items"]] == ["liam.carter@northstar.test"]

    # LIKE wildcard characters treated literally
    r_pct = await client.get("/api/v1/admin/users?q=%25", headers=admin_hdr)
    assert r_pct.status_code == 200
    assert r_pct.json()["total"] == 0

    # Pagination
    r_p1 = await client.get("/api/v1/admin/users?page=1&size=2", headers=admin_hdr)
    r_p2 = await client.get("/api/v1/admin/users?page=2&size=2", headers=admin_hdr)
    assert r_p1.status_code == 200 and r_p2.status_code == 200
    assert len(r_p1.json()["items"]) == 2
    assert len(r_p2.json()["items"]) == 2
    p1_ids = {u["id"] for u in r_p1.json()["items"]}
    p2_ids = {u["id"] for u in r_p2.json()["items"]}
    assert p1_ids.isdisjoint(p2_ids)

    # Case-insensitive duplicate email -> 409 USER_EMAIL_DUPLICATE
    r_dup = await client.post(
        "/api/v1/admin/users",
        json={
            "full_name": "Duplicate Priya",
            "email": "priya.nair@NORTHSTAR.TEST",
            "role": "BUSINESS_OWNER",
            "password": "Northstar#User2026",
        },
        headers=admin_hdr,
    )
    assert r_dup.status_code == 409
    assert r_dup.json()["error"]["code"] == "USER_EMAIL_DUPLICATE"

    # Validation failures -> 422 VALIDATION_ERROR
    r_bad = await client.post(
        "/api/v1/admin/users",
        json={
            "full_name": "A",
            "email": "not-an-email",
            "role": "BUSINESS_OWNER",
            "password": "short",
        },
        headers=admin_hdr,
    )
    assert r_bad.status_code == 422
    assert r_bad.json()["error"]["code"] == "VALIDATION_ERROR"


async def test_admin_update_user_password_audit_and_self_guardrails(client, db_session, auth_headers):
    """ADMIN can edit users, reset password, toggle active, and cannot self-deactivate/self-demote."""
    admin = await db_session.scalar(select(User).where(User.email == "admin@northstar.test"))
    assert admin is not None
    admin_hdr = auth_headers("admin@northstar.test")

    # Unknown ID -> 404 USER_NOT_FOUND
    missing_id = uuid.uuid4()
    r_missing = await client.get(f"/api/v1/admin/users/{missing_id}", headers=admin_hdr)
    assert r_missing.status_code == 404
    assert r_missing.json()["error"]["code"] == "USER_NOT_FOUND"

    # Create a user to edit
    r_create = await client.post(
        "/api/v1/admin/users",
        json={
            "full_name": "Elena Novak",
            "email": "elena.novak@northstar.test",
            "role": "BUSINESS_OWNER",
            "department": "Operations",
            "password": "InitialPass#2026",
            "active": True,
        },
        headers=admin_hdr,
    )
    assert r_create.status_code == 201
    user_id = r_create.json()["id"]

    # Log in with initial password to obtain a token
    token_before = (await client.post(
        "/api/v1/auth/login",
        json={"email": "elena.novak@northstar.test", "password": "InitialPass#2026"},
    )).json()["access_token"]

    # Update profile, role, clear department, and reset password
    user_ver = r_create.json()["version"]
    r_patch = await client.patch(
        f"/api/v1/admin/users/{user_id}",
        json={
            "full_name": "Elena Novak-Kralj",
            "role": UserRole.LEGAL.value,
            "department": "",
            "password": "UpdatedPass#2026",
        },
        headers={**admin_hdr, "If-Match": f'"{user_ver}"'},
    )
    assert r_patch.status_code == 200
    updated = r_patch.json()
    assert updated["full_name"] == "Elena Novak-Kralj"
    assert updated["role"] == "LEGAL"
    assert updated["department"] is None

    # Old password fails, new password succeeds
    assert (
        (await client.post(
            "/api/v1/auth/login",
            json={"email": "elena.novak@northstar.test", "password": "InitialPass#2026"},
        )).status_code
        == 401
    )
    assert (
        (await client.post(
            "/api/v1/auth/login",
            json={"email": "elena.novak@northstar.test", "password": "UpdatedPass#2026"},
        )).status_code
        == 200
    )

    # Audit event recorded without leaking password
    upd_ev = await db_session.scalar(
        select(AuditEvent).where(
            AuditEvent.entity_type == "USER",
            AuditEvent.entity_id == uuid.UUID(user_id),
            AuditEvent.action == AuditAction.USER_UPDATED,
        )
    )
    assert upd_ev is not None
    assert "password" in upd_ev.details["changed_fields"]
    assert "UpdatedPass#2026" not in str(upd_ev.details)
    assert "User updated" in format_activity_label(upd_ev)

    # Email conflict on update -> 409 USER_EMAIL_DUPLICATE
    user_ver = updated["version"]
    r_dup = await client.patch(
        f"/api/v1/admin/users/{user_id}",
        json={"email": "MEERA.IYER@northstar.test"},
        headers={**admin_hdr, "If-Match": f'"{user_ver}"'},
    )
    assert r_dup.status_code == 409
    assert r_dup.json()["error"]["code"] == "USER_EMAIL_DUPLICATE"

    # Explicit null on non-nullable fields -> 422 VALIDATION_ERROR
    r_null = await client.patch(
        f"/api/v1/admin/users/{user_id}",
        json={"full_name": None},
        headers={**admin_hdr, "If-Match": f'"{user_ver}"'},
    )
    assert r_null.status_code == 422
    assert r_null.json()["error"]["code"] == "VALIDATION_ERROR"

    # Deactivating user invalidates existing session token immediately
    r_deact = await client.patch(
        f"/api/v1/admin/users/{user_id}",
        json={"active": False},
        headers={**admin_hdr, "If-Match": f'"{user_ver}"'},
    )
    assert r_deact.status_code == 200
    assert r_deact.json()["active"] is False
    assert (
        (await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token_before}"})).status_code
        == 401
    )

    # Self-deactivation and self-demotion guardrails -> 409
    admin_ver = (await client.get(f"/api/v1/admin/users/{admin.id}", headers=admin_hdr)).json()["version"]
    r_self_deact = await client.patch(
        f"/api/v1/admin/users/{admin.id}",
        json={"active": False},
        headers={**admin_hdr, "If-Match": f'"{admin_ver}"'},
    )
    assert r_self_deact.status_code == 409
    assert r_self_deact.json()["error"]["code"] == "SELF_DEACTIVATION_FORBIDDEN"

    r_self_demote = await client.patch(
        f"/api/v1/admin/users/{admin.id}",
        json={"role": "PROCUREMENT"},
        headers={**admin_hdr, "If-Match": f'"{admin_ver}"'},
    )
    assert r_self_demote.status_code == 409
    assert r_self_demote.json()["error"]["code"] == "SELF_ROLE_CHANGE_FORBIDDEN"


async def test_email_format_validation_across_endpoints(client, auth_headers):
    """All email fields enforce format and return clean 422 VALIDATION_ERROR messages."""
    admin_hdr = auth_headers("admin@northstar.test")
    meera_hdr = auth_headers("meera.iyer@northstar.test")

    invalid_emails = [
        "not-an-email",
        "user@nodot",
        "   ",
        "bad email@northstar.test",
        f"{'a' * 250}@northstar.test",
    ]

    # 1. POST /api/v1/auth/login
    for bad in invalid_emails:
        r_login = await client.post(
            "/api/v1/auth/login",
            json={"email": bad, "password": "Northstar#2026"},
        )
        assert r_login.status_code == 422
        err = r_login.json()["error"]
        assert err["code"] == "VALIDATION_ERROR"
        assert "Value error" not in err["message"]
        assert err["details"][0]["field"] == "email"

    # 2. POST & PATCH /api/v1/suppliers
    for bad in ("user@nodot", "bad email@supplier.test"):
        r_sup = await client.post(
            "/api/v1/suppliers",
            json={
                "name": "Email Test Supplier",
                "country": "LU",
                "category": "IT",
                "contact_email": bad,
            },
            headers=meera_hdr,
        )
        assert r_sup.status_code == 422
        assert r_sup.json()["error"]["code"] == "VALIDATION_ERROR"
        assert r_sup.json()["error"]["details"][0]["field"] == "contact_email"
        assert "Value error" not in r_sup.json()["error"]["message"]

    r_sup_ok = await client.post(
        "/api/v1/suppliers",
        json={
            "name": "Email Valid Supplier",
            "country": "LU",
            "category": "IT",
            "contact_email": "  contracts@valid-sup.test  ",
        },
        headers=meera_hdr,
    )
    assert r_sup_ok.status_code == 201
    sup_id = r_sup_ok.json()["id"]
    assert r_sup_ok.json()["contact_email"] == "contracts@valid-sup.test"

    r_sup_patch_bad = await client.patch(
        f"/api/v1/suppliers/{sup_id}",
        json={"contact_email": "invalid-domain@nodot"},
        headers=meera_hdr,
    )
    assert r_sup_patch_bad.status_code == 422
    assert r_sup_patch_bad.json()["error"]["details"][0]["field"] == "contact_email"

    # 3. POST & PATCH /api/v1/admin/users
    r_user_bad = await client.post(
        "/api/v1/admin/users",
        json={
            "full_name": "Bad Email User",
            "email": "user@nodot",
            "role": "BUSINESS_OWNER",
            "password": "Northstar#2026",
        },
        headers=admin_hdr,
    )
    assert r_user_bad.status_code == 422
    assert r_user_bad.json()["error"]["details"][0]["field"] == "email"
    assert "Value error" not in r_user_bad.json()["error"]["message"]

    meera = (await client.get("/api/v1/admin/users?q=meera.iyer", headers=admin_hdr)).json()["items"][0]
    r_user_patch_bad = await client.patch(
        f"/api/v1/admin/users/{meera['id']}",
        json={"email": "meera@.northstar.test"},
        headers=admin_hdr,
    )
    assert r_user_patch_bad.status_code == 422
    assert r_user_patch_bad.json()["error"]["details"][0]["field"] == "email"


async def test_ac_11_16_user_lookup_returns_active_users_without_email(client, auth_headers):
    hdr = auth_headers("meera.iyer@northstar.test")
    r = await client.get("/api/v1/users/lookup", headers=hdr)
    assert r.status_code == 200
    users = r.json()
    assert users, "seeded active users expected"
    for u in users:
        assert set(u) == {"id", "full_name", "role", "department"}
    names = [u["full_name"] for u in users]
    assert names == sorted(names)

    r_legal = await client.get("/api/v1/users/lookup?role=LEGAL", headers=hdr)
    assert r_legal.status_code == 200
    assert r_legal.json()
    assert {u["role"] for u in r_legal.json()} == {UserRole.LEGAL.value}


async def test_ac_11_17_old_users_path_is_gone_and_lookup_needs_a_token(client, auth_headers):
    hdr = auth_headers("meera.iyer@northstar.test")
    assert (await client.get("/api/v1/users", headers=hdr)).status_code == 404
    assert (await client.get("/api/v1/users/lookup")).status_code == 401
