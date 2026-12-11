"""Optional grounded answer generation via Groq with strict citation & confidentiality guards (CC-10 T4b)."""

import logging
import re
from dataclasses import dataclass
from typing import Literal, Protocol

import httpx

from app.knowledge.config import get_knowledge_settings
from app.knowledge.repository import RetrievedChunk

logger = logging.getLogger(__name__)
_CITATION_REF_RE = re.compile(r"\[(\d+)\]")
GROQ_CHAT_URL = "https://api.groq.com/openai/v1/chat/completions"


@dataclass(frozen=True, slots=True)
class GeneratedAnswer:
    """Result of answer generation (or fallback to extractive)."""

    text: str
    answer_kind: Literal["extractive", "generated"]
    reason: str | None = None


class AnswerGenerator(Protocol):
    """Protocol for optional LLM answer generators (injectable in tests)."""

    async def generate(
        self,
        question: str,
        chunks: list[RetrievedChunk],
        extractive_fallback: str,
    ) -> GeneratedAnswer:
        """Return a grounded answer or fall back to extractive_fallback."""
        ...


def _validate_citations(text: str, max_n: int) -> bool:
    """Ensure answer contains valid [1..max_n] citations and no out-of-range refs."""
    cleaned = text.strip()
    if not cleaned:
        return False
    refs = [int(m.group(1)) for m in _CITATION_REF_RE.finditer(cleaned)]
    if not refs:
        return False
    return all(1 <= r <= max_n for r in refs)


class ExtractiveOnlyGenerator:
    """Default generator returning the extractive answer with zero external calls."""

    async def generate(
        self,
        question: str,
        chunks: list[RetrievedChunk],
        extractive_fallback: str,
    ) -> GeneratedAnswer:
        return GeneratedAnswer(text=extractive_fallback, answer_kind="extractive", reason=None)


class GroqAnswerGenerator:
    """Groq OpenAI-compatible chat generator with confidential-source and citation guards."""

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

    async def generate(
        self,
        question: str,
        chunks: list[RetrievedChunk],
        extractive_fallback: str,
    ) -> GeneratedAnswer:
        if any(c.is_confidential for c in chunks):
            return GeneratedAnswer(
                text=extractive_fallback,
                answer_kind="extractive",
                reason="confidential_source",
            )

        if not self._api_key:
            return GeneratedAnswer(text=extractive_fallback, answer_kind="extractive")

        context_lines = [
            f"[{i}] ({c.title}, v{c.version_no} {c.version_status}): {c.text}"
            for i, c in enumerate(chunks, start=1)
        ]
        system_prompt = (
            "You are Northstar's contract assistant. Answer the question using ONLY the numbered "
            "passages below. Cite [n] for every factual sentence. Never invent facts or citations. "
            "If the passages do not answer the question, reply exactly: "
            "'This is not in the documents you can access.'"
        )
        user_prompt = f"Question: {question}\n\nPassages:\n" + "\n\n".join(context_lines)

        payload = {
            "model": self._model,
            "temperature": 0.0,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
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
                logger.warning("Groq API returned status %s; using extractive fallback", resp.status_code)
                return GeneratedAnswer(text=extractive_fallback, answer_kind="extractive")
            data = resp.json()
            content = (
                data.get("choices", [{}])[0].get("message", {}).get("content", "") or ""
            ).strip()
        except Exception:
            logger.warning("Groq API call failed; using extractive fallback", exc_info=True)
            return GeneratedAnswer(text=extractive_fallback, answer_kind="extractive")

        if not _validate_citations(content, len(chunks)):
            logger.warning("Groq answer failed citation validation; using extractive fallback")
            return GeneratedAnswer(text=extractive_fallback, answer_kind="extractive")

        return GeneratedAnswer(text=content, answer_kind="generated", reason=None)


def get_answer_generator() -> AnswerGenerator:
    """FastAPI dependency returning GroqAnswerGenerator when configured, else ExtractiveOnly."""
    settings = get_knowledge_settings()
    if settings.answer_provider == "groq" and settings.groq_api_key:
        return GroqAnswerGenerator(
            api_key=settings.groq_api_key,
            model=settings.groq_model,
        )
    return ExtractiveOnlyGenerator()
