"""Configuration and domain rules for the unified ReviewCycle package (CC-06)."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core.config import BACKEND_DIR
from app.core.enums import ApproverRole, ContractCategory


class ReviewSettings(BaseSettings):
    """Configurable thresholds and deadline buffers for ReviewCycles."""

    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    finance_review_threshold: int = 100_000
    review_due_buffer_days: int = 14
    renewal_window_days: int = 120
    escalation_notice_days: int = 14
    reminder_before_due_days: int = 2


@lru_cache
def get_review_settings() -> ReviewSettings:
    """Return cached ReviewCycle settings."""
    return ReviewSettings()


SECURITY_TRIGGER_CATEGORIES: frozenset[ContractCategory] = frozenset(
    {
        ContractCategory.IT_SERVICES,
        ContractCategory.SOFTWARE,
        ContractCategory.CLOUD_HOSTING,
    }
)

ROLE_CHECKLISTS: dict[ApproverRole, list[dict[str, str]]] = {
    ApproverRole.LEGAL: [
        {"key": "liability", "label": "Liability cap & indemnities verified"},
        {"key": "termination", "label": "Termination notice & cure clauses verified"},
        {"key": "data_protection", "label": "Data protection / DPA obligations verified"},
    ],
    ApproverRole.FINANCE: [
        {"key": "price", "label": "Pricing, schedule & currency verified"},
        {"key": "uplift", "label": "Indexation / uplift cap verified"},
        {"key": "budget", "label": "Budget owner & cost centre approved"},
    ],
    ApproverRole.SECURITY: [
        {"key": "data_handling", "label": "Data handling & residency controls verified"},
        {"key": "certificates", "label": "Security certifications (ISO 27001 / SOC 2) verified"},
    ],
    ApproverRole.PROCUREMENT: [
        {"key": "commercial_scope", "label": "Commercial scope & SLA deliverables verified"},
        {"key": "supplier_onboarding", "label": "Supplier compliance & ERP reference verified"},
    ],
}
