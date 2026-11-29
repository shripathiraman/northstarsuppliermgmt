import asyncio
import hashlib
import os
import tempfile
import zipfile
from dataclasses import dataclass
from datetime import UTC, date, datetime
from io import BytesIO
from pathlib import Path
from uuid import UUID, uuid5
from xml.sax.saxutils import escape

from sqlalchemy import func, inspect, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import Session as SyncSession

from backend.app.auth.passwords import hash_password
from backend.app.config import settings
from backend.app.database import get_engine
from backend.app.models.approval import ContractApproval
from backend.app.models.audit_event import AuditEvent
from backend.app.models.contract import Contract
from backend.app.models.supplier import Supplier
from backend.app.models.user import User
from backend.app.models.version import ContractVersion
from backend.app.schemas.auth import UserRole
from backend.app.services.document_storage import LocalDocumentStorage

_SEED_NAMESPACE = UUID("d5bd30d5-933f-4e8d-a5a2-728c4bb870dd")
_REQUIRED_TABLES = (
    "users",
    "suppliers",
    "contracts",
    "contract_approvals",
    "contract_versions",
    "audit_events",
)


@dataclass(frozen=True)
class SeedUser:
    key: str
    full_name: str
    email: str
    role: UserRole
    department: str


@dataclass(frozen=True)
class SeedSupplier:
    key: str
    code: str
    name: str
    country: str
    category: str


@dataclass(frozen=True)
class SeedContract:
    key: str
    reference: str
    title: str
    supplier_key: str
    owner_key: str
    contract_type: str
    status: str
    expiry_date: date
    notice_period_days: int
    next_action_text: str | None = None
    next_action_owner_key: str | None = None
    next_action_due: date | None = None


@dataclass(frozen=True)
class SeedApproval:
    key: str
    contract_key: str
    approver_key: str
    approver_role: str
    sequence: int
    status: str
    due_date: date | None = None


@dataclass(frozen=True)
class SeedVersion:
    contract_key: str
    version_no: int
    version_status: str
    file_name: str
    mime_type: str
    uploaded_at: datetime


SEED_USERS = (
    SeedUser("U1", "Meera Iyer", "meera.iyer@northstar.test", UserRole.PROCUREMENT, "Procurement"),
    SeedUser("U2", "Daniel Weber", "daniel.weber@northstar.test", UserRole.LEGAL, "Legal"),
    SeedUser("U3", "Sofia Marques", "sofia.marques@northstar.test", UserRole.FINANCE, "Finance"),
    SeedUser("U4", "Lucas Klein", "lucas.klein@northstar.test", UserRole.SECURITY, "IT Security"),
    SeedUser(
        "U5", "Kavya Rao", "kavya.rao@northstar.test", UserRole.BUSINESS_OWNER, "IT Operations"
    ),
    SeedUser(
        "U6", "Tom Becker", "tom.becker@northstar.test", UserRole.BUSINESS_OWNER, "Facilities"
    ),
    SeedUser("U7", "Admin", "admin@northstar.test", UserRole.ADMIN, "IT"),
    SeedUser("U8", "Nina Patel", "nina.patel@northstar.test", UserRole.LEGAL, "Legal"),
)

SEED_SUPPLIERS = (
    SeedSupplier("S1", "SUP-0001", "Apex IT Services", "LU", "IT Services"),
    SeedSupplier("S2", "SUP-0002", "Orbit Logistics", "BE", "Logistics"),
    SeedSupplier("S3", "SUP-0003", "Vertex Software", "DE", "Software"),
    SeedSupplier("S4", "SUP-0004", "Northwind Cloud", "FR", "Cloud Hosting"),
    SeedSupplier("S5", "SUP-0005", "Meridian Facilities", "LU", "Facilities"),
    SeedSupplier("S6", "SUP-0006", "Helix Print", "LU", "Printing"),
)

