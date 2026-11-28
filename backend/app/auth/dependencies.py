"""FastAPI authentication and role-based authorization dependencies."""

import uuid
from collections.abc import Callable

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.security import decode_access_token
from app.db.session import get_db
from app.errors import AppError
from app.models.contract import Contract
from app.models.enums import UserRole
from app.models.user import User
from app.services.audit_service import record_permission_denied

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Resolve and validate the signed-in user from the Bearer JWT."""
    if credentials is None or credentials.scheme.lower() != "bearer" or not credentials.credentials:
        raise AppError(401, "UNAUTHORIZED", "Authentication credentials were not provided.")

    payload = decode_access_token(credentials.credentials)
    try:
        user_id = uuid.UUID(str(payload["sub"]))
    except ValueError as exc:
        raise AppError(401, "UNAUTHORIZED", "Invalid authentication token.") from exc

    user = db.scalar(select(User).where(User.id == user_id, User.active.is_(True)))
    if user is None:
        raise AppError(401, "UNAUTHORIZED", "User account is unavailable or inactive.")
    return user


def _parse_uuid(value: object) -> uuid.UUID | None:
    if not isinstance(value, str):
        return None
    try:
        return uuid.UUID(value)
    except ValueError:
        return None


def require_role(*allowed_roles: UserRole) -> Callable[..., User]:
    """Enforce role-based write access and audit denied 403 attempts."""

    def _checker(
        request: Request,
        current_user: User = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> User:
        if current_user.role not in allowed_roles:
            raw_contract_id = _parse_uuid(request.path_params.get("contract_id"))
            valid_contract_id = (
                db.scalar(select(Contract.id).where(Contract.id == raw_contract_id))
                if raw_contract_id is not None
                else None
            )
            supplier_id = _parse_uuid(request.path_params.get("supplier_id"))
            target_user_id = _parse_uuid(request.path_params.get("user_id"))

            if valid_contract_id is not None:
                entity_type = "CONTRACT"
                entity_id = valid_contract_id
            elif supplier_id is not None:
                entity_type = "SUPPLIER"
                entity_id = supplier_id
            elif target_user_id is not None:
                entity_type = "USER"
                entity_id = target_user_id
            else:
                entity_type = "ACCESS_CONTROL"
                entity_id = current_user.id

            record_permission_denied(
                db,
                actor=current_user,
                method=request.method,
                path=request.url.path,
                status_code=403,
                error_code="FORBIDDEN",
                reason="Role not permitted",
                entity_type=entity_type,
                entity_id=entity_id,
                contract_id=valid_contract_id,
                extra_details={
                    "required_roles": sorted(r.value for r in allowed_roles),
                },
            )
            raise AppError(403, "FORBIDDEN", "Your role is not permitted to perform this action.")
        return current_user

    return _checker
