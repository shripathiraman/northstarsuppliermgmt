"""Embedding protocol, FastEmbed CPU implementation, and deterministic test embedder (CC-10)."""

import hashlib
import logging
import math
import os
import re
from functools import lru_cache
from typing import Protocol

from app.knowledge.config import get_knowledge_settings
from app.knowledge.models import EMBEDDING_DIM

logger = logging.getLogger(__name__)
_TOKEN_RE = re.compile(r"[a-z0-9]+")


class Embedder(Protocol):
    """Protocol for 384-dimensional text embedders (injectable in tests)."""

    model_name: str

    def passage_embed(self, texts: list[str]) -> list[list[float]]:
        """Embed document passage chunks."""
        ...

    def query_embed(self, query: str) -> list[float]:
        """Embed a user search query."""
        ...


def _validate_dim(vec: list[float], model_name: str) -> list[float]:
    if len(vec) != EMBEDDING_DIM:
        raise ValueError(
            f"Embedder {model_name!r} returned {len(vec)} dimensions; expected {EMBEDDING_DIM}."
        )
    return vec


class FastEmbedEmbedder:
    """Local CPU embedder backed by fastembed (BAAI/bge-small-en-v1.5, 384 dims)."""

    def __init__(self, model_name: str, cache_dir: str) -> None:
        os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
        os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
        from fastembed import TextEmbedding

        self.model_name = model_name
        self._model = TextEmbedding(model_name=model_name, cache_dir=cache_dir)
        probe = next(iter(self._model.query_embed("dimension check"))).tolist()
        _validate_dim(probe, model_name)

    def passage_embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        vectors = [vec.tolist() for vec in self._model.passage_embed(texts)]
        return [_validate_dim(v, self.model_name) for v in vectors]

    def query_embed(self, query: str) -> list[float]:
        vec = next(iter(self._model.query_embed(query))).tolist()
        return _validate_dim(vec, self.model_name)


class FakeEmbedder:
    """Deterministic 384-dim token-projection embedder for fast offline tests."""

    def __init__(self, model_name: str = "fake-bge-small-384", dim: int = EMBEDDING_DIM) -> None:
        self.model_name = model_name
        self._dim = dim

    def _embed_one(self, text: str) -> list[float]:
        vec = [0.0] * self._dim
        tokens = _TOKEN_RE.findall(text.lower())
        if not tokens:
            vec[0] = 1.0
            return _validate_dim(vec, self.model_name)
        for tok in tokens:
            digest = hashlib.sha256(tok.encode("utf-8")).digest()
            idx = int.from_bytes(digest[:4], "little") % self._dim
            sign = 1.0 if (digest[4] & 1) == 0 else -1.0
            vec[idx] += sign
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        unit = [v / norm for v in vec]
        return _validate_dim(unit, self.model_name)

    def passage_embed(self, texts: list[str]) -> list[list[float]]:
        return [self._embed_one(t) for t in texts]

    def query_embed(self, query: str) -> list[float]:
        return self._embed_one(query)


@lru_cache
def _cached_fastembed(model_name: str, cache_dir: str) -> FastEmbedEmbedder:
    return FastEmbedEmbedder(model_name=model_name, cache_dir=cache_dir)


def get_embedder() -> Embedder | None:
    """FastAPI dependency returning the configured embedder, or None in keyword mode."""
    if os.environ.get("NORTHSTAR_DISABLE_FASTEMBED") == "1":
        return None
    settings = get_knowledge_settings()
    if settings.rag_mode == "keyword":
        return None
    try:
        return _cached_fastembed(settings.embedding_model, settings.fastembed_cache_dir)
    except Exception:
        logger.warning(
            "FastEmbed initialization failed; falling back to keyword-only mode",
            exc_info=True,
        )
        return None