SEED_CONTRACTS = (
    SeedContract(
        "C1",
        "NS-2026-0001",
        "Apex IT Services – Support Renewal",
        "S1",
        "U5",
        "SERVICES",
        "IN_REVIEW",
        date(2027, 3, 31),
        60,
        "Finance pricing confirmation",
        "U3",
        date(2026, 12, 15),
    ),
    SeedContract(
        "C2",
        "NS-2026-0002",
        "Orbit Logistics – Courier SLA",
        "S2",
        "U6",
        "SLA",
        "IN_REVIEW",
        date(2027, 1, 31),
        45,
        "Renewal decision request to business owner",
        "U1",
        date(2026, 12, 5),
    ),
    SeedContract(
        "C3",
        "NS-2026-0003",
        "Vertex Software – Licence Renewal",
        "S3",
        "U5",
        "LICENCE",
        "IN_REVIEW",
        date(2027, 5, 21),
        90,
        "Security assessment of new licence terms",
        "U4",
        date(2027, 1, 10),
    ),
    SeedContract(
        "C4",
        "NS-2026-0004",
        "Northwind Cloud – Hosting Services",
        "S4",
        "U5",
        "SERVICES",
        "IN_REVIEW",
        date(2027, 2, 4),
        30,
        "Finance budget check",
        "U3",
        date(2026, 12, 20),
    ),
    SeedContract(
        "C5",
        "NS-2026-0005",
        "Meridian Facilities – Cleaning Services",
        "S5",
        "U6",
        "SERVICES",
        "ACTIVE",
        date(2027, 9, 30),
        90,
    ),
    SeedContract(
        "C6",
        "NS-2026-0006",
        "Helix Print – Office Printing",
        "S6",
        "U6",
        "SUPPLY",
        "ACTIVE",
        date(2026, 11, 15),
        30,
    ),
)

SEED_APPROVALS = (
    SeedApproval("C1-U1", "C1", "U1", "PROCUREMENT", 1, "DONE"),
    SeedApproval("C1-U2", "C1", "U2", "LEGAL", 2, "IN_REVIEW", date(2026, 12, 10)),
    SeedApproval("C1-U3", "C1", "U3", "FINANCE", 3, "PENDING", date(2026, 12, 15)),
    SeedApproval("C2-U1", "C2", "U1", "PROCUREMENT", 1, "PENDING"),
    SeedApproval("C2-U2", "C2", "U2", "LEGAL", 2, "PENDING"),
    SeedApproval("C3-U1", "C3", "U1", "PROCUREMENT", 1, "PENDING"),
    SeedApproval("C3-U4", "C3", "U4", "SECURITY", 2, "PENDING", date(2027, 1, 10)),
    SeedApproval("C4-U1", "C4", "U1", "PROCUREMENT", 1, "DONE"),
    SeedApproval("C4-U3", "C4", "U3", "FINANCE", 2, "PENDING", date(2026, 12, 20)),
    SeedApproval("C5-U1", "C5", "U1", "PROCUREMENT", 1, "DONE"),
    SeedApproval("C5-U3", "C5", "U3", "FINANCE", 2, "DONE"),
)

SEED_VERSIONS = (
    SeedVersion(
        "C1",
        1,
        "SUPERSEDED",
        "Apex_Support_Renewal_v1.pdf",
        "application/pdf",
        datetime(2026, 9, 2, tzinfo=UTC),
    ),
    SeedVersion(
        "C1",
        2,
        "SUPERSEDED",
        "Apex_Support_Renewal_v2.pdf",
        "application/pdf",
        datetime(2026, 10, 10, tzinfo=UTC),
    ),
    SeedVersion(
        "C1",
        3,
        "APPROVED",
        "Apex_Support_Renewal_v3.pdf",
        "application/pdf",
        datetime(2026, 11, 12, 9, 14, tzinfo=UTC),
    ),
    SeedVersion(
        "C2",
        1,
        "APPROVED",
        "Orbit_Courier_SLA_v1.pdf",
        "application/pdf",
        datetime(2026, 10, 2, tzinfo=UTC),
    ),
    SeedVersion(
        "C2",
        2,
        "DRAFT",
        "Orbit_Courier_SLA_v2.pdf",
        "application/pdf",
        datetime(2026, 11, 15, tzinfo=UTC),
    ),
    SeedVersion(
        "C3",
        1,
        "DRAFT",
        "Vertex_Licence_Renewal_v1.docx",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        datetime(2026, 11, 17, tzinfo=UTC),
    ),
    SeedVersion(
        "C4",
        1,
        "APPROVED",
        "Northwind_Hosting_Services_v1.pdf",
        "application/pdf",
        datetime(2026, 11, 10, tzinfo=UTC),
    ),
    SeedVersion(
        "C5",
        1,
        "APPROVED",
        "Meridian_Cleaning_Services_v1.pdf",
        "application/pdf",
        datetime(2026, 10, 24, tzinfo=UTC),
    ),
)


