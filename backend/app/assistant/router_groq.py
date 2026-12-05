"""Groq function-calling router with follow-up rewrite and deterministic fallback (CC-11 T2)."""

import json
import logging
from typing import Any, Protocol

import httpx

from app.assistant.router_rules import DOC_CLAUSE_HINT_RE, RouteDecision, RulesRouter
from app.assistant.schemas import AssistantScope
from app.assistant.tools import TOOLS, openai_tool_schemas
from app.knowledge.config import get_knowledge_settings
from app.knowledge.generate import GROQ_CHAT_URL

logger = logging.getLogger(__name__)


class AssistantRouter(Protocol):
    """Protocol for assistant routers (GroqRouter or RulesRouter)."""

    async def route(
        self,
        questions: list[str],
        scope: AssistantScope | None = None,
    ) -> RouteDecision:
        """Choose a tool + validated arguments + standalone_question."""
        ...


class AsyncRulesRouter:
    """Async wrapper around RulesRouter for dependency injection."""

    def __init__(self) -> None:
        self._rules = RulesRouter()

    async def route(
        self,
        questions: list[str],
        scope: AssistantScope | None = None,
    ) -> RouteDecision:
        return self._rules.route(questions, scope)


class GroqRouter:
    """Routes user questions via Groq function-calling, falling back to RulesRouter on any error."""

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        transport: httpx.AsyncBaseTransport | None = None,
        timeout: float = 10.0,
    ) -> None:
        self._api_key = api_key
        self._model = model
        self._transport = transport
        self._timeout = timeout
        self._fallback = RulesRouter()

    async def route(
        self,
        questions: list[str],
        scope: AssistantScope | None = None,
    ) -> RouteDecision:
        if not self._api_key:
            return self._fallback.route(questions, scope)

        scope_label = f"Scope: {scope.type}" if scope is not None else "Scope: workspace"
        system_prompt = (
            "You are Northstar's read-only routing assistant. Choose exactly one tool for the user's "
            "latest question. Rewrite follow-up questions (e.g. 'and for Meridian?') into a self-contained "
            "standalone_question using the prior user questions. Always choose `refuse` if the user asks "
            "to approve, reject, return, sign, renew, start, upload, archive, assign, or block anything. "
            f"Current UI context: {scope_label}."
        )
        messages: list[dict[str, str]] = [{"role": "system", "content": system_prompt}]
        for q in questions[-6:]:
            messages.append({"role": "user", "content": q})

        payload: dict[str, Any] = {
            "model": self._model,
            "temperature": 0,
            "messages": messages,
            "tools": openai_tool_schemas(),
            "tool_choice": "required",
        }
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }

        try:
            async with httpx.AsyncClient(
                transport=self._transport, timeout=self._timeout
            ) as client:
                resp = await client.post(GROQ_CHAT_URL, json=payload, headers=headers)
            if resp.status_code != 200:
                logger.warning("Groq router returned HTTP %s; falling back to rules", resp.status_code)
                return self._fallback.route(questions, scope)

            data = resp.json()
            tool_calls = (
                data.get("choices", [{}])[0].get("message", {}).get("tool_calls") or []
            )
            if not tool_calls:
                return self._fallback.route(questions, scope)

            fn = tool_calls[0].get("function") or {}
            tool_name = fn.get("name")
            if not isinstance(tool_name, str) or tool_name not in TOOLS:
                logger.warning("Groq router chose unknown tool %r; falling back to rules", tool_name)
                return self._fallback.route(questions, scope)

            raw_args = json.loads(fn.get("arguments") or "{}")
            if not isinstance(raw_args, dict):
                return self._fallback.route(questions, scope)

            standalone = str(raw_args.pop("standalone_question", "") or "").strip()
            if not standalone:
                standalone = questions[-1].strip()

            # AC-22.17: clause questions about a contract are answered from its documents,
            # matching RulesRouter; get_contract would only return the contract card.
            if tool_name == "get_contract" and DOC_CLAUSE_HINT_RE.search(standalone):
                tool_name = "search_documents"
                raw_args = {"question": standalone[:500]}

            validated = TOOLS[tool_name].args_model.model_validate(raw_args)
            return RouteDecision(
                router="groq",
                tool_name=tool_name,
                args=validated.model_dump(mode="json"),
                standalone_question=standalone,
            )
        except Exception:
            logger.warning("Groq router failed; falling back to rules", exc_info=True)
            return self._fallback.route(questions, scope)


def get_assistant_router() -> AssistantRouter:
    """FastAPI dependency returning GroqRouter when configured, else AsyncRulesRouter."""
    settings = get_knowledge_settings()
    if settings.answer_provider == "groq" and settings.groq_api_key:
        return GroqRouter(
            api_key=settings.groq_api_key,
            model=settings.groq_model,
        )
    return AsyncRulesRouter()
