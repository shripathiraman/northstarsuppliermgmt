"""Read-only tool registry and in-process executors for Northstar Assistant (CC-11 T1)."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any, Literal

from pydantic import Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.assistant.schemas import (
    AssistantDataResult,
    AssistantRefusal,
    AssistantScope,
)
from app.contracts.buckets import business_today
from app.contracts.models import Contract
from app.contracts.repository import list_visible_contracts, visibility_predicate
from app.contracts.schemas import ContractListItemOut
from app.core.config import get_core_settings
from app.core.enums import COMPLIANCE_DOC_TYPES, DocumentOwnerType
from app.core.schemas import StrictSchema
from app.documents import service as document_service
from app.knowledge.embed import Embedder
from app.knowledge.generate import AnswerGenerator
from app.knowledge.schemas import RagQueryRequest, RagQueryResponse
from app.knowledge.service import query_knowledge
from app.reviews import service as review_service
from app.suppliers import service as supplier_service
from app.suppliers.models import Supplier
from app.users.models import User


class SearchDocumentsArgs(StrictSchema):
    """Arguments for searching authorized contract and library documents."""

    question: str = Field(min_length=3, max_length=500)


class ListDueRenewalsArgs(StrictSchema):
    """Arguments for listing contracts with upcoming notice deadlines."""

    days: int = Field(default=90, ge=1, le=365)


class ListMyPendingReviewsArgs(StrictSchema):
    """Arguments for listing contracts awaiting the current user's review step."""


class GetContractArgs(StrictSchema):
    """Arguments for looking up a visible contract by reference or search text."""

    contract_ref: str | None = Field(default=None, max_length=40)
    query: str | None = Field(default=None, max_length=200)


class GetSupplierArgs(StrictSchema):
    """Arguments for looking up a supplier by code or name."""

    supplier_code: str | None = Field(default=None, max_length=40)
    name: str | None = Field(default=None, max_length=200)


class ListExpiringComplianceArgs(StrictSchema):
    """Arguments for listing expiring supplier compliance certificates."""

    days: int = Field(default=60, ge=1, le=365)


class RefuseArgs(StrictSchema):
    """Arguments for refusing a write request or out-of-scope request."""

    reason_code: Literal["WRITE_REQUEST", "OUT_OF_SCOPE"] = "WRITE_REQUEST"


@dataclass(frozen=True, slots=True)
class ToolExecutionResult:
    """Normalized output from executing one assistant tool."""

    route: Literal["rag", "tool", "refuse"]
    tool_name: str
    args: dict[str, Any]
    rag: RagQueryResponse | None = None
    data: AssistantDataResult | None = None
    refusal: AssistantRefusal | None = None
    result_count: int = 0


ToolExecutor = Callable[..., Awaitable[ToolExecutionResult]]


@dataclass(frozen=True, slots=True)
class ToolSpec:
    """Metadata and schema for a single assistant tool."""

    name: str
    description: str
    args_model: type[StrictSchema]
    executor: ToolExecutor


def _json_dumps_safe(obj: Any) -> dict[str, Any]:
    """Convert Pydantic models / dates / Decimals into plain JSON-serializable dicts."""
    if hasattr(obj, "model_dump"):
        return obj.model_dump(mode="json")
    return dict(obj)


async def _exec_search_documents(
    db: AsyncSession,
    user: User,
    args: SearchDocumentsArgs,
    *,
    scope: AssistantScope | None,
    embedder: Embedder | None,
    generator: AnswerGenerator | None,
    path: str,
    method: str,
) -> ToolExecutionResult:
    rag_req = RagQueryRequest(
        question=args.question,
        contract_id=scope.id if scope and scope.type == "contract" else None,
        supplier_id=scope.id if scope and scope.type == "supplier" else None,
    )
    rag = await query_knowledge(
        db,
        user=user,
        body=rag_req,
        embedder=embedder,
        generator=generator,
        path=path,
        method=method,
    )
    return ToolExecutionResult(
        route="rag",
        tool_name="search_documents",
        args=args.model_dump(mode="json"),
        rag=rag,
        result_count=len(rag.citations),
    )


async def _exec_list_due_renewals(
    db: AsyncSession,
    user: User,
    args: ListDueRenewalsArgs,
    **_: Any,
) -> ToolExecutionResult:
    items = await review_service.list_due_reviews(db, user, days=args.days)
    serialized = [_json_dumps_safe(item) for item in items]
    return ToolExecutionResult(
        route="tool",
        tool_name="list_due_renewals",
        args=args.model_dump(mode="json"),
        data=AssistantDataResult(
            kind="due_renewals",
            items=serialized,
            total=len(serialized),
            link="/workspace",
        ),
        result_count=len(serialized),
    )


async def _exec_list_my_pending_reviews(
    db: AsyncSession,
    user: User,
    args: ListMyPendingReviewsArgs,
    **_: Any,
) -> ToolExecutionResult:
    rows, total = await list_visible_contracts(
        db,
        user,
        business_today(),
        bucket="AWAITING_ME",
        page=1,
        size=25,
    )
    serialized = [ContractListItemOut.model_validate(r).model_dump(mode="json") for r in rows]
    return ToolExecutionResult(
        route="tool",
        tool_name="list_my_pending_reviews",
        args={},
        data=AssistantDataResult(
            kind="pending_reviews",
            items=serialized,
            total=total,
            link="/workspace",
        ),
        result_count=len(serialized),
    )