@dataclass(frozen=True)
class SeedSummary:
    users: int
    suppliers: int
    contracts: int
    approvals: int
    versions: int


def _stable_id(kind: str, key: str) -> UUID:
    return uuid5(_SEED_NAMESPACE, f"{kind}:{key}")


async def seed_demo_data(
    session: AsyncSession,
    password: str,
    storage: LocalDocumentStorage | None = None,
) -> SeedSummary:
    if len(password) < 12:
        raise ValueError("Demo-user passwords must be at least 12 characters.")
    if len(password.encode("utf-8")) > 72:
        raise ValueError("Demo-user passwords cannot exceed 72 UTF-8 bytes.")

    def find_missing_tables(sync_session: SyncSession) -> list[str]:
        inspector = inspect(sync_session.connection())
        return [
            table_name
            for table_name in _REQUIRED_TABLES
            if not inspector.has_table(table_name, schema=settings.database_schema)
        ]

    missing = await session.run_sync(find_missing_tables)
    if missing:
        raise RuntimeError(
            "Cannot seed demo data; missing required tables: "
            + ", ".join(f'"{settings.database_schema}"."{name}"' for name in missing)
        )

    users: dict[str, User] = {}
    for seed_user in SEED_USERS:
        user = await session.scalar(select(User).where(User.email == seed_user.email))
        if user is None:
            user = await session.get(User, _stable_id("user", seed_user.key))
            if user is not None and user.email != seed_user.email:
                raise RuntimeError(f"Seed user ID collision for {seed_user.email}.")
            if user is None:
                user = User(
                    id=_stable_id("user", seed_user.key),
                    email=seed_user.email,
                    full_name=seed_user.full_name,
                    role=seed_user.role.value,
                    department=seed_user.department,
                    password_hash="",
                    active=True,
                )
                session.add(user)
        user.full_name = seed_user.full_name
        user.role = seed_user.role.value
        user.department = seed_user.department
        user.password_hash = hash_password(password)
        user.active = True
        users[seed_user.key] = user
    await session.flush()

    suppliers: dict[str, Supplier] = {}
    for seed_supplier in SEED_SUPPLIERS:
        supplier = await session.scalar(
            select(Supplier).where(
                func.lower(Supplier.name) == seed_supplier.name.lower(),
                Supplier.country == seed_supplier.country,
            )
        )
        if supplier is None:
            supplier = await session.scalar(
                select(Supplier).where(Supplier.supplier_code == seed_supplier.code)
            )
            if supplier is not None and (
                supplier.name.lower() != seed_supplier.name.lower()
                or supplier.country != seed_supplier.country
            ):
                raise RuntimeError(f"Seed supplier code collision for {seed_supplier.code}.")
        if supplier is None:
            supplier = Supplier(
                id=_stable_id("supplier", seed_supplier.key),
                supplier_code=seed_supplier.code,
                name=seed_supplier.name,
                country=seed_supplier.country,
                category=seed_supplier.category,
            )
            session.add(supplier)
        supplier.supplier_code = seed_supplier.code
        supplier.name = seed_supplier.name
        supplier.country = seed_supplier.country
        supplier.category = seed_supplier.category
        supplier.status = "ACTIVE"
        suppliers[seed_supplier.key] = supplier
    await session.flush()

    contracts: dict[str, Contract] = {}
    for seed_contract in SEED_CONTRACTS:
        contract = await session.scalar(
            select(Contract).where(Contract.contract_ref == seed_contract.reference)
        )
        if contract is None:
            contract = await session.get(
                Contract,
                _stable_id("contract", seed_contract.key),
            )
            if contract is not None and contract.contract_ref != seed_contract.reference:
                raise RuntimeError(f"Seed contract ID collision for {seed_contract.reference}.")
        if contract is None:
            contract = Contract(
                id=_stable_id("contract", seed_contract.key),
                contract_ref=seed_contract.reference,
                title=seed_contract.title,
                supplier_id=suppliers[seed_contract.supplier_key].id,
                owner_user_id=users[seed_contract.owner_key].id,
                contract_type=seed_contract.contract_type,
                status=seed_contract.status,
                start_date=date(2024, 4, 1),
                expiry_date=seed_contract.expiry_date,
                notice_period_days=seed_contract.notice_period_days,
                next_action_text=seed_contract.next_action_text,
                next_action_owner_id=(
                    users[seed_contract.next_action_owner_key].id
                    if seed_contract.next_action_owner_key is not None
                    else None
                ),
                next_action_due=seed_contract.next_action_due,
            )
            session.add(contract)
        else:
            contract.title = seed_contract.title
            contract.supplier_id = suppliers[seed_contract.supplier_key].id
            contract.owner_user_id = users[seed_contract.owner_key].id
            contract.contract_type = seed_contract.contract_type
            contract.status = seed_contract.status
            contract.start_date = date(2024, 4, 1)
            contract.expiry_date = seed_contract.expiry_date
            contract.notice_period_days = seed_contract.notice_period_days
            contract.next_action_text = seed_contract.next_action_text
            contract.next_action_owner_id = (
                users[seed_contract.next_action_owner_key].id
                if seed_contract.next_action_owner_key is not None
                else None
            )
            contract.next_action_due = seed_contract.next_action_due
        contracts[seed_contract.key] = contract
    await session.flush()

    for seed_approval in SEED_APPROVALS:
        contract = contracts[seed_approval.contract_key]
        approver = users[seed_approval.approver_key]
        approval = await session.scalar(
            select(ContractApproval).where(
                ContractApproval.contract_id == contract.id,
                ContractApproval.approver_user_id == approver.id,
            )
        )
        if approval is None:
            approval = ContractApproval(
                contract_id=contract.id,
                approver_user_id=approver.id,
                approver_role=seed_approval.approver_role,
                sequence=seed_approval.sequence,
                status=seed_approval.status,
                due_date=seed_approval.due_date,
            )
            session.add(approval)
        else:
            approval.approver_role = seed_approval.approver_role
            approval.sequence = seed_approval.sequence
            approval.status = seed_approval.status
            approval.due_date = seed_approval.due_date

    await session.flush()
    storage = storage or LocalDocumentStorage(settings.document_storage_path)
    await _seed_versions(session, contracts, users, storage)
    await session.flush()

    return SeedSummary(
        users=len(SEED_USERS),
        suppliers=len(SEED_SUPPLIERS),
        contracts=len(SEED_CONTRACTS),
        approvals=len(SEED_APPROVALS),
        versions=len(SEED_VERSIONS),
    )


