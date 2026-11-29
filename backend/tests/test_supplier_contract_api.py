import unittest
from datetime import date
from uuid import UUID, uuid4

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import async_sessionmaker

from backend.app.auth.passwords import hash_password
from backend.app.database import get_engine
from backend.app.errors import ApiError
from backend.app.models.contract import Contract
from backend.app.models.supplier import Supplier
from backend.app.models.user import User
from backend.app.routers.contracts import create_contract, update_contract
from backend.app.routers.suppliers import (
    create_supplier,
    list_suppliers,
    update_supplier,
)
from backend.app.schemas.auth import UserRole
from backend.app.schemas.contract import ContractCreate, ContractUpdate
from backend.app.schemas.supplier import (
    SupplierCreate,
    SupplierStatus,
    SupplierUpdate,
)


class SupplierContractApiIntegrationTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.session_maker = async_sessionmaker(get_engine(), expire_on_commit=False)
        self.session = self.session_maker()
        self.suffix = uuid4().hex[:12]
        self.user_id = uuid4()
        self.supplier_ids: list[UUID] = []
        self.contract_ids: list[UUID] = []
        self.names = [
            f"API test {self.suffix} alpha",
            f"API test {self.suffix} beta",
        ]
        self.session.add(
            User(
                id=self.user_id,
                email=f"api-test-{self.suffix}@northstar.test",
                full_name="API Integration Test",
                role=UserRole.PROCUREMENT.value,
                department="Tests",
                password_hash=hash_password("test-only-password"),
                active=True,
            )
        )
        await self.session.commit()

    async def asyncTearDown(self) -> None:
        await self.session.rollback()
        await self.session.execute(delete(Contract).where(Contract.owner_user_id == self.user_id))
        await self.session.execute(delete(Supplier).where(Supplier.name.in_(self.names)))
        await self.session.execute(delete(User).where(User.id == self.user_id))
        await self.session.commit()
        await self.session.close()

    async def test_supplier_create_duplicate_update_filter_and_pagination(self) -> None:
        first = await create_supplier(
            SupplierCreate(
                name=self.names[0],
                country="lu",
                category=" Test ",
                erp_reference=f"ERP-{self.suffix}",
            ),
            self.session,
        )
        second = await create_supplier(
            SupplierCreate(name=self.names[1], country="LU", category="Test"),
            self.session,
        )
        self.supplier_ids.extend([first.id, second.id])

        self.assertRegex(first.supplier_code, r"^SUP-\d{4,8}$")
        self.assertEqual(first.country, "LU")
        self.assertEqual(first.category, "Test")

        with self.assertRaises(ApiError) as duplicate:
            await create_supplier(
                SupplierCreate(
                    name=self.names[0].upper(),
                    country="LU",
                    category="Test",
                ),
                self.session,
            )
        self.assertEqual(duplicate.exception.code, "SUPPLIER_DUPLICATE")

        with self.assertRaises(ApiError) as duplicate_erp:
            await create_supplier(
                SupplierCreate(
                    name=f"Different {self.suffix}",
                    country="LU",
                    category="Test",
                    erp_reference=f"ERP-{self.suffix}",
                ),
                self.session,
            )
        self.assertEqual(duplicate_erp.exception.code, "ERP_REFERENCE_DUPLICATE")

        page = await list_suppliers(
            self.session,
            q=f"API TEST {self.suffix}",
            supplier_status=None,
            page=1,
            size=1,
        )
        self.assertEqual((page.total, page.page, page.size, len(page.items)), (2, 1, 1, 1))

        updated = await update_supplier(
            first.id,
            SupplierUpdate(status="INACTIVE"),
            self.session,
        )
        self.assertEqual(updated.status, "INACTIVE")
        inactive_page = await list_suppliers(
            self.session,
            q=self.suffix,
            supplier_status=SupplierStatus.INACTIVE,
            page=1,
            size=25,
        )
        self.assertEqual([item.id for item in inactive_page.items], [first.id])

    async def test_contract_reference_validation_search_patch_and_deadline(self) -> None:
        supplier = await create_supplier(
            SupplierCreate(name=self.names[0], country="LU", category="Test"),
            self.session,
        )
        self.supplier_ids.append(supplier.id)

        with self.assertRaises(ApiError) as missing_supplier:
            await create_contract(
                ContractCreate(
                    title="Unknown supplier",
                    supplier_id=uuid4(),
                    owner_user_id=self.user_id,
                    contract_type="SERVICES",
                    start_date=date(2024, 4, 1),
                    expiry_date=date(2027, 3, 31),
                    notice_period_days=60,
                ),
                self.session,
            )
        self.assertEqual(missing_supplier.exception.code, "SUPPLIER_NOT_FOUND")

        with self.assertRaises(ApiError) as missing_owner:
            await create_contract(
                ContractCreate(
                    title="Unknown owner",
                    supplier_id=supplier.id,
                    owner_user_id=uuid4(),
                    contract_type="SERVICES",
                    start_date=date(2024, 4, 1),
                    expiry_date=date(2027, 3, 31),
                    notice_period_days=60,
                ),
                self.session,
            )
        self.assertEqual(missing_owner.exception.code, "OWNER_NOT_FOUND")

        contract = await create_contract(
            ContractCreate(
                title=f"Contract {self.suffix} Support",
                supplier_id=supplier.id,
                owner_user_id=self.user_id,
                contract_type="SERVICES",
                start_date=date(2024, 4, 1),
                expiry_date=date(2027, 3, 31),
                notice_period_days=60,
            ),
            self.session,
        )
        self.contract_ids.append(contract.id)
        self.assertRegex(
            contract.contract_ref,
            rf"^NS-{date.today().year}-\d{{4,8}}$",
        )
        self.assertEqual(contract.notice_deadline, date(2027, 1, 30))

        updated = await update_contract(
            contract.id,
            ContractUpdate(notice_period_days=120),
            self.session,
        )
        self.assertEqual(updated.notice_deadline, date(2026, 12, 1))

        with self.assertRaises(ApiError) as date_range:
            await create_contract(
                ContractCreate(
                    title="Invalid date range",
                    supplier_id=supplier.id,
                    owner_user_id=self.user_id,
                    contract_type="SERVICES",
                    start_date=date(2027, 1, 1),
                    expiry_date=date(2027, 1, 1),
                    notice_period_days=0,
                ),
                self.session,
            )
        self.assertEqual(date_range.exception.code, "INVALID_DATE_RANGE")

        with self.assertRaises(ApiError) as notice:
            await create_contract(
                ContractCreate(
                    title="Notice before start",
                    supplier_id=supplier.id,
                    owner_user_id=self.user_id,
                    contract_type="SERVICES",
                    start_date=date(2026, 11, 1),
                    expiry_date=date(2026, 11, 30),
                    notice_period_days=60,
                ),
                self.session,
            )
        self.assertEqual(notice.exception.code, "NOTICE_BEFORE_START")


if __name__ == "__main__":
    unittest.main()