async def _exec_get_contract(
    db: AsyncSession,
    user: User,
    args: GetContractArgs,
    *,
    scope: AssistantScope | None,
    **_: Any,
) -> ToolExecutionResult:
    q = (args.contract_ref or args.query or "").strip()
    if not q and scope and scope.type == "contract":
        contract = await db.scalar(
            select(Contract).where(Contract.id == scope.id, visibility_predicate(user))
        )
        q = contract.contract_ref if contract is not None else str(scope.id)

    rows, _ = await list_visible_contracts(
        db,
        user,
        business_today(),
        q=q or None,
        page=1,
        size=10,
    )
    serialized = [ContractListItemOut.model_validate(r).model_dump(mode="json") for r in rows]

    if not serialized:
        return ToolExecutionResult(
            route="tool",
            tool_name="get_contract",
            args=args.model_dump(mode="json"),
            data=AssistantDataResult(
                kind="not_found",
                items=[],
                total=0,
                message="I couldn't find a contract you can access matching that query.",
            ),
            result_count=0,
        )

    exact = None
    if args.contract_ref:
        ref_upper = args.contract_ref.strip().upper()
        exact = next(
            (i for i in serialized if str(i.get("contract_ref", "")).upper() == ref_upper),
            None,
        )
    chosen = exact or (serialized[0] if len(serialized) == 1 else None)
    if chosen is not None:
        return ToolExecutionResult(
            route="tool",
            tool_name="get_contract",
            args=args.model_dump(mode="json"),
            data=AssistantDataResult(
                kind="contract",
                items=[chosen],
                total=1,
                link=f"/contracts/{chosen['id']}",
            ),
            result_count=1,
        )

    candidates = serialized[:5]
    return ToolExecutionResult(
        route="tool",
        tool_name="get_contract",
        args=args.model_dump(mode="json"),
        data=AssistantDataResult(
            kind="candidates",
            items=candidates,
            total=len(serialized),
            message="Multiple visible contracts matched. Did you mean one of these?",
        ),
        result_count=len(candidates),
    )


async def _exec_get_supplier(
    db: AsyncSession,
    user: User,
    args: GetSupplierArgs,
    *,
    scope: AssistantScope | None,
    **_: Any,
) -> ToolExecutionResult:
    q = (args.supplier_code or args.name or "").strip()
    if not q and scope and scope.type == "supplier":
        sup = await db.scalar(select(Supplier).where(Supplier.id == scope.id))
        q = sup.supplier_code if sup is not None else ""

    items, total = await supplier_service.list_suppliers(
        db,
        user,
        q=q or None,
        page=1,
        size=10,
    )
    if not items:
        return ToolExecutionResult(
            route="tool",
            tool_name="get_supplier",
            args=args.model_dump(mode="json"),
            data=AssistantDataResult(
                kind="not_found",
                items=[],
                total=0,
                message="I couldn't find a supplier matching that query.",
            ),
            result_count=0,
        )

    exact = None
    if args.supplier_code:
        code_upper = args.supplier_code.strip().upper()
        exact = next((s for s in items if s.supplier_code.upper() == code_upper), None)
    elif args.name:
        name_lower = args.name.strip().lower()
        exact = next((s for s in items if s.name.lower() == name_lower), None)

    chosen = exact or (items[0] if len(items) == 1 else None)
    if chosen is not None:
        sup_row = await supplier_service.get_supplier(db, chosen.id)
        overview = await supplier_service.get_supplier_overview(db, sup_row, user)
        return ToolExecutionResult(
            route="tool",
            tool_name="get_supplier",
            args=args.model_dump(mode="json"),
            data=AssistantDataResult(
                kind="supplier",
                items=[overview.model_dump(mode="json")],
                total=1,
                link=f"/suppliers/{chosen.id}",
            ),
            result_count=1,
        )

    candidates = [s.model_dump(mode="json") for s in items[:5]]
    return ToolExecutionResult(
        route="tool",
        tool_name="get_supplier",
        args=args.model_dump(mode="json"),
        data=AssistantDataResult(
            kind="candidates",
            items=candidates,
            total=total,
            message="Multiple suppliers matched. Did you mean one of these?",
        ),
        result_count=len(candidates),
    )


async def _exec_list_expiring_compliance(
    db: AsyncSession,
    user: User,
    args: ListExpiringComplianceArgs,
    **_: Any,
) -> ToolExecutionResult:
    items, total = await document_service.list_documents(
        db,
        user,
        owner_type=DocumentOwnerType.SUPPLIER,
        doc_types=sorted(COMPLIANCE_DOC_TYPES, key=lambda d: d.value),
        expiring_within_days=args.days,
        page=1,
        size=25,
    )
    serialized = [i.model_dump(mode="json") for i in items]
    return ToolExecutionResult(
        route="tool",
        tool_name="list_expiring_compliance",
        args=args.model_dump(mode="json"),
        data=AssistantDataResult(
            kind="expiring_compliance",
            items=serialized,
            total=total,
            link="/documents",
        ),
        result_count=len(serialized),
    )


