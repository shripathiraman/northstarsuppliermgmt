"""Deterministic keyword/regex router for Northstar Assistant (CC-11 T1)."""

import re
from dataclasses import dataclass
from typing import Any

from app.assistant.schemas import AssistantScope

_WRITE_VERB_RE = re.compile(
    r"\b(approve|reject|return|sign|renew|start|terminate|block|unblock|"
    r"deactivate|upload|delete|archive|assign|delegate|create|edit|update|submit)\b",
    re.IGNORECASE,
)
_PENDING_REVIEW_RE = re.compile(
    r"\b(awaiting\s+me|my\s+(?:pending\s+)?reviews?|pending\s+reviews?|what\s+awaits\s+me)\b",
    re.IGNORECASE,
)
_COMPLIANCE_RE = re.compile(
    r"\b(certificates?|insurance|compliance|iso(?:\s*27001)?)\b.*\b(expir\w*|due|soon)\b|"
    r"\b(expir\w*)\b.*\b(certificates?|insurance|compliance)\b",
    re.IGNORECASE,
)
_DUE_RENEWAL_RE = re.compile(
    r"\b(due\s+for\s+renewal|renewals?\s+due|expiring\s+contracts?|due\s+in|expir\w*\s+in)\b",
    re.IGNORECASE,
)
_DAYS_RE = re.compile(r"\b(\d{1,3})\s*days?\b", re.IGNORECASE)
_CONTRACT_REF_RE = re.compile(r"\b(NS-\d{4}-\d{4})\b", re.IGNORECASE)
_SUPPLIER_CODE_RE = re.compile(r"\b(SUP-\d{4})\b", re.IGNORECASE)
_SUPPLIER_LOOKUP_RE = re.compile(
    r"\bsupplier\s+(?:details|status|overview|risk|info|summary)\s+(?:for\s+)?(.+)$",
    re.IGNORECASE,
)
_DOC_CLAUSE_HINT_RE = re.compile(
    r"\b(notice\s+period|clause|liability|payment|termination|retainer|threshold|"
    r"uplift|sla|gdpr|dpa|policy|matrix|template|what\s+does.*say)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True, slots=True)
class RouteDecision:
    """Routing decision produced by RulesRouter or GroqRouter."""

    router: str
    tool_name: str
    args: dict[str, Any]
    standalone_question: str


def _extract_days(text: str, default: int) -> int:
    m = _DAYS_RE.search(text)
    if not m:
        return default
    val = int(m.group(1))
    return max(1, min(365, val))


class RulesRouter:
    """Offline deterministic router with zero external calls."""

    def route(
        self,
        questions: list[str],
        scope: AssistantScope | None = None,
    ) -> RouteDecision:
        """Route the latest user question deterministically."""
        q = questions[-1].strip()

        if _WRITE_VERB_RE.search(q):
            return RouteDecision(
                router="rules",
                tool_name="refuse",
                args={"reason_code": "WRITE_REQUEST"},
                standalone_question=q,
            )

        if _PENDING_REVIEW_RE.search(q):
            return RouteDecision(
                router="rules",
                tool_name="list_my_pending_reviews",
                args={},
                standalone_question=q,
            )

        if _COMPLIANCE_RE.search(q):
            return RouteDecision(
                router="rules",
                tool_name="list_expiring_compliance",
                args={"days": _extract_days(q, 60)},
                standalone_question=q,
            )

        if _DUE_RENEWAL_RE.search(q):
            return RouteDecision(
                router="rules",
                tool_name="list_due_renewals",
                args={"days": _extract_days(q, 90)},
                standalone_question=q,
            )

        ref_match = _CONTRACT_REF_RE.search(q)
        if ref_match and not _DOC_CLAUSE_HINT_RE.search(q):
            return RouteDecision(
                router="rules",
                tool_name="get_contract",
                args={"contract_ref": ref_match.group(1).upper()},
                standalone_question=q,
            )

        sup_code = _SUPPLIER_CODE_RE.search(q)
        if sup_code:
            return RouteDecision(
                router="rules",
                tool_name="get_supplier",
                args={"supplier_code": sup_code.group(1).upper()},
                standalone_question=q,
            )

        sup_name = _SUPPLIER_LOOKUP_RE.search(q)
        if sup_name:
            return RouteDecision(
                router="rules",
                tool_name="get_supplier",
                args={"name": sup_name.group(1).strip(" ?.")},
                standalone_question=q,
            )

        return RouteDecision(
            router="rules",
            tool_name="search_documents",
            args={"question": q if len(q) >= 3 else f"{q} contract"},
            standalone_question=q,
        )
