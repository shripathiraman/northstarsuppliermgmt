"""Test doubles shared by the backend tests (CC-15: moved out of app code)."""

import hashlib
import math
import re

from app.knowledge.embed import _validate_dim
from app.knowledge.models import EMBEDDING_DIM

_TOKEN_RE = re.compile(r"[a-z0-9]+")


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
