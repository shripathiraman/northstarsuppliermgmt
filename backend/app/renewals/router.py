"""FastAPI routes for the renewals domain (CC-04)."""

from fastapi import APIRouter, Depends, Header, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user
from app.contracts.dependencies import valid_visible_contract
from app.contracts.models import Contract
from app.core.concurrency import (
    compute_request_hash,
    format_etag,
    parse_if_match,
    run_idempotent,
)
from app.core.database import get_db
from app.renewals import service
from app.renewals.dependencies import valid_visible_renewal_case
from app.renewals.models import RenewalCase
from app.renewals.schemas import RenewalCaseOut, StartRenewalRequest
from app.users.models import User

router = APIRouter(tags=["Renewals"])


@router.post(
    "/contracts/{contract_id}/renewals",
    response_model=RenewalCaseOut,
    status_code=status.HTTP_201_CREATED,
)
async def start_contract_renewal(
    payload: StartRenewalRequest,
    request: Request,
    if_match: str | None = Header(default=None, alias="If-Match"),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    current_user: User = Depends(get_current_user),
    contract: Contract = Depends(valid_visible_contract),
    db: AsyncSession = Depends(get_db),
):
    """Start a renewal case on an eligible contract (T1, R3, B4)."""
    expected_version = parse_if_match(if_match)

    async def _exec():
        case = await service.start_renewal(
            db,
            contract=contract,
            reason=payload.reason,
            actor=current_user,
            expected_version=expected_version,
            request_path=request.url.path,
            request_method=request.method,
            commit=False,
        )
        return RenewalCaseOut.model_validate(case), {"ETag": format_etag(case.version)}

    return await run_idempotent(
        db,
        actor=current_user,
        method="POST",
        path=f"/api/v1/contracts/{contract.id}/renewals",
        idempotency_key=idempotency_key,
        request_hash=compute_request_hash(
            {"if_match": expected_version, "body": payload.model_dump(mode="json")}
        ),
        status_code=status.HTTP_201_CREATED,
        execute=_exec,
    )


@router.get("/contracts/{contract_id}/renewals", response_model=list[RenewalCaseOut])
async def list_contract_renewals(
    contract: Contract = Depends(valid_visible_contract),
    db: AsyncSession = Depends(get_db),
) -> list[RenewalCaseOut]:
    """List renewal cases for a visible contract."""
    cases = await service.list_contract_renewals(db, contract)
    return [RenewalCaseOut.model_validate(c) for c in cases]


@router.get("/renewals/{renewal_id}", response_model=RenewalCaseOut)
async def get_renewal_case(
    response: Response,
    resolved: tuple[RenewalCase, Contract] = Depends(valid_visible_renewal_case),
) -> RenewalCaseOut:
    """Fetch a single renewal case (if its parent contract is visible)."""
    case, _ = resolved
    response.headers["ETag"] = format_etag(case.version)
    return RenewalCaseOut.model_validate(case)
