"""HTTP client for the Northstar MCP server with JWT login, 401 re-login, and error passthrough."""

import logging
import os
from typing import Any

import httpx

logger = logging.getLogger(__name__)


class NorthstarApiError(Exception):
    """Error raised when the Northstar REST API returns a non-2xx response."""

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        details: dict[str, Any] | None = None,
    ) -> None:
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details or {}
        super().__init__(f"[{code}] {message}")


def _extract_error(resp: httpx.Response) -> NorthstarApiError:
    try:
        payload = resp.json()
        err = payload.get("error") if isinstance(payload, dict) else None
        if isinstance(err, dict):
            return NorthstarApiError(
                status_code=resp.status_code,
                code=str(err.get("code") or f"HTTP_{resp.status_code}"),
                message=str(err.get("message") or resp.text),
                details=err.get("details") if isinstance(err.get("details"), dict) else None,
            )
    except Exception:
        logger.debug("Non-JSON error response from Northstar API", exc_info=True)
    return NorthstarApiError(
        status_code=resp.status_code,
        code=f"HTTP_{resp.status_code}",
        message=resp.text or f"HTTP {resp.status_code}",
    )


class NorthstarApiClient:
    """Async REST client authenticating as a single Northstar user via POST /auth/login."""

    def __init__(
        self,
        *,
        base_url: str | None = None,
        app_url: str | None = None,
        email: str | None = None,
        password: str | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        timeout: float = 15.0,
    ) -> None:
        self.base_url = (
            base_url or os.environ.get("NORTHSTAR_API_URL") or "http://127.0.0.1:8000/api/v1"
        ).rstrip("/")
        self.app_url = (
            app_url or os.environ.get("NORTHSTAR_APP_URL") or "http://127.0.0.1:5173"
        ).rstrip("/")
        self._email = email if email is not None else os.environ.get("NORTHSTAR_EMAIL", "")
        self._password = (
            password if password is not None else os.environ.get("NORTHSTAR_PASSWORD", "")
        )
        self._transport = transport
        self._timeout = timeout
        self._token: str | None = None

    def _client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            base_url=self.base_url,
            transport=self._transport,
            timeout=self._timeout,
        )

    async def login(self) -> str:
        """Authenticate against POST /auth/login and cache the access token."""
        if not self._email or not self._password:
            raise NorthstarApiError(
                401,
                "MCP_CREDENTIALS_MISSING",
                "NORTHSTAR_EMAIL and NORTHSTAR_PASSWORD must be configured.",
            )
        async with self._client() as client:
            resp = await client.post(
                "/auth/login",
                json={"email": self._email, "password": self._password},
                headers={"X-Northstar-Client": "mcp"},
            )
        if resp.status_code >= 400:
            raise _extract_error(resp)
        token = resp.json().get("access_token")
        if not token:
            raise NorthstarApiError(500, "LOGIN_FAILED", "No access_token returned from login.")
        self._token = token
        return token

    async def request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
        extra_headers: dict[str, str] | None = None,
    ) -> Any:
        """Perform an authenticated API call, re-logging in once on 401."""
        if self._token is None:
            await self.login()

        for attempt in range(2):
            headers = {
                "Authorization": f"Bearer {self._token}",
                "X-Northstar-Client": "mcp",
            }
            if extra_headers:
                headers.update(extra_headers)

            async with self._client() as client:
                resp = await client.request(
                    method,
                    path,
                    params=params,
                    json=json_body,
                    headers=headers,
                )

            if resp.status_code == 401 and attempt == 0:
                await self.login()
                continue

            if resp.status_code >= 400:
                raise _extract_error(resp)

            if resp.status_code == 204 or not resp.content:
                return None
            return resp.json()

        raise NorthstarApiError(401, "UNAUTHORIZED", "Authentication failed after re-login.")