async def _seed_versions(
    session: AsyncSession,
    contracts: dict[str, Contract],
    users: dict[str, User],
    storage: LocalDocumentStorage,
) -> None:
    seed_version_ids = {
        _stable_id("version", f"{item.contract_key}:v{item.version_no}") for item in SEED_VERSIONS
    }
    contract_ids = [contract.id for contract in contracts.values()]
    existing_versions = await session.scalars(
        select(ContractVersion).where(ContractVersion.contract_id.in_(contract_ids))
    )
    for existing in existing_versions.all():
        if existing.version_status == "APPROVED" and existing.id not in seed_version_ids:
            raise RuntimeError(
                f"Cannot seed {existing.contract_id}; it has a non-seed approved version."
            )
        if existing.id in seed_version_ids:
            existing.version_status = "SUPERSEDED"
    await session.flush()

    contract_titles = {item.key: item.title for item in SEED_CONTRACTS}
    for item in SEED_VERSIONS:
        contract = contracts[item.contract_key]
        version_id = _stable_id(
            "version",
            f"{item.contract_key}:v{item.version_no}",
        )
        version = await session.get(ContractVersion, version_id)
        if version is None:
            conflicting_version = await session.scalar(
                select(ContractVersion.id).where(
                    ContractVersion.contract_id == contract.id,
                    ContractVersion.version_no == item.version_no,
                )
            )
            if conflicting_version is not None:
                raise RuntimeError(
                    f"Cannot seed {item.contract_key} v{item.version_no}; "
                    "that version number is already in use."
                )

        extension = ".docx" if item.mime_type.endswith("wordprocessingml.document") else ".pdf"
        storage_key = f"demo-seed/{contract.id}/{version_id}{extension}"
        content = (
            _make_seed_docx(contract_titles[item.contract_key], item.version_no)
            if extension == ".docx"
            else _make_seed_pdf(contract_titles[item.contract_key], item.version_no)
        )
        _write_seed_file(storage, storage_key, content)

        if version is None:
            version = ContractVersion(
                id=version_id,
                contract_id=contract.id,
                version_no=item.version_no,
                version_status=item.version_status,
                file_name=item.file_name,
                mime_type=item.mime_type,
                size_bytes=len(content),
                sha256=hashlib.sha256(content).hexdigest(),
                storage_key=storage_key,
                uploaded_by=users["U1"].id,
                uploaded_at=item.uploaded_at,
            )
            session.add(version)
        else:
            version.version_status = item.version_status
            version.file_name = item.file_name
            version.mime_type = item.mime_type
            version.size_bytes = len(content)
            version.sha256 = hashlib.sha256(content).hexdigest()
            version.storage_key = storage_key
            version.uploaded_by = users["U1"].id
            version.uploaded_at = item.uploaded_at

        audit_id = _stable_id(
            "version-uploaded-audit",
            f"{item.contract_key}:v{item.version_no}",
        )
        audit_event = await session.get(AuditEvent, audit_id)
        details = {
            "label": "Version uploaded",
            "version_no": item.version_no,
            "file_name": item.file_name,
        }
        if audit_event is None:
            session.add(
                AuditEvent(
                    id=audit_id,
                    entity_type="CONTRACT_VERSION",
                    entity_id=version_id,
                    contract_id=contract.id,
                    action="VERSION_UPLOADED",
                    actor_user_id=users["U1"].id,
                    occurred_at=item.uploaded_at,
                    details=details,
                )
            )
        else:
            audit_event.entity_id = version_id
            audit_event.contract_id = contract.id
            audit_event.action = "VERSION_UPLOADED"
            audit_event.actor_user_id = users["U1"].id
            audit_event.occurred_at = item.uploaded_at
            audit_event.details = details


