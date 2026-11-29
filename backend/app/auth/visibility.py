from sqlalchemy import exists, or_, select, true
from sqlalchemy.sql import ColumnElement, FromClause

from backend.app.config import settings
from backend.app.models.approval import ContractApproval
from backend.app.models.user import User
from backend.app.schemas.auth import UserRole


def visible_contracts(user: User, contracts: FromClause) -> ColumnElement[bool]:
    if settings.visibility_mode == "ALL" or user.role in {
        UserRole.PROCUREMENT.value,
        UserRole.ADMIN.value,
    }:
        return true()

    approval_exists = exists(
        select(1).where(
            ContractApproval.contract_id == contracts.c.id,
            ContractApproval.approver_user_id == user.id,
        )
    )
    return or_(
        contracts.c.owner_user_id == user.id,
        contracts.c.next_action_owner_id == user.id,
        approval_exists,
    )
