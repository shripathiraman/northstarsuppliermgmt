"""FastAPI routes for the unified ReviewCycle domain (CC-06)."""

import uuid

from fastapi import APIRouter, Depends, Header, Query, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user
from app.contracts.dependencies import valid_visible_contract
from app.contracts.models import Contract
from app.contracts.repository import require_visible_contract
from app.core.concurrency import (
    compute_request_hash,
    format_etag,
    parse_if_match,
    run_idempotent,
)
from app.core.database import get_db
from app.reviews import service
from app.reviews.dependencies import valid_visible_cycle
from app.reviews.models import ReviewCycle
from app.reviews.schemas import (
    DueReviewItemOut,
    ReadinessOut,
    RenewalOutcomeRequest,
    ReviewCycleCreate,
    ReviewCycleOut,
    ReviewCycleResubmitRequest,
    ReviewNoticeRequest,
    ReviewStepDecisionRequest,
    ReviewStepDelegateRequest,
    ReviewStepsPutRequest,
    ReviewViewOut,
)
from app.users.models import User

router = APIRouter(tags=["Review Cycles"])


@router.get(
    "/contracts/{contract_id}/review-cycles/current",
    response_model=ReadinessOut,
)
async def get_current_review_cycle(
    contract: Contract = Depends(valid_visible_contract),
    db: AsyncSession = Depends(get_db),
) -> ReadinessOut:
    """Return current/latest ReviewCycle, full round history, required roles, and submit readiness."""
    return await service.get_readiness(db, contract)