def _make_seed_pdf(title: str, version_no: int) -> bytes:
    text = f"Northstar demo contract: {title} - version {version_no}"
    escaped_text = (
        text.encode("ascii", "replace")
        .decode("ascii")
        .replace("\\", "\\\\")
        .replace("(", "\\(")
        .replace(")", "\\)")
    )
    stream = f"BT /F1 14 Tf 50 740 Td ({escaped_text}) Tj ET".encode("ascii")
    objects = (
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        f"<< /Length {len(stream)} >>\nstream\n".encode("ascii") + stream + b"\nendstream",
    )
    pdf = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for index, obj in enumerate(objects, start=1):
        offsets.append(len(pdf))
        pdf.extend(f"{index} 0 obj\n".encode("ascii"))
        pdf.extend(obj)
        pdf.extend(b"\nendobj\n")

    xref_offset = len(pdf)
    pdf.extend(f"xref\n0 {len(offsets)}\n".encode("ascii"))
    pdf.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        pdf.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    pdf.extend(
        f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\n"
        f"startxref\n{xref_offset}\n%%EOF\n".encode("ascii")
    )
    return bytes(pdf)


def _make_seed_docx(title: str, version_no: int) -> bytes:
    document = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/'
        'wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>'
        f"{escape(f'Northstar demo contract: {title} - version {version_no}')}"
        "</w:t></w:r></w:p><w:sectPr/></w:body></w:document>"
    )
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" '
        'ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" ContentType="'
        "application/vnd.openxmlformats-officedocument."
        'wordprocessingml.document.main+xml"/>'
        "</Types>"
    )
    relationships = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"/>'
    )
    output = BytesIO()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", content_types)
        archive.writestr("word/document.xml", document)
        archive.writestr("word/_rels/document.xml.rels", relationships)
    output.seek(0)
    return output.read()


def _write_seed_file(
    storage: LocalDocumentStorage,
    storage_key: str,
    content: bytes,
) -> None:
    destination = storage.resolve_key(storage_key)
    destination.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temp_name = tempfile.mkstemp(
        prefix=".seed-",
        suffix=".tmp",
        dir=destination.parent,
    )
    temp_path = Path(temp_name)
    try:
        with os.fdopen(descriptor, "wb") as seed_file:
            seed_file.write(content)
        os.replace(temp_path, destination)
    finally:
        storage.discard(temp_path)


async def main() -> None:
    password = os.getenv("NORTHSTAR_SEED_PASSWORD")
    if password is None:
        raise SystemExit("Set NORTHSTAR_SEED_PASSWORD in the environment before running the seed.")

    session_maker = async_sessionmaker(get_engine(), expire_on_commit=False)
    async with session_maker() as session:
        async with session.begin():
            summary = await seed_demo_data(session, password)

    print(
        f"Seeded {summary.users} users, {summary.suppliers} suppliers, "
        f"{summary.contracts} contracts, {summary.approvals} approvals, and "
        f"{summary.versions} versions in schema {settings.database_schema}."
    )


if __name__ == "__main__":
    asyncio.run(main())
