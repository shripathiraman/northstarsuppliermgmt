from sqlalchemy import Column, Uuid, exists, or_, select, table, true
from sqlalchemy.sql import ColumnElement, FromClause

from backend.app.config import settings
from backend.app.models.user import User
from backend.app.schemas.auth import UserRole

_approvals = table(
    "contract_approvals",
    Column("contract_id", Uuid(as_uuid=True)),
    Column("approver_user_id", Uuid(as_uuid=True)),
    schema=settings.database_schema,
)


def visible_contracts(user: User, contracts: FromClause) -> ColumnElement[bool]:
    if settings.visibility_mode == "ALL" or user.role in {
        UserRole.PROCUREMENT.value,
        UserRole.ADMIN.value,
    }:
        return true()

    approval_exists = exists(
        select(1)
        .select_from(_approvals)
        .where(
            _approvals.c.contract_id == contracts.c.id,
            _approvals.c.approver_user_id == user.id,
        )
    )
    return or_(
        contracts.c.owner_user_id == user.id,
        contracts.c.next_action_owner_id == user.id,
        approval_exists,
    )
