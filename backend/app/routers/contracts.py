from datetime import date, timedelta
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.auth.dependencies import require_role
from backend.app.database import get_db_session
from backend.app.errors import ApiError
from backend.app.models.contract import Contract
from backend.app.models.supplier import Supplier
from backend.app.models.user import User
from backend.app.schemas.auth import UserRole
from backend.app.schemas.contract import (
    ContractCreate,
    ContractResponse,
    ContractUpdate,
)
from backend.app.services.reference_service import next_contract_ref

router = APIRouter(prefix="/contracts", tags=["Contracts"])
_WRITE_ROLES = (UserRole.PROCUREMENT, UserRole.ADMIN)


def _validate_contract_values(
    *,
    start_date: date,
    expiry_date: date,
    notice_period_days: int,
    value: object,
    currency: str | None,
) -> None:
    if expiry_date <= start_date:
        raise ApiError(
            422,
            "INVALID_DATE_RANGE",
            "expiry_date must be after start_date",
        )
    if (expiry_date - timedelta(days=notice_period_days)) < start_date:
        raise ApiError(
            422,
            "NOTICE_BEFORE_START",
            "Calculated notice deadline must be on or after start_date.",
        )
    if value is not None and currency is None:
        raise ApiError(
            422,
            "VALIDATION_ERROR",
            "currency is required when value is provided.",
        )


async def _validate_user_reference(
    session: AsyncSession,
    user_id: UUID | None,
    error_code: str,
    field: str,
) -> None:
    if user_id is not None:
        user = await session.scalar(
            select(User.id).where(User.id == user_id, User.active.is_(True))
        )
        if user is None:
            raise ApiError(
                422,
                error_code,
                f"The {field} user does not exist or is inactive.",
            )


def _contract_conflict(error: IntegrityError) -> ApiError | None:
    constraint_name = getattr(getattr(error.orig, "diag", None), "constraint_name", None)
    if constraint_name == "contracts_contract_ref_key":
        return ApiError(
            409,
            "CONTRACT_REFERENCE_CONFLICT",
            "The generated contract reference conflicts with an existing contract.",
        )
    return None


@router.post(
    "",
    response_model=ContractResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_role(*_WRITE_ROLES))],
)
async def create_contract(
    request: ContractCreate,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> ContractResponse:
    _validate_contract_values(
        start_date=request.start_date,
        expiry_date=request.expiry_date,
        notice_period_days=request.notice_period_days,
        value=request.value,
        currency=request.currency,
    )
    supplier = await session.get(Supplier, request.supplier_id)
    if supplier is None:
        raise ApiError(422, "SUPPLIER_NOT_FOUND", "Supplier was not found.")
    if supplier.status != "ACTIVE":
        raise ApiError(422, "SUPPLIER_INACTIVE", "Contract supplier must be active.")
    await _validate_user_reference(
        session,
        request.owner_user_id,
        "OWNER_NOT_FOUND",
        "owner",
    )
    await _validate_user_reference(
        session,
        request.next_action_owner_id,
        "USER_NOT_FOUND",
        "next-action owner",
    )

    values = request.model_dump()
    values["contract_type"] = request.contract_type.value
    values["status"] = request.status.value
    contract = Contract(contract_ref=await next_contract_ref(session), **values)
    session.add(contract)
    try:
        await session.commit()
        await session.refresh(contract)
    except IntegrityError as error:
        await session.rollback()
        conflict = _contract_conflict(error)
        if conflict is not None:
            raise conflict from error
        raise
    return ContractResponse.model_validate(contract)


@router.patch(
    "/{contract_id}",
    response_model=ContractResponse,
    dependencies=[Depends(require_role(*_WRITE_ROLES))],
)
async def update_contract(
    contract_id: UUID,
    request: ContractUpdate,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> ContractResponse:
    contract = await session.get(Contract, contract_id)
    if contract is None:
        raise ApiError(404, "CONTRACT_NOT_FOUND", "Contract was not found.")

    changes = request.model_dump(exclude_unset=True)
    for enum_field in ("status",):
        if enum_field in changes and changes[enum_field] is not None:
            changes[enum_field] = changes[enum_field].value
    candidate = {
        "start_date": changes.get("start_date", contract.start_date),
        "expiry_date": changes.get("expiry_date", contract.expiry_date),
        "notice_period_days": changes.get(
            "notice_period_days",
            contract.notice_period_days,
        ),
        "value": changes.get("value", contract.value),
        "currency": changes.get("currency", contract.currency),
    }
    _validate_contract_values(**candidate)
    await _validate_user_reference(
        session,
        changes.get("owner_user_id"),
        "OWNER_NOT_FOUND",
        "owner",
    )
    if "next_action_owner_id" in changes:
        await _validate_user_reference(
            session,
            changes["next_action_owner_id"],
            "USER_NOT_FOUND",
            "next-action owner",
        )

    for field, value in changes.items():
        setattr(contract, field, value)
    contract.updated_at = func.now()
    try:
        await session.commit()
        await session.refresh(contract)
    except IntegrityError as error:
        await session.rollback()
        conflict = _contract_conflict(error)
        if conflict is not None:
            raise conflict from error
        raise
    return ContractResponse.model_validate(contract)
