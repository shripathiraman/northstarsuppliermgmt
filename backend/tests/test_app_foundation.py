import asyncio
import json
import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

import jwt
from pydantic import ValidationError

from backend.app.auth.dependencies import (
    get_current_user,
    get_db_session,
    require_role,
)
from backend.app.auth.passwords import hash_password, verify_password
from backend.app.auth.tokens import decode_access_token
from backend.app.auth.visibility import visible_contracts
from backend.app.config import require_jwt_secret_key
from backend.app.errors import ApiError
from backend.app.main import app
from backend.app.models.user import User
from backend.app.schemas.auth import UserRole
from backend.app.schemas.common import RequestModel
from backend.app.schemas.errors import ErrorDetail
from sqlalchemy import Column, Uuid, table


async def asgi_request(
    method: str,
    path: str,
    body: dict[str, object] | None = None,
    headers: list[tuple[bytes, bytes]] | None = None,
) -> tuple[int, dict[str, object]]:
    messages: list[dict[str, object]] = []
    request_body = json.dumps(body).encode("utf-8") if body is not None else b""

    async def receive() -> dict[str, object]:
        return {
            "type": "http.request",
            "body": request_body,
            "more_body": False,
        }

    async def send(message: dict[str, object]) -> None:
        messages.append(message)

    await app(
        {
            "type": "http",
            "asgi": {"version": "3.0", "spec_version": "2.3"},
            "http_version": "1.1",
            "method": method,
            "scheme": "http",
            "path": path,
            "raw_path": path.encode("ascii"),
            "query_string": b"",
            "root_path": "",
            "headers": headers or [],
            "client": ("test-client", 1234),
            "server": ("test-server", 80),
        },
        receive,
        send,
    )

    response_start = next(message for message in messages if message["type"] == "http.response.start")
    response_body = b"".join(
        message.get("body", b"")
        for message in messages
        if message["type"] == "http.response.body"
    )
    return response_start["status"], json.loads(response_body)


async def asgi_get(path: str) -> tuple[int, dict[str, object]]:
    return await asgi_request("GET", path)


