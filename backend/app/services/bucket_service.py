from datetime import date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import and_, case, or_
from sqlalchemy.sql import ColumnElement

from backend.app.config import settings
from backend.app.models.contract import Contract


def business_today() -> date:
    return datetime.now(ZoneInfo(settings.business_timezone)).date()


def days_to_notice_expression(as_of: date) -> ColumnElement[int]:
    return Contract.notice_deadline - as_of


def is_expired_expression(as_of: date) -> ColumnElement[bool]:
    return or_(
        Contract.status == "TERMINATED",
        Contract.expiry_date < as_of,
    )


def bucket_expression(as_of: date) -> ColumnElement[str | None]:
    days_to_notice = days_to_notice_expression(as_of)
    expired = is_expired_expression(as_of)
    return case(
        (expired, "EXPIRED"),
        (
            and_(
                Contract.expiry_date >= as_of,
                Contract.status != "TERMINATED",
                days_to_notice <= 30,
            ),
            "AT_RISK",
        ),
        (
            and_(
                Contract.expiry_date >= as_of,
                Contract.status != "TERMINATED",
                days_to_notice.between(31, 90),
            ),
            "DUE_SOON",
        ),
        else_=None,
    )


def calculate_bucket(contract: Contract, as_of: date) -> str | None:
    if contract.status == "TERMINATED" or contract.expiry_date < as_of:
        return "EXPIRED"

    days_to_notice = (contract.notice_deadline - as_of).days
    if days_to_notice <= 30:
        return "AT_RISK"
    if 31 <= days_to_notice <= 90:
        return "DUE_SOON"
    return None
