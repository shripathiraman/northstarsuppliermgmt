"""FastAPI routes for the renewals domain (CC-04)."""

from fastapi import APIRouter, Depends, Header, Query, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user, require_role
from app.contracts.dependencies import valid_visible_contract
from app.contracts.models import Contract
from app.core.concurrency import (
    compute_request_hash,
    format_etag,
    parse_if_match,
    run_idempotent,
)
from app.core.database import get_db
from app.core.enums import UserRole
from app.renewals import service
from app.renewals.dependencies import valid_visible_renewal_case
from app.renewals.models import RenewalCase
from app.renewals.schemas import (
    DueRenewalItemOut,
    RenewalCaseOut,
    RenewalFinalDecisionRequest,
    RenewalNoticeRequest,
    RenewalRecommendationRequest,
    RenewalReviewDecisionRequest,
    RenewalReviewersPutRequest,
    ResubmitRenewalRequest,
    StartRenewalRequest,
)
from app.users.models import User

router = APIRouter(tags=["Renewals"])
PROCUREMENT_ADMIN = require_role(UserRole.PROCUREMENT, UserRole.ADMIN)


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


@router.get("/renewals/due", response_model=list[DueRenewalItemOut])
async def get_due_renewals(
    days: int = Query(default=90, ge=1, le=365),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[DueRenewalItemOut]:
    """List visible contracts with notice deadline within N days and renewal state (T4)."""
    return await service.list_due_renewals(db, current_user, days=days)


@router.get("/renewals/{renewal_id}", response_model=RenewalCaseOut)
async def get_renewal_case(
    response: Response,
    resolved: tuple[RenewalCase, Contract] = Depends(valid_visible_renewal_case),
) -> RenewalCaseOut:
    """Fetch a single renewal case (if its parent contract is visible)."""
    case, _ = resolved
    response.headers["ETag"] = format_etag(case.version)
    return RenewalCaseOut.model_validate(case)


@router.put("/renewals/{renewal_id}/reviewers", response_model=RenewalCaseOut)
async def put_renewal_reviewers(
    payload: RenewalReviewersPutRequest,
    if_match: str | None = Header(default=None, alias="If-Match"),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    current_user: User = Depends(PROCUREMENT_ADMIN),
    resolved: tuple[RenewalCase, Contract] = Depends(valid_visible_renewal_case),
    db: AsyncSession = Depends(get_db),
):
    """Assign renewal reviewers (PROCUREMENT, ADMIN)."""
    case, contract = resolved
    expected_version = parse_if_match(if_match)

    async def _exec():
        updated = await service.assign_reviewers(
            db,
            case=case,
            contract=contract,
            reviewers=payload.reviewers,
            actor=current_user,
            expected_version=expected_version,
            commit=False,
        )
        return RenewalCaseOut.model_validate(updated), {"ETag": format_etag(updated.version)}

    return await run_idempotent(
        db,
        actor=current_user,
        method="PUT",
        path=f"/api/v1/renewals/{case.id}/reviewers",
        idempotency_key=idempotency_key,
        request_hash=compute_request_hash(
            {"if_match": expected_version, "body": payload.model_dump(mode="json")}
        ),
        status_code=status.HTTP_200_OK,
        execute=_exec,
    )


@router.post("/renewals/{renewal_id}/reviews/decision", response_model=RenewalCaseOut)
async def post_renewal_review_decision(
    payload: RenewalReviewDecisionRequest,
    request: Request,
    if_match: str | None = Header(default=None, alias="If-Match"),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    current_user: User = Depends(get_current_user),
    resolved: tuple[RenewalCase, Contract] = Depends(valid_visible_renewal_case),
    db: AsyncSession = Depends(get_db),
):
    """Submit an assigned reviewer's DONE or RETURNED decision (T2, R2)."""
    case, contract = resolved
    expected_version = parse_if_match(if_match)

    async def _exec():
        updated = await service.submit_review_decision(
            db,
            case=case,
            contract=contract,
            decision=payload.decision,
            reason=payload.reason,
            expected_version_id=payload.expected_version_id,
            actor=current_user,
            expected_version=expected_version,
            request_path=request.url.path,
            request_method=request.method,
            commit=False,
        )
        return RenewalCaseOut.model_validate(updated), {"ETag": format_etag(updated.version)}

    return await run_idempotent(
        db,
        actor=current_user,
        method="POST",
        path=f"/api/v1/renewals/{case.id}/reviews/decision",
        idempotency_key=idempotency_key,
        request_hash=compute_request_hash(
            {"if_match": expected_version, "body": payload.model_dump(mode="json")}
        ),
        status_code=status.HTTP_200_OK,
        execute=_exec,
    )


@router.post("/renewals/{renewal_id}/resubmit", response_model=RenewalCaseOut)
async def resubmit_renewal_case(
    payload: ResubmitRenewalRequest,
    if_match: str | None = Header(default=None, alias="If-Match"),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    current_user: User = Depends(PROCUREMENT_ADMIN),
    resolved: tuple[RenewalCase, Contract] = Depends(valid_visible_renewal_case),
    db: AsyncSession = Depends(get_db),
):
    """Resubmit a returned renewal case on the current contract version (B2)."""
    case, contract = resolved
    expected_version = parse_if_match(if_match)

    async def _exec():
        updated = await service.resubmit_renewal(
            db,
            case=case,
            contract=contract,
            actor=current_user,
            expected_version=expected_version,
            note=payload.note,
            proposed_value=payload.proposed_value,
            proposed_currency=payload.proposed_currency,
            proposed_expiry_date=payload.proposed_expiry_date,
            proposed_notice_period_days=payload.proposed_notice_period_days,
            commit=False,
        )
        return RenewalCaseOut.model_validate(updated), {"ETag": format_etag(updated.version)}

    return await run_idempotent(
        db,
        actor=current_user,
        method="POST",
        path=f"/api/v1/renewals/{case.id}/resubmit",
        idempotency_key=idempotency_key,
        request_hash=compute_request_hash(
            {"if_match": expected_version, "body": payload.model_dump(mode="json")}
        ),
        status_code=status.HTTP_200_OK,
        execute=_exec,
    )


@router.post("/renewals/{renewal_id}/recommendation", response_model=RenewalCaseOut)
async def post_renewal_recommendation(
    payload: RenewalRecommendationRequest,
    request: Request,
    if_match: str | None = Header(default=None, alias="If-Match"),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    current_user: User = Depends(get_current_user),
    resolved: tuple[RenewalCase, Contract] = Depends(valid_visible_renewal_case),
    db: AsyncSession = Depends(get_db),
):
    """Record contract owner's recommendation after all reviews are DONE (T3)."""
    case, contract = resolved
    expected_version = parse_if_match(if_match)

    async def _exec():
        updated = await service.submit_recommendation(
            db,
            case=case,
            contract=contract,
            recommendation=payload.recommendation,
            reason=payload.reason,
            actor=current_user,
            expected_version=expected_version,
            request_path=request.url.path,
            request_method=request.method,
            commit=False,
        )
        return RenewalCaseOut.model_validate(updated), {"ETag": format_etag(updated.version)}

    return await run_idempotent(
        db,
        actor=current_user,
        method="POST",
        path=f"/api/v1/renewals/{case.id}/recommendation",
        idempotency_key=idempotency_key,
        request_hash=compute_request_hash(
            {"if_match": expected_version, "body": payload.model_dump(mode="json")}
        ),
        status_code=status.HTTP_200_OK,
        execute=_exec,
    )


@router.post("/renewals/{renewal_id}/decision", response_model=RenewalCaseOut)
async def post_renewal_decision(
    payload: RenewalFinalDecisionRequest,
    request: Request,
    if_match: str | None = Header(default=None, alias="If-Match"),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    current_user: User = Depends(PROCUREMENT_ADMIN),
    resolved: tuple[RenewalCase, Contract] = Depends(valid_visible_renewal_case),
    db: AsyncSession = Depends(get_db),
):
    """Record authorised final renewal decision (R1, R4, B3)."""
    case, contract = resolved
    expected_version = parse_if_match(if_match)

    async def _exec():
        updated = await service.submit_final_decision(
            db,
            case=case,
            contract=contract,
            decision=payload.decision,
            reason=payload.reason,
            new_expiry_date=payload.new_expiry_date,
            new_notice_period_days=payload.new_notice_period_days,
            actor=current_user,
            expected_version=expected_version,
            request_path=request.url.path,
            request_method=request.method,
            commit=False,
        )
        return RenewalCaseOut.model_validate(updated), {"ETag": format_etag(updated.version)}

    return await run_idempotent(
        db,
        actor=current_user,
        method="POST",
        path=f"/api/v1/renewals/{case.id}/decision",
        idempotency_key=idempotency_key,
        request_hash=compute_request_hash(
            {"if_match": expected_version, "body": payload.model_dump(mode="json")}
        ),
        status_code=status.HTTP_200_OK,
        execute=_exec,
    )


@router.post("/renewals/{renewal_id}/notice", response_model=RenewalCaseOut)
async def post_renewal_notice(
    payload: RenewalNoticeRequest,
    request: Request,
    if_match: str | None = Header(default=None, alias="If-Match"),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    current_user: User = Depends(get_current_user),
    resolved: tuple[RenewalCase, Contract] = Depends(valid_visible_renewal_case),
    db: AsyncSession = Depends(get_db),
):
    """Record notice-sent proof for a decided renewal case (T4)."""
    case, contract = resolved
    expected_version = parse_if_match(if_match)

    async def _exec():
        updated = await service.record_notice_proof(
            db,
            case=case,
            contract=contract,
            sent_at=payload.sent_at,
            method=payload.method,
            reference=payload.reference,
            actor=current_user,
            expected_version=expected_version,
            request_path=request.url.path,
            request_method=request.method,
            commit=False,
        )
        return RenewalCaseOut.model_validate(updated), {"ETag": format_etag(updated.version)}

    return await run_idempotent(
        db,
        actor=current_user,
        method="POST",
        path=f"/api/v1/renewals/{case.id}/notice",
        idempotency_key=idempotency_key,
        request_hash=compute_request_hash(
            {"if_match": expected_version, "body": payload.model_dump(mode="json")}
        ),
        status_code=status.HTTP_200_OK,
        execute=_exec,
    )
