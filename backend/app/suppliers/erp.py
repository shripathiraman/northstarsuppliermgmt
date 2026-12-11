"""Simulated ERP supplier master (Q55, Q56, Q81).

The ERP stays the official supplier master. For the MVP the integration is simulated:
``MockErpAdapter`` reads a synthetic JSON file. Set ``ERP_MOCK_FAIL=true`` to simulate an
outage so the failure and retry path can be demonstrated.
"""

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Protocol

from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core.exceptions import AppError

BACKEND_DIR = Path(__file__).resolve().parent.parent.parent


class ErpSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env", env_file_encoding="utf-8", extra="ignore"
    )

    erp_mock_fail: bool = False
    erp_data_file: Path = BACKEND_DIR / "data" / "erp_suppliers.json"


@lru_cache
def get_erp_settings() -> ErpSettings:
    return ErpSettings()


@dataclass(frozen=True)
class ErpSupplier:
    erp_reference: str
    name: str
    country: str
    category: str
    contact_name: str | None = None
    contact_email: str | None = None


class ErpSupplierAdapter(Protocol):
    def search(self, query: str, limit: int = 20) -> list[ErpSupplier]: ...

    def get(self, erp_reference: str) -> ErpSupplier | None: ...


class MockErpAdapter:
    """Reads the synthetic supplier master; raises 503 ERP_UNAVAILABLE when told to fail."""

    def __init__(self, settings: ErpSettings) -> None:
        self._settings = settings

    def _records(self) -> list[ErpSupplier]:
        if self._settings.erp_mock_fail:
            raise AppError(
                503,
                "ERP_UNAVAILABLE",
                "The ERP supplier service is unavailable (simulated). Try again shortly.",
            )
        data = json.loads(Path(self._settings.erp_data_file).read_text(encoding="utf-8"))
        return [ErpSupplier(**row) for row in data["suppliers"]]

    def search(self, query: str, limit: int = 20) -> list[ErpSupplier]:
        needle = query.strip().lower()
        records = self._records()
        if not needle:
            return records[:limit]
        return [
            r for r in records if needle in r.name.lower() or needle in r.erp_reference.lower()
        ][:limit]

    def get(self, erp_reference: str) -> ErpSupplier | None:
        key = erp_reference.strip().upper()
        return next((r for r in self._records() if r.erp_reference.upper() == key), None)


def get_erp_adapter() -> ErpSupplierAdapter:
    return MockErpAdapter(get_erp_settings())


def validate_against_erp(
    adapter: ErpSupplierAdapter, *, erp_reference: str, name: str, country: str
) -> ErpSupplier:
    """ERP is the master for supplier identity: the reference must exist and name/country match."""
    record = adapter.get(erp_reference)
    if record is None:
        raise AppError(
            422,
            "ERP_REFERENCE_NOT_FOUND",
            "This ERP reference does not exist in the ERP supplier master.",
            details=[{"field": "erp_reference", "issue": "not found in ERP"}],
        )
    mismatched = []
    if record.name.strip().lower() != name.strip().lower():
        mismatched.append("name")
    if record.country.upper() != country.strip().upper():
        mismatched.append("country")
    if mismatched:
        raise AppError(
            422,
            "ERP_DATA_MISMATCH",
            f"ERP is the master for supplier name and country. ERP has: {record.name} ({record.country}).",
            details=[{"field": f, "issue": "does not match ERP"} for f in mismatched],
        )
    return record