async def _exec_refuse(
    db: AsyncSession,
    user: User,
    args: RefuseArgs,
    *,
    scope: AssistantScope | None,
    **_: Any,
) -> ToolExecutionResult:
    if scope and scope.type == "contract":
        link_label = "Open contract"
        link_path = f"/contracts/{scope.id}"
    elif scope and scope.type == "supplier":
        link_label = "Open supplier"
        link_path = f"/suppliers/{scope.id}"
    else:
        link_label = "Open workspace"
        link_path = "/workspace"

    msg = (
        "I can't make changes. You can do this on the contract page – Review cycle → Start renewal."
        if args.reason_code == "WRITE_REQUEST"
        else "I can only answer questions about your Northstar contracts, suppliers, and policies."
    )
    return ToolExecutionResult(
        route="refuse",
        tool_name="refuse",
        args=args.model_dump(mode="json"),
        refusal=AssistantRefusal(
            reason_code=args.reason_code,
            message=msg,
            link_label=link_label,
            link_path=link_path,
        ),
        result_count=0,
    )


TOOLS: dict[str, ToolSpec] = {
    "search_documents": ToolSpec(
        name="search_documents",
        description="Read-only: search authorized contract agreements, attachments, supplier compliance docs, and library policies. Use for any question about what a contract says (notice period, termination, liability, payment terms, clauses), even when it names a contract_ref.",
        args_model=SearchDocumentsArgs,
        executor=_exec_search_documents,
    ),
    "list_due_renewals": ToolSpec(
        name="list_due_renewals",
        description="Read-only: list visible contracts with notice deadlines within the next N days (default 90).",
        args_model=ListDueRenewalsArgs,
        executor=_exec_list_due_renewals,
    ),
    "list_my_pending_reviews": ToolSpec(
        name="list_my_pending_reviews",
        description="Read-only: list contracts where the signed-in user currently holds an active IN_REVIEW step.",
        args_model=ListMyPendingReviewsArgs,
        executor=_exec_list_my_pending_reviews,
    ),
    "get_contract": ToolSpec(
        name="get_contract",
        description="Read-only: look up a visible contract by contract_ref (NS-YYYY-nnnn) or title/supplier query and return its summary card (supplier, status, notice deadline). Do not use for questions about clauses or terms; use search_documents.",
        args_model=GetContractArgs,
        executor=_exec_get_contract,
    ),
    "get_supplier": ToolSpec(
        name="get_supplier",
        description="Read-only: look up a supplier by supplier_code (SUP-nnnn) or name, returning status, risk, and visible contracts.",
        args_model=GetSupplierArgs,
        executor=_exec_get_supplier,
    ),
    "list_expiring_compliance": ToolSpec(
        name="list_expiring_compliance",
        description="Read-only: list supplier compliance certificates (ISO, insurance, DPA) expiring within N days (default 60).",
        args_model=ListExpiringComplianceArgs,
        executor=_exec_list_expiring_compliance,
    ),
    "refuse": ToolSpec(
        name="refuse",
        description="Refuse any request to create, modify, approve, reject, return, sign, renew, upload, archive, or block anything.",
        args_model=RefuseArgs,
        executor=_exec_refuse,
    ),
}


def openai_tool_schemas() -> list[dict[str, Any]]:
    """Return OpenAI-compatible function-calling tool definitions for GroqRouter."""
    defs: list[dict[str, Any]] = []
    for spec in TOOLS.values():
        schema = spec.args_model.model_json_schema()
        schema.pop("title", None)
        defs.append(
            {
                "type": "function",
                "function": {
                    "name": spec.name,
                    "description": spec.description,
                    "parameters": {
                        "type": "object",
                        "properties": {
                            **schema.get("properties", {}),
                            "standalone_question": {
                                "type": "string",
                                "description": "Self-contained standalone version of the user's question (resolving follow-ups).",
                            },
                        },
                        "required": [*schema.get("required", []), "standalone_question"],
                        "additionalProperties": False,
                    },
                },
            }
        )
    return defs


async def execute_tool(
    db: AsyncSession,
    user: User,
    *,
    name: str,
    raw_args: dict[str, Any],
    scope: AssistantScope | None = None,
    embedder: Embedder | None = None,
    generator: AnswerGenerator | None = None,
    path: str | None = None,
    method: str = "POST",
) -> ToolExecutionResult:
    """Validate tool arguments and execute the named read-only tool as current_user."""
    spec = TOOLS.get(name)
    if spec is None:
        raise ValueError(f"Unknown assistant tool: {name!r}")
    validated = spec.args_model.model_validate(raw_args)
    api_path = path or f"{get_core_settings().api_v1_prefix}/assistant/turn"
    return await spec.executor(
        db,
        user,
        validated,
        scope=scope,
        embedder=embedder,
        generator=generator,
        path=api_path,
        method=method,
    )
