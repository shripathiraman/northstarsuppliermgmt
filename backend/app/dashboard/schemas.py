"""Dashboard response schemas (CC-12 Portfolio overview)."""

import uuid
from datetime import date
from decimal import Decimal
from typing import Literal

from app.core.enums import ContractStatus
from app.core.schemas import OrmSchema

NeedsActionReason = Literal["AT_RISK", "AWAITING_ME", "DUE_SOON"]


class LiveValueOut(OrmSchema):
    """Sum of live (SIGNED/ACTIVE, not expired) contract values in one currency."""

    currency: str
    amount: Decimal
    contracts: int


class DashboardKpisOut(OrmSchema):
    live_value: list[LiveValueOut]
    live_without_value: int
    active_contracts: int
    notice_90_days: int
    at_risk: int
    awaiting_me: int
    open_review_cycles: int


class NeedsActionItemOut(OrmSchema):
    contract_id: uuid.UUID
    contract_ref: str
    title: str
    supplier_name: str
    owner_name: str
    status: ContractStatus
    notice_deadline: date
    days_to_notice: int
    reason: NeedsActionReason


class DashboardSummaryOut(OrmSchema):
    """GET /dashboard/summary: figures for the signed-in user's visible contracts only."""

    as_of: date
    kpis: DashboardKpisOut
    needs_action: list[NeedsActionItemOut]
    needs_action_total: int