class AppFoundationTests(unittest.TestCase):
    def test_health_route_is_live(self) -> None:
        status, body = asyncio.run(asgi_get("/health"))

        self.assertEqual(status, 200, body)
        self.assertEqual(body, {"status": "ok"})

    def test_http_errors_use_shared_error_shape(self) -> None:
        status, body = asyncio.run(asgi_get("/api/v1/unknown"))

        self.assertEqual(status, 404)
        self.assertEqual(
            body,
            {
                "error": {
                    "code": "NOT_FOUND",
                    "message": "The requested resource was not found.",
                    "details": [],
                }
            },
        )

    def test_request_models_reject_unknown_fields(self) -> None:
        with self.assertRaises(ValidationError):
            RequestModel.model_validate({"unexpected": "value"})

    def test_login_returns_one_hour_token(self) -> None:
        user = self.make_user()
        session = SimpleNamespace(
            scalar=lambda _statement: user,
        )
        app.dependency_overrides[get_db_session] = lambda: session
        try:
            status, body = asyncio.run(
                asgi_request(
                    "POST",
                    "/api/v1/auth/login",
                    {"email": user.email, "password": "secret-password"},
                    [(b"content-type", b"application/json")],
                )
            )
        finally:
            app.dependency_overrides.clear()

        self.assertEqual(status, 200, body)
        self.assertEqual(body["expires_in"], 3600)
        self.assertEqual(decode_access_token(body["access_token"]), user.id)
        claims = jwt.decode(
            body["access_token"],
            require_jwt_secret_key(),
            algorithms=["HS256"],
        )
        self.assertEqual(claims["exp"] - claims["iat"], 3600)

    def test_login_errors_do_not_reveal_if_email_exists(self) -> None:
        user = self.make_user()
        existing_session = SimpleNamespace(scalar=lambda _statement: user)
        app.dependency_overrides[get_db_session] = lambda: existing_session
        try:
            wrong_password = asyncio.run(
                asgi_request(
                    "POST",
                    "/api/v1/auth/login",
                    {"email": user.email, "password": "wrong-password"},
                    [(b"content-type", b"application/json")],
                )
            )
        finally:
            app.dependency_overrides.clear()

        missing_session = SimpleNamespace(scalar=lambda _statement: None)
        app.dependency_overrides[get_db_session] = lambda: missing_session
        try:
            unknown_email = asyncio.run(
                asgi_request(
                    "POST",
                    "/api/v1/auth/login",
                    {"email": "unknown@northstar.test", "password": "wrong-password"},
                    [(b"content-type", b"application/json")],
                )
            )
        finally:
            app.dependency_overrides.clear()

        self.assertEqual(wrong_password, unknown_email)
        self.assertEqual(wrong_password[0], 401)

    def test_protected_routes_reject_missing_bearer_token(self) -> None:
        session = SimpleNamespace(scalar=lambda _statement: None)
        app.dependency_overrides[get_db_session] = lambda: session
        try:
            status, body = asyncio.run(asgi_get("/api/v1/auth/me"))
        finally:
            app.dependency_overrides.clear()

        self.assertEqual(status, 401)
        self.assertEqual(body["error"]["code"], "UNAUTHORIZED")

    def test_protected_routes_reject_expired_token(self) -> None:
        expired_token = jwt.encode(
            {
                "sub": str(uuid4()),
                "exp": datetime.now(timezone.utc) - timedelta(seconds=1),
            },
            require_jwt_secret_key(),
            algorithm="HS256",
        )
        session = SimpleNamespace(scalar=lambda _statement: None)
        app.dependency_overrides[get_db_session] = lambda: session
        try:
            status, body = asyncio.run(
                asgi_request(
                    "GET",
                    "/api/v1/auth/me",
                    headers=[
                        (
                            b"authorization",
                            f"Bearer {expired_token}".encode("ascii"),
                        )
                    ],
                )
            )
        finally:
            app.dependency_overrides.clear()

        self.assertEqual(status, 401)
        self.assertEqual(body["error"]["code"], "UNAUTHORIZED")

    def test_role_guard_blocks_non_write_roles(self) -> None:
        guard = require_role(UserRole.PROCUREMENT, UserRole.ADMIN)

        with self.assertRaises(ApiError) as raised:
            asyncio.run(guard(SimpleNamespace(role=UserRole.FINANCE.value)))

        self.assertEqual(raised.exception.status_code, 403)

    def test_supplier_write_endpoint_returns_403_for_finance(self) -> None:
        user = self.make_user()
        user.role = UserRole.FINANCE.value
        app.dependency_overrides[get_current_user] = lambda: user
        app.dependency_overrides[get_db_session] = lambda: SimpleNamespace()
        try:
            status, body = asyncio.run(
                asgi_request(
                    "POST",
                    "/api/v1/suppliers",
                    {"name": "Blocked Supplier", "country": "LU", "category": "Test"},
                    [(b"content-type", b"application/json")],
                )
            )
        finally:
            app.dependency_overrides.clear()

        self.assertEqual(status, 403)
        self.assertEqual(body["error"]["code"], "FORBIDDEN")
        self.assertEqual(body["error"]["details"], [])

    def test_supplier_validation_returns_shared_422_shape(self) -> None:
        user = self.make_user()
        app.dependency_overrides[get_current_user] = lambda: user
        app.dependency_overrides[get_db_session] = lambda: SimpleNamespace()
        try:
            status, body = asyncio.run(
                asgi_request(
                    "POST",
                    "/api/v1/suppliers",
                    {"name": "Invalid Country", "country": "USA", "category": "Test"},
                    [(b"content-type", b"application/json")],
                )
            )
        finally:
            app.dependency_overrides.clear()

        self.assertEqual(status, 422)
        self.assertEqual(body["error"]["code"], "VALIDATION_ERROR")
        self.assertTrue(body["error"]["details"])

    def test_schema_incomplete_api_error_uses_shared_503_shape(self) -> None:
        user = self.make_user()
        app.dependency_overrides[get_current_user] = lambda: user
        app.dependency_overrides[get_db_session] = lambda: SimpleNamespace()
        error = ApiError(
            503,
            "DATABASE_SCHEMA_INCOMPLETE",
            "Required workspace database tables have not been created.",
            [
                ErrorDetail(
                    field="database_schema",
                    issue='Missing table "NorthStar"."contract_versions".',
                )
            ],
        )
        try:
            with patch(
                "backend.app.routers.workspace.require_database_tables",
                side_effect=error,
            ):
                status, body = asyncio.run(
                    asgi_get(f"/api/v1/contracts/{uuid4()}/versions")
                )
        finally:
            app.dependency_overrides.clear()

        self.assertEqual(status, 503)
        self.assertEqual(body["error"]["code"], "DATABASE_SCHEMA_INCOMPLETE")
        self.assertEqual(
            body["error"]["details"],
            [
                {
                    "field": "database_schema",
                    "issue": 'Missing table "NorthStar"."contract_versions".',
                }
            ],
        )

    def test_visibility_mode_all_returns_unfiltered_predicate(self) -> None:
        user = self.make_user()
        contracts = table(
            "contracts",
            Column("id", Uuid(as_uuid=True)),
        )

        predicate = visible_contracts(user, contracts)

        self.assertEqual(str(predicate.compile()).lower(), "true")

    def test_bcrypt_password_hash_verifies_and_rejects_long_inputs(self) -> None:
        encoded = hash_password("secret-password")

        self.assertTrue(verify_password("secret-password", encoded))
        self.assertFalse(verify_password("incorrect", encoded))
        self.assertFalse(verify_password("x" * 73, encoded))

    @staticmethod
    def make_user() -> User:
        return User(
            id=uuid4(),
            email="meera.iyer@northstar.test",
            full_name="Meera Iyer",
            role=UserRole.PROCUREMENT.value,
            department="Procurement",
            password_hash=hash_password("secret-password"),
            active=True,
        )

if __name__ == "__main__":
    unittest.main()
