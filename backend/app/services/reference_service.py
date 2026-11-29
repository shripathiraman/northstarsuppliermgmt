from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import Integer, cast, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.config import settings
from backend.app.errors import ApiError
from backend.app.models.contract import Contract
from backend.app.models.supplier import Supplier


async def _lock_reference_counter(session: AsyncSession, key: str) -> None:
    await session.execute(
        text("SELECT pg_advisory_xact_lock(hashtext(:counter_key))"),
        {"counter_key": f"northstar:{key}"},
    )


async def next_supplier_code(session: AsyncSession) -> str:
    await _lock_reference_counter(session, "supplier-code")
    current_max = await session.scalar(
        select(func.max(cast(func.substr(Supplier.supplier_code, 5), Integer))).where(
            Supplier.supplier_code.op("~")(r"^SUP-[0-9]+$")
        )
    )
    next_number = (current_max or 0) + 1
    if next_number > 99_999_999:
        raise ApiError(409, "SUPPLIER_CODE_EXHAUSTED", "Supplier code sequence is exhausted.")
    return f"SUP-{next_number:04d}"


async def next_contract_ref(session: AsyncSession, year: int | None = None) -> str:
    reference_year = year or datetime.now(ZoneInfo(settings.business_timezone)).year
    prefix = f"NS-{reference_year}-"
    await _lock_reference_counter(session, f"contract-ref:{reference_year}")
    current_max = await session.scalar(
        select(
            func.max(
                cast(
                    func.substr(Contract.contract_ref, len(prefix) + 1),
                    Integer,
                )
            )
        ).where(
            Contract.contract_ref.like(f"{prefix}%"),
            Contract.contract_ref.op("~")(rf"^NS-{reference_year}-[0-9]+$"),
        )
    )
    next_number = (current_max or 0) + 1
    if len(prefix) + len(str(next_number)) > 16:
        raise ApiError(
            409,
            "CONTRACT_REFERENCE_EXHAUSTED",
            "Contract reference sequence is exhausted for this year.",
        )
    return f"{prefix}{next_number:04d}"