@router.get("/review-cycles/due", response_model=list[DueReviewItemOut])
async def get_due_reviews(
    days: int = Query(default=90, ge=1, le=365),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[DueReviewItemOut]:
    """List visible contracts with notice deadline within N days and review cycle state."""
    return await service.list_due_reviews(db, current_user, days=days)


@router.post(
    "/review-cycles",
    response_model=ReviewCycleOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_review_cycle(
    payload: ReviewCycleCreate,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Open a new ReviewCycle (INITIAL_APPROVAL, AMENDMENT, or RENEWAL) on a visible contract."""
    contract = await require_visible_contract(
        db,
        current_user,
        payload.contract_id,
        path=request.url.path,
        method=request.method,
    )

    async def _exec():
        cycle = await service.create_cycle(
            db,
            contract=contract,
            payload=payload,
            actor=current_user,
            request_path=request.url.path,
            request_method=request.method,
            commit=False,
        )
        return ReviewCycleOut.model_validate(cycle), {"ETag": format_etag(cycle.version)}

    return await run_idempotent(
        db,
        actor=current_user,
        method="POST",
        path="/api/v1/review-cycles",
        idempotency_key=idempotency_key,
        request_hash=compute_request_hash(payload.model_dump(mode="json")),
        status_code=status.HTTP_201_CREATED,
        execute=_exec,
    )


@router.get("/review-cycles/{cycle_id}", response_model=ReviewCycleOut)
async def get_review_cycle(
    response: Response,
    resolved: tuple[ReviewCycle, Contract] = Depends(valid_visible_cycle),
) -> ReviewCycleOut:
    """Fetch a single ReviewCycle with steps and round events."""
    cycle, _ = resolved
    response.headers["ETag"] = format_etag(cycle.version)
    return ReviewCycleOut.model_validate(cycle)


@router.put("/review-cycles/{cycle_id}/steps", response_model=ReviewCycleOut)
async def put_review_cycle_steps(
    payload: ReviewStepsPutRequest,
    request: Request,
    if_match: str | None = Header(default=None, alias="If-Match"),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    current_user: User = Depends(get_current_user),
    resolved: tuple[ReviewCycle, Contract] = Depends(valid_visible_cycle),
    db: AsyncSession = Depends(get_db),
):
    """Assign or replace sequential reviewer steps on an OPEN ReviewCycle."""
    cycle, contract = resolved
    expected_version = parse_if_match(if_match)

    async def _exec():
        updated = await service.assign_steps(
            db,
            cycle=cycle,
            contract=contract,
            steps_in=payload.steps,
            actor=current_user,
            expected_version=expected_version,
            request_path=request.url.path,
            request_method=request.method,
            commit=False,
        )
        return ReviewCycleOut.model_validate(updated), {"ETag": format_etag(updated.version)}

    return await run_idempotent(
        db,
        actor=current_user,
        method="PUT",
        path=f"/api/v1/review-cycles/{cycle.id}/steps",
        idempotency_key=idempotency_key,
        request_hash=compute_request_hash(
            {"if_match": expected_version, "body": payload.model_dump(mode="json")}
        ),
        status_code=status.HTTP_200_OK,
        execute=_exec,
    )


@router.post("/review-cycles/{cycle_id}/submit", response_model=ReviewCycleOut)
async def submit_review_cycle(
    request: Request,
    if_match: str | None = Header(default=None, alias="If-Match"),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    current_user: User = Depends(get_current_user),
    resolved: tuple[ReviewCycle, Contract] = Depends(valid_visible_cycle),
    db: AsyncSession = Depends(get_db),
):
    """Submit an OPEN cycle for review (entry gate validation + step 1 -> IN_REVIEW)."""
    cycle, contract = resolved
    expected_version = parse_if_match(if_match)

    async def _exec():
        updated = await service.submit_cycle(
            db,
            cycle=cycle,
            contract=contract,
            actor=current_user,
            expected_version=expected_version,
            request_path=request.url.path,
            request_method=request.method,
            commit=False,
        )
        return ReviewCycleOut.model_validate(updated), {"ETag": format_etag(updated.version)}

    return await run_idempotent(
        db,
        actor=current_user,
        method="POST",
        path=f"/api/v1/review-cycles/{cycle.id}/submit",
        idempotency_key=idempotency_key,
        request_hash=compute_request_hash({"if_match": expected_version}),
        status_code=status.HTTP_200_OK,
        execute=_exec,
    )


@router.get("/review-cycles/{cycle_id}/review-view", response_model=ReviewViewOut)
async def get_review_cycle_view(
    current_user: User = Depends(get_current_user),
    resolved: tuple[ReviewCycle, Contract] = Depends(valid_visible_cycle),
    db: AsyncSession = Depends(get_db),
) -> ReviewViewOut:
    """Return full reviewer screen payload (document, diff, key terms, checklist, current round state)."""
    cycle, contract = resolved
    return await service.get_review_view(db, cycle=cycle, contract=contract, viewer=current_user)


@router.post(
    "/review-cycles/{cycle_id}/steps/{step_id}/decision",
    response_model=ReviewCycleOut,
)
async def post_step_decision(
    step_id: uuid.UUID,
    payload: ReviewStepDecisionRequest,
    request: Request,
    if_match: str | None = Header(default=None, alias="If-Match"),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    current_user: User = Depends(get_current_user),
    resolved: tuple[ReviewCycle, Contract] = Depends(valid_visible_cycle),
    db: AsyncSession = Depends(get_db),
):
    """Record APPROVE, RETURN, or REJECT on the active IN_REVIEW step (Admin blocked)."""
    cycle, contract = resolved
    expected_version = parse_if_match(if_match)

    async def _exec():
        updated = await service.record_step_decision(
            db,
            cycle=cycle,
            step_id=step_id,
            contract=contract,
            payload=payload,
            actor=current_user,
            expected_version=expected_version,
            request_path=request.url.path,
            request_method=request.method,
            commit=False,
        )
        return ReviewCycleOut.model_validate(updated), {"ETag": format_etag(updated.version)}

    return await run_idempotent(
        db,
        actor=current_user,
        method="POST",
        path=f"/api/v1/review-cycles/{cycle.id}/steps/{step_id}/decision",
        idempotency_key=idempotency_key,
        request_hash=compute_request_hash(
            {"if_match": expected_version, "body": payload.model_dump(mode="json")}
        ),
        status_code=status.HTTP_200_OK,
        execute=_exec,
    )


@router.post(
    "/review-cycles/{cycle_id}/steps/{step_id}/delegate",
    response_model=ReviewCycleOut,
)
async def delegate_review_step(
    step_id: uuid.UUID,
    payload: ReviewStepDelegateRequest,
    request: Request,
    if_match: str | None = Header(default=None, alias="If-Match"),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    current_user: User = Depends(get_current_user),
    resolved: tuple[ReviewCycle, Contract] = Depends(valid_visible_cycle),
    db: AsyncSession = Depends(get_db),
):
    """Explicitly delegate a PENDING/IN_REVIEW step to another eligible user with the same role."""
    cycle, contract = resolved
    expected_version = parse_if_match(if_match)

    async def _exec():
        updated = await service.delegate_step(
            db,
            cycle=cycle,
            step_id=step_id,
            contract=contract,
            payload=payload,
            actor=current_user,
            expected_version=expected_version,
            request_path=request.url.path,
            request_method=request.method,
            commit=False,
        )
        return ReviewCycleOut.model_validate(updated), {"ETag": format_etag(updated.version)}

    return await run_idempotent(
        db,
        actor=current_user,
        method="POST",
        path=f"/api/v1/review-cycles/{cycle.id}/steps/{step_id}/delegate",
        idempotency_key=idempotency_key,
        request_hash=compute_request_hash(
            {"if_match": expected_version, "body": payload.model_dump(mode="json")}
        ),
        status_code=status.HTTP_200_OK,
        execute=_exec,
    )


@router.post("/review-cycles/{cycle_id}/resubmit", response_model=ReviewCycleOut)
async def resubmit_review_cycle(
    payload: ReviewCycleResubmitRequest,
    request: Request,
    if_match: str | None = Header(default=None, alias="If-Match"),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    current_user: User = Depends(get_current_user),
    resolved: tuple[ReviewCycle, Contract] = Depends(valid_visible_cycle),
    db: AsyncSession = Depends(get_db),
):
    """Resubmit a RETURNED cycle after uploading a new version or answering each return reason."""
    cycle, contract = resolved
    expected_version = parse_if_match(if_match)

    async def _exec():
        updated = await service.resubmit_cycle(
            db,
            cycle=cycle,
            contract=contract,
            payload=payload,
            actor=current_user,
            expected_version=expected_version,
            request_path=request.url.path,
            request_method=request.method,
            commit=False,
        )
        return ReviewCycleOut.model_validate(updated), {"ETag": format_etag(updated.version)}

    return await run_idempotent(
        db,
        actor=current_user,
        method="POST",
        path=f"/api/v1/review-cycles/{cycle.id}/resubmit",
        idempotency_key=idempotency_key,
        request_hash=compute_request_hash(
            {"if_match": expected_version, "body": payload.model_dump(mode="json")}
        ),
        status_code=status.HTTP_200_OK,
        execute=_exec,
    )


@router.post("/review-cycles/{cycle_id}/renewal-decision", response_model=ReviewCycleOut)
async def post_renewal_outcome(
    payload: RenewalOutcomeRequest,
    request: Request,
    if_match: str | None = Header(default=None, alias="If-Match"),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    current_user: User = Depends(get_current_user),
    resolved: tuple[ReviewCycle, Contract] = Depends(valid_visible_cycle),
    db: AsyncSession = Depends(get_db),
):
    """Record RENEW | RENEGOTIATE | TERMINATE after a RENEWAL cycle is APPROVED."""
    cycle, contract = resolved
    expected_version = parse_if_match(if_match)

    async def _exec():
        updated = await service.record_renewal_decision(
            db,
            cycle=cycle,
            contract=contract,
            payload=payload,
            actor=current_user,
            expected_version=expected_version,
            request_path=request.url.path,
            request_method=request.method,
            commit=False,
        )
        return ReviewCycleOut.model_validate(updated), {"ETag": format_etag(updated.version)}

    return await run_idempotent(
        db,
        actor=current_user,
        method="POST",
        path=f"/api/v1/review-cycles/{cycle.id}/renewal-decision",
        idempotency_key=idempotency_key,
        request_hash=compute_request_hash(
            {"if_match": expected_version, "body": payload.model_dump(mode="json")}
        ),
        status_code=status.HTTP_200_OK,
        execute=_exec,
    )


@router.post("/review-cycles/{cycle_id}/notice", response_model=ReviewCycleOut)
async def post_review_notice(
    payload: ReviewNoticeRequest,
    request: Request,
    if_match: str | None = Header(default=None, alias="If-Match"),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    current_user: User = Depends(get_current_user),
    resolved: tuple[ReviewCycle, Contract] = Depends(valid_visible_cycle),
    db: AsyncSession = Depends(get_db),
):
    """Record notice-sent proof for a decided RENEWAL cycle."""
    cycle, contract = resolved
    expected_version = parse_if_match(if_match)

    async def _exec():
        updated = await service.record_notice_proof(
            db,
            cycle=cycle,
            contract=contract,
            payload=payload,
            actor=current_user,
            expected_version=expected_version,
            request_path=request.url.path,
            request_method=request.method,
            commit=False,
        )
        return ReviewCycleOut.model_validate(updated), {"ETag": format_etag(updated.version)}

    return await run_idempotent(
        db,
        actor=current_user,
        method="POST",
        path=f"/api/v1/review-cycles/{cycle.id}/notice",
        idempotency_key=idempotency_key,
        request_hash=compute_request_hash(
            {"if_match": expected_version, "body": payload.model_dump(mode="json")}
        ),
        status_code=status.HTTP_200_OK,
        execute=_exec,
    )
