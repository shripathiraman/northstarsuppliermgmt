"""Bucket, deadline, and business-date calculations (BR-1..BR-6, BR-12)."""

from datetime import date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import Date, and_, case, cast, exists, literal, or_, select

from app.config import get_settings
from app.models.contract import Contract
from app.models.contract_approval import ContractApproval
from app.models.enums import ApprovalStatus, ContractStatus
from app.models.user import User


def business_today() -> date:
    """Return today's calendar date in the configured business timezone."""
    settings = get_settings()
    return datetime.now(ZoneInfo(settings.business_timezone)).date()


def compute_contract_bucket(
    status: ContractStatus,
    expiry_date: date,
    notice_deadline: date,
    today: date,
) -> tuple[str | None, int, bool]:
    """Compute (bucket, days_to_notice, is_expired) for a contract."""
    days_to_notice = (notice_deadline - today).days
    is_expired = status == ContractStatus.TERMINATED or expiry_date < today
    if is_expired:
        return "EXPIRED", days_to_notice, True
    if days_to_notice <= 30:
        return "AT_RISK", days_to_notice, False
    if 31 <= days_to_notice <= 90:
        return "DUE_SOON", days_to_notice, False
    return None, days_to_notice, False


def sql_days_to_notice(today: date):
    """SQL expression for integer days_to_notice = notice_deadline - today."""
    return Contract.notice_deadline - cast(literal(today), Date)


def sql_is_expired(today: date):
    """SQL boolean expression for expired or terminated contracts (BR-12)."""
    return or_(Contract.status == ContractStatus.TERMINATED, Contract.expiry_date < today)


def sql_bucket_expr(today: date):
    """SQL CASE expression returning DUE_SOON | AT_RISK | EXPIRED | NULL."""
    days_expr = sql_days_to_notice(today)
    expired_expr = sql_is_expired(today)
    return case(
        (expired_expr, literal("EXPIRED")),
        (days_expr <= 30, literal("AT_RISK")),
        (and_(days_expr >= 31, days_expr <= 90), literal("DUE_SOON")),
        else_=None,
    )


def sql_awaiting_me_expr(user: User):
    """SQL EXISTS expression for BR-6 Awaiting me."""
    return exists(
        select(literal(1))
        .select_from(ContractApproval)
        .where(
            ContractApproval.contract_id == Contract.id,
            ContractApproval.approver_user_id == user.id,
            ContractApproval.status.in_([ApprovalStatus.PENDING, ApprovalStatus.IN_REVIEW]),
        )
    )
