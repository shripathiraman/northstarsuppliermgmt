"""Configuration for knowledge retrieval (RAG) and optional answer generation (CC-10)."""

from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core.config import BACKEND_DIR


class KnowledgeSettings(BaseSettings):
    """Runtime settings for chunking, embeddings, hybrid retrieval, and answer generation."""

    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    rag_mode: Literal["hybrid", "keyword"] = "hybrid"
    chunk_strategy: Literal["structure_recursive", "fixed"] = "structure_recursive"
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    fastembed_cache_dir: str = str(BACKEND_DIR / ".cache" / "fastembed")
    rag_min_score: float = 0.015
    rag_keyword_min_sim: float = 0.18

    # T4b optional answer generation (Groq)
    answer_provider: Literal["extractive", "groq"] = "extractive"
    groq_api_key: str = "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"
    groq_model: str = "openai/gpt-oss-120b"


@lru_cache
def get_knowledge_settings() -> KnowledgeSettings:
    """Return cached knowledge settings instance."""
    return KnowledgeSettings()
