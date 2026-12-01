"""Idempotent seed script for Northstar Contract Workspace MVP1 (baseline today = 2026-11-28)."""

import hashlib
import io
import uuid
from datetime import UTC, date, datetime
from decimal import Decimal

import bcrypt
from docx import Document
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.orm import Session

from app.core.config import get_core_settings
from app.models import (
    ApproverRole,
    AuditAction,
    AuditEvent,
    Contract,
    ContractCategory,
    ContractStatus,
    ContractType,
    ContractVersion,
    ContractVersionFile,
    ReviewCycle,
    ReviewCyclePurpose,
    ReviewCycleStatus,
    ReviewStep,
    ReviewStepDecision,
    ReviewStepStatus,
    Supplier,
    SupplierRisk,
    SupplierStatus,
    User,
    UserRole,
    VersionStatus,
)

PDF_MIME = "application/pdf"
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def _hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def _pdf_escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def build_synthetic_pdf(title: str, subtitle: str, body_lines: list[str]) -> bytes:
    """Build a valid single-page PDF 1.4 document with readable text."""
    text_ops = [
        "BT",
        "/F1 16 Tf",
        "50 760 Td",
        f"({_pdf_escape(title)}) Tj",
        "/F1 11 Tf",
        "0 -24 Td",
        f"({_pdf_escape(subtitle)}) Tj",
        "0 -20 Td",
    ]
    for line in body_lines:
        text_ops.append(f"({_pdf_escape(line)}) Tj")
        text_ops.append("0 -16 Td")
    text_ops.append("ET")
    stream_bytes = "\n".join(text_ops).encode("latin-1", errors="replace")

    objects = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        (
            b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
            b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>\nendobj\n"
        ),
        b"4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
        (
            f"5 0 obj\n<< /Length {len(stream_bytes)} >>\nstream\n".encode("ascii")
            + stream_bytes
            + b"\nendstream\nendobj\n"
        ),
    ]

    buf = io.BytesIO()
    buf.write(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets: list[int] = []
    for obj in objects:
        offsets.append(buf.tell())
        buf.write(obj)

    xref_pos = buf.tell()
    buf.write(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    buf.write(b"0000000000 65535 f \n")
    for off in offsets:
        buf.write(f"{off:010d} 00000 n \n".encode("ascii"))
    buf.write(
        (
            f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref_pos}\n%%EOF\n"
        ).encode("ascii")
    )
    return buf.getvalue()


def build_synthetic_docx(title: str, subtitle: str, body_lines: list[str]) -> bytes:
    """Build a valid DOCX document using python-docx."""
    doc = Document()
    doc.add_heading(title, level=1)
    doc.add_paragraph(subtitle)
    for line in body_lines:
        doc.add_paragraph(line)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _seed_existing_db(db: Session, existing_users: int) -> None:
    """Idempotently ensure C7, C8, and CC-06 ReviewCycles exist when DB is already seeded."""
    existing_c7 = db.scalar(select(Contract).where(Contract.contract_ref == "NS-2026-0007"))
    existing_c8 = db.scalar(select(Contract).where(Contract.contract_ref == "NS-2026-0008"))
    if existing_c7 is None:
        _ensure_confidential_seed(db)
    if existing_c8 is None:
        _ensure_c8_renewal_seed(db)
    existing_cycles = db.scalar(select(func.count(ReviewCycle.id))) or 0
    if existing_cycles == 0:
        _ensure_seed_review_cycles(db)
    _ensure_cc07_supplier_seed(db)
    print(f"Seed check complete ({existing_users} user(s) in northstar.users).")


def seed_database() -> None:
    """Populate the Northstar seed dataset if not already present."""
    settings = get_core_settings()
    engine = create_engine(
        settings.admin_database_url,
        connect_args={"options": f"-csearch_path={settings.db_schema},public"},
    )

    with Session(engine) as db:
        existing_users = db.scalar(select(func.count(User.id))) or 0
        if existing_users > 0:
            _seed_existing_db(db, existing_users)
            return

        if not settings.seed_user_password:
            raise RuntimeError("SEED_USER_PASSWORD must be set in backend/.env before seeding.")
        pwd_hash = _hash_password(settings.seed_user_password)

        # 1. Users (U1..U8)
        users_spec = {
            "U1": User(
                email="meera.iyer@northstar.test",
                full_name="Meera Iyer",
                role=UserRole.PROCUREMENT,
                department="Procurement",
                password_hash=pwd_hash,
            ),
            "U2": User(
                email="daniel.weber@northstar.test",
                full_name="Daniel Weber",
                role=UserRole.LEGAL,
                department="Legal",
                password_hash=pwd_hash,
            ),
            "U3": User(
                email="sofia.marques@northstar.test",
                full_name="Sofia Marques",
                role=UserRole.FINANCE,
                department="Finance",
                password_hash=pwd_hash,
            ),
            "U4": User(
                email="lucas.klein@northstar.test",
                full_name="Lucas Klein",
                role=UserRole.SECURITY,
                department="IT Security",
                password_hash=pwd_hash,
            ),
            "U5": User(
                email="kavya.rao@northstar.test",
                full_name="Kavya Rao",
                role=UserRole.BUSINESS_OWNER,
                department="IT Operations",
                password_hash=pwd_hash,
            ),
            "U6": User(
                email="tom.becker@northstar.test",
                full_name="Tom Becker",
                role=UserRole.BUSINESS_OWNER,
                department="Facilities",
                password_hash=pwd_hash,
            ),
            "U7": User(
                email="admin@northstar.test",
                full_name="Admin",
                role=UserRole.ADMIN,
                department="IT",
                password_hash=pwd_hash,
            ),
            "U8": User(
                email="nina.patel@northstar.test",
                full_name="Nina Patel",
                role=UserRole.LEGAL,
                department="Legal",
                password_hash=pwd_hash,
            ),
        }
        db.add_all(users_spec.values())
        db.flush()

        # 2. Suppliers (SUP-0001..SUP-0007, SUP-0009)
        suppliers_spec = {
            "S1": Supplier(
                supplier_code="SUP-0001",
                name="Apex IT Services",
                country="LU",
                category="IT Services",
                erp_reference="ERP-VEND-10421",
                contact_name="Marc Schmit",
                contact_email="contracts@apex-it.test",
                status=SupplierStatus.ACTIVE,
                risk_rating=SupplierRisk.LOW,
                risk_note="Tier-1 strategic IT vendor; clean audit history.",
            ),
            "S2": Supplier(
                supplier_code="SUP-0002",
                name="Orbit Logistics",
                country="BE",
                category="Logistics",
                erp_reference="ERP-VEND-10422",
                contact_name="Claire Janssens",
                contact_email="legal@orbit-logistics.test",
                status=SupplierStatus.ACTIVE,
                risk_rating=SupplierRisk.MEDIUM,
                risk_note="Single-carrier dependency in Benelux.",
            ),
            "S3": Supplier(
                supplier_code="SUP-0003",
                name="Vertex Software",
                country="DE",
                category="Software",
                erp_reference="ERP-VEND-10423",
                contact_name="Hannah Braun",
                contact_email="licensing@vertex-soft.test",
                status=SupplierStatus.ACTIVE,
                risk_rating=SupplierRisk.LOW,
                risk_note="ISO 27001 certified; annual SOC2 verified.",
            ),
            "S4": Supplier(
                supplier_code="SUP-0004",
                name="Northwind Cloud",
                country="FR",
                category="Cloud Hosting",
                erp_reference="ERP-VEND-10424",
                contact_name="Julien Moreau",
                contact_email="contracts@northwind-cloud.test",
                status=SupplierStatus.ACTIVE,
                risk_rating=SupplierRisk.MEDIUM,
                risk_note="Data residency addendum under annual review.",
            ),
            "S5": Supplier(
                supplier_code="SUP-0005",
                name="Meridian Facilities",
                country="LU",
                category="Facilities",
                erp_reference="ERP-VEND-10425",
                contact_name="Paul Kieffer",
                contact_email="billing@meridian-fac.test",
                status=SupplierStatus.BLOCKED,
                status_reason="Repeated SLA breaches – under review",
                status_changed_at=datetime(2026, 11, 20, 14, 0, tzinfo=UTC),
                status_changed_by=users_spec["U1"].id,
                risk_rating=SupplierRisk.HIGH,
                risk_note="Three missed response SLAs in Q4 2026.",
            ),
            "S6": Supplier(
                supplier_code="SUP-0006",
                name="Helix Print",
                country="LU",
                category="Printing",
                erp_reference="ERP-VEND-10426",
                contact_name="Anne Faber",
                contact_email="support@helix-print.test",
                status=SupplierStatus.ACTIVE,
                risk_rating=SupplierRisk.LOW,
                risk_note="Standard print supplier; low operational exposure.",
            ),
            "S7": Supplier(
                supplier_code="SUP-0007",
                name="Lexis Partners LLP",
                country="LU",
                category="Legal Advisory",
                erp_reference="ERP-VEND-10427",
                contact_name="Claire Laurent",
                contact_email="retainer@lexis-partners.test",
                status=SupplierStatus.ACTIVE,
            ),
            "S9": Supplier(
                supplier_code="SUP-0009",
                name="Vanguard Consulting",
                country="LU",
                category="Consulting",
                erp_reference=None,
                contact_name="Elena Rostova",
                contact_email="elena@vanguard-consult.test",
                status=SupplierStatus.ONBOARDING,
            ),
        }
        db.add_all(suppliers_spec.values())
        db.flush()

        # 3. Contracts (C1..C6)
        contracts_spec = {
            "C1": Contract(
                contract_ref="NS-2026-0001",
                category=ContractCategory.IT_SERVICES,
                source_reference="https://northstar.sharepoint.com/sites/procurement/contracts/NS-2026-0001",
                title="Apex IT Services – Support Renewal",
                supplier_id=suppliers_spec["S1"].id,
                owner_user_id=users_spec["U5"].id,
                contract_type=ContractType.SERVICES,
                status=ContractStatus.IN_REVIEW,
                start_date=date(2024, 4, 1),
                expiry_date=date(2027, 3, 31),
                notice_period_days=60,
                value=Decimal("185000.00"),
                currency="EUR",
                next_action_text="Finance pricing confirmation",
                next_action_owner_id=users_spec["U3"].id,
                next_action_due=date(2026, 12, 15),
            ),
            "C2": Contract(
                contract_ref="NS-2026-0002",
                category=ContractCategory.LOGISTICS,
                source_reference="https://northstar.sharepoint.com/sites/procurement/contracts/NS-2026-0002",
                title="Orbit Logistics – Courier SLA",
                supplier_id=suppliers_spec["S2"].id,
                owner_user_id=users_spec["U6"].id,
                contract_type=ContractType.SLA,
                status=ContractStatus.IN_REVIEW,
                start_date=date(2025, 2, 1),
                expiry_date=date(2027, 1, 31),
                notice_period_days=45,
                value=Decimal("92000.00"),
                currency="EUR",
                next_action_text="Renewal decision request to business owner",
                next_action_owner_id=users_spec["U1"].id,
                next_action_due=date(2026, 12, 5),
            ),
            "C3": Contract(
                contract_ref="NS-2026-0003",
                category=ContractCategory.SOFTWARE,
                source_reference="https://northstar.sharepoint.com/sites/procurement/contracts/NS-2026-0003",
                title="Vertex Software – Licence Renewal",
                supplier_id=suppliers_spec["S3"].id,
                owner_user_id=users_spec["U5"].id,
                contract_type=ContractType.LICENCE,
                status=ContractStatus.IN_REVIEW,
                start_date=date(2024, 5, 22),
                expiry_date=date(2027, 5, 21),
                notice_period_days=90,
                value=Decimal("140000.00"),
                currency="EUR",
                next_action_text="Security assessment of new licence terms",
                next_action_owner_id=users_spec["U4"].id,
                next_action_due=date(2027, 1, 10),
            ),
            "C4": Contract(
                contract_ref="NS-2026-0004",
                category=ContractCategory.CLOUD_HOSTING,
                source_reference="https://northstar.sharepoint.com/sites/procurement/contracts/NS-2026-0004",
                title="Northwind Cloud – Hosting Services",
                supplier_id=suppliers_spec["S4"].id,
                owner_user_id=users_spec["U5"].id,
                contract_type=ContractType.SERVICES,
                status=ContractStatus.IN_REVIEW,
                start_date=date(2025, 2, 5),
                expiry_date=date(2027, 2, 4),
                notice_period_days=30,
                value=Decimal("210000.00"),
                currency="EUR",
                next_action_text="Finance budget check",
                next_action_owner_id=users_spec["U3"].id,
                next_action_due=date(2026, 12, 20),
            ),
            "C5": Contract(
                contract_ref="NS-2026-0005",
                category=ContractCategory.FACILITIES,
                source_reference="https://northstar.sharepoint.com/sites/procurement/contracts/NS-2026-0005",
                title="Meridian Facilities – Cleaning Services",
                supplier_id=suppliers_spec["S5"].id,
                owner_user_id=users_spec["U6"].id,
                contract_type=ContractType.SERVICES,
                status=ContractStatus.ACTIVE,
                start_date=date(2025, 10, 1),
                effective_date=date(2025, 10, 1),
                expiry_date=date(2027, 9, 30),
                notice_period_days=90,
                value=Decimal("64000.00"),
                currency="EUR",
            ),
            "C6": Contract(
                contract_ref="NS-2026-0006",
                category=ContractCategory.PRINTING,
                title="Helix Print – Office Printing",
                supplier_id=suppliers_spec["S6"].id,
                owner_user_id=users_spec["U6"].id,
                contract_type=ContractType.SUPPLY,
                status=ContractStatus.ACTIVE,
                start_date=date(2024, 11, 16),
                effective_date=date(2024, 11, 16),
                expiry_date=date(2026, 11, 15),
                notice_period_days=30,
                value=Decimal("28000.00"),
                currency="EUR",
            ),
            "C7": Contract(
                contract_ref="NS-2026-0007",
                category=ContractCategory.CONSULTING,
                title="Lexis Partners – Legal Advisory Retainer",
                supplier_id=suppliers_spec["S7"].id,
                owner_user_id=users_spec["U5"].id,
                created_by_user_id=users_spec["U7"].id,
                confidential=True,
                contract_type=ContractType.SERVICES,
                status=ContractStatus.IN_REVIEW,
                start_date=date(2026, 11, 1),
                expiry_date=date(2027, 11, 30),
                notice_period_days=90,
                value=Decimal("75000.00"),
                currency="EUR",
                next_action_text="Legal partner review of advisory scope",
                next_action_owner_id=users_spec["U8"].id,
                next_action_due=date(2026, 12, 15),
            ),
        }

        db.add_all(contracts_spec.values())
        db.flush()

        # 4. Versions & synthetic files (C1..C5; C6 has none)
        versions_data = [
            (
                "C1",
                1,
                VersionStatus.SUPERSEDED,
                "Apex_Support_Renewal_v1.pdf",
                PDF_MIME,
                datetime(2026, 9, 2, 10, 0, tzinfo=UTC),
                "Initial renewal draft from supplier.",
            ),
            (
                "C1",
                2,
                VersionStatus.SUPERSEDED,
                "Apex_Support_Renewal_v2.pdf",
                PDF_MIME,
                datetime(2026, 10, 10, 14, 30, tzinfo=UTC),
                "Updated SLA credits and notice clause.",
            ),
            (
                "C1",
                3,
                VersionStatus.DRAFT,
                "Apex_Support_Renewal_v3.pdf",
                PDF_MIME,
                datetime(2026, 11, 12, 9, 14, tzinfo=UTC),
                "Proposed commercial terms for renewal (pending review).",
            ),
            (
                "C2",
                1,
                VersionStatus.APPROVED,
                "Orbit_Courier_SLA_v1.pdf",
                PDF_MIME,
                datetime(2026, 10, 20, 11, 0, tzinfo=UTC),
                "Baseline executed Courier SLA.",
            ),
            (
                "C2",
                2,
                VersionStatus.DRAFT,
                "Orbit_Courier_SLA_v2.pdf",
                PDF_MIME,
                datetime(2026, 11, 18, 16, 15, tzinfo=UTC),
                "Draft amendment for Q1 rate card.",
            ),
            (
                "C3",
                1,
                VersionStatus.DRAFT,
                "Vertex_Licence_Renewal_v1.docx",
                DOCX_MIME,
                datetime(2026, 11, 15, 10, 30, tzinfo=UTC),
                "Redlined licence renewal draft awaiting security review.",
            ),
            (
                "C4",
                1,
                VersionStatus.DRAFT,
                "Northwind_Hosting_v1.pdf",
                PDF_MIME,
                datetime(2026, 11, 1, 9, 0, tzinfo=UTC),
                "Cloud hosting master agreement draft awaiting Finance review.",
            ),
            (
                "C5",
                1,
                VersionStatus.APPROVED,
                "Meridian_Cleaning_v1.pdf",
                PDF_MIME,
                datetime(2025, 9, 25, 15, 0, tzinfo=UTC),
                "Executed facilities cleaning agreement.",
            ),
            (
                "C7",
                1,
                VersionStatus.DRAFT,
                "Lexis_Legal_Retainer_v1.pdf",
                PDF_MIME,
                datetime(2026, 11, 20, 10, 0, tzinfo=UTC),
                "Confidential legal advisory retainer draft.",
            ),
        ]

        meera_id = users_spec["U1"].id
        version_rows: list[ContractVersion] = []
        version_file_rows: list[ContractVersionFile] = []
        audit_rows: list[AuditEvent] = []

        # Supplier + Contract creation audit events
        for sup in suppliers_spec.values():
            audit_rows.append(
                AuditEvent(
                    entity_type="SUPPLIER",
                    entity_id=sup.id,
                    contract_id=None,
                    action=AuditAction.SUPPLIER_CREATED,
                    actor_user_id=meera_id,
                    occurred_at=datetime(2026, 9, 1, 9, 0, tzinfo=UTC),
                    details={"supplier_code": sup.supplier_code, "name": sup.name},
                )
            )

        for con in contracts_spec.values():
            audit_rows.append(
                AuditEvent(
                    entity_type="CONTRACT",
                    entity_id=con.id,
                    contract_id=con.id,
                    action=AuditAction.CONTRACT_CREATED,
                    actor_user_id=con.created_by_user_id or meera_id,
                    occurred_at=datetime(2026, 9, 1, 10, 0, tzinfo=UTC),
                    details={
                        "contract_ref": con.contract_ref,
                        "title": con.title,
                        "confidential": con.confidential,
                    },
                )
            )

        for ckey, vno, vstatus, fname, mime, uploaded_at, note in versions_data:
            con = contracts_spec[ckey]
            body = [
                f"Contract Ref: {con.contract_ref}",
                f"Supplier: {suppliers_spec['S' + ckey[1]].name}",
                f"Version: v{vno} ({vstatus.value})",
                f"Start Date: {con.start_date.isoformat()}  |  Expiry Date: {con.expiry_date.isoformat()}",
                f"Notice Period: {con.notice_period_days} days",
                f"Note: {note}",
                "Synthetic MVP1 document generated for Northstar Contract Workspace.",
            ]
            if mime == PDF_MIME:
                payload = build_synthetic_pdf(
                    f"{con.contract_ref} - v{vno}",
                    con.title.replace("\u2013", "-"),
                    body,
                )
            else:
                payload = build_synthetic_docx(
                    f"{con.contract_ref} - v{vno}",
                    con.title,
                    body,
                )

            digest = hashlib.sha256(payload).hexdigest()

            ver_id = uuid.uuid4()
            ver = ContractVersion(
                id=ver_id,
                contract_id=con.id,
                version_no=vno,
                version_status=vstatus,
                is_signed=(ckey == "C5" and vstatus == VersionStatus.APPROVED),
                file_name=fname,
                mime_type=mime,
                size_bytes=len(payload),
                sha256=digest,
                note=note,
                uploaded_by=meera_id,
                uploaded_at=uploaded_at,
            )
            version_rows.append(ver)
            version_file_rows.append(
                ContractVersionFile(
                    version_id=ver_id,
                    content=payload,
                    created_at=uploaded_at,
                )
            )
            audit_rows.append(
                AuditEvent(
                    entity_type="CONTRACT_VERSION",
                    entity_id=ver_id,
                    contract_id=con.id,
                    action=AuditAction.VERSION_UPLOADED,
                    actor_user_id=meera_id,
                    occurred_at=uploaded_at,
                    details={
                        "version_no": vno,
                        "version_status": vstatus.value,
                        "file_name": fname,
                    },
                )
            )

        for ckey in ("C1", "C2", "C3", "C4", "C5", "C7"):
            con = contracts_spec[ckey]
            audit_rows.append(
                AuditEvent(
                    entity_type="CONTRACT",
                    entity_id=con.id,
                    contract_id=con.id,
                    action=AuditAction.APPROVERS_ASSIGNED,
                    actor_user_id=con.created_by_user_id or meera_id,
                    occurred_at=datetime(2026, 11, 19, 10, 0, tzinfo=UTC),
                    details={"contract_ref": con.contract_ref},
                )
            )

        db.add_all(version_rows)
        db.flush()
        db.add_all(version_file_rows)
        db.add_all(audit_rows)

        # 5. Seed CC-06 ReviewCycles + sequential ReviewSteps for C1..C5, C7
        db.flush()
        _ensure_seed_review_cycles(db, commit=False)

        # Advance sequences & contract_ref_counters so next generated refs start after C7 / SUP-0009
        db.execute(text("SELECT setval('northstar.supplier_code_seq', 9, true)"))
        db.execute(text("SELECT setval('northstar.contract_ref_seq', 7, true)"))
        db.execute(
            text(
                "INSERT INTO northstar.contract_ref_counters (year, last_seq) VALUES (2026, 7) "
                "ON CONFLICT (year) DO UPDATE SET last_seq = GREATEST(northstar.contract_ref_counters.last_seq, 7)"
            )
        )

        db.commit()
        print("Seeded 8 users, 7 suppliers, 7 contracts, review cycles, 9 versions, and audit events.")
        _ensure_c8_renewal_seed(db)


def _ensure_confidential_seed(db: Session) -> None:
    """Idempotently add the S7/C7 confidential seed contract to an already-seeded DB."""
    admin = db.scalar(select(User).where(User.email == "admin@northstar.test"))
    kavya = db.scalar(select(User).where(User.email == "kavya.rao@northstar.test"))
    nina = db.scalar(select(User).where(User.email == "nina.patel@northstar.test"))
    if not (admin and kavya and nina):
        print("Seed skipped: required seed users missing.")
        return

    s7 = db.scalar(select(Supplier).where(Supplier.supplier_code == "SUP-0007"))
    if s7 is None:
        s7 = Supplier(
            supplier_code="SUP-0007",
            name="Lexis Partners LLP",
            country="LU",
            category="Legal Advisory",
            erp_reference="ERP-VEND-10427",
            contact_name="Claire Laurent",
            contact_email="retainer@lexis-partners.test",
            status=SupplierStatus.ACTIVE,
        )
        db.add(s7)
        db.flush()

    c7 = Contract(
        contract_ref="NS-2026-0007",
        category=ContractCategory.CONSULTING,
        title="Lexis Partners – Legal Advisory Retainer",
        supplier_id=s7.id,
        owner_user_id=kavya.id,
        created_by_user_id=admin.id,
        confidential=True,
        contract_type=ContractType.SERVICES,
        status=ContractStatus.IN_REVIEW,
        start_date=date(2026, 11, 1),
        expiry_date=date(2027, 11, 30),
        notice_period_days=90,
        value=Decimal("75000.00"),
        currency="EUR",
        next_action_text="Legal partner review of advisory scope",
        next_action_owner_id=nina.id,
        next_action_due=date(2026, 12, 15),
    )
    db.add(c7)
    db.flush()

    uploaded_at = datetime(2026, 11, 20, 10, 0, tzinfo=UTC)
    payload = build_synthetic_pdf(
        c7.title,
        f"{c7.contract_ref} · Version 1 (DRAFT)",
        [
            f"Contract Ref: {c7.contract_ref}",
            f"Supplier: {s7.name}",
            "Version: v1 (DRAFT)",
            "Note: Confidential legal advisory retainer draft.",
        ],
    )
    ver_id = uuid.uuid4()
    db.add(
        ContractVersion(
            id=ver_id,
            contract_id=c7.id,
            version_no=1,
            version_status=VersionStatus.DRAFT,
            is_signed=False,
            file_name="Lexis_Legal_Retainer_v1.pdf",
            mime_type=PDF_MIME,
            size_bytes=len(payload),
            sha256=hashlib.sha256(payload).hexdigest(),
            note="Confidential legal advisory retainer draft.",
            uploaded_by=admin.id,
            uploaded_at=uploaded_at,
        )
    )
    db.flush()
    db.add(ContractVersionFile(version_id=ver_id, content=payload, created_at=uploaded_at))
    c7_cycle = ReviewCycle(
        contract_id=c7.id,
        round_no=1,
        current_round=1,
        purpose=ReviewCyclePurpose.INITIAL_APPROVAL,
        status=ReviewCycleStatus.IN_REVIEW,
        contract_version_id=ver_id,
        created_by=admin.id,
        submitted_by=admin.id,
        submitted_at=uploaded_at,
    )
    db.add(c7_cycle)
    db.flush()
    db.add(
        ReviewStep(
            cycle_id=c7_cycle.id,
            role=ApproverRole.LEGAL,
            sequence=1,
            status=ReviewStepStatus.IN_REVIEW,
            reviewer_user_id=nina.id,
            due_date=date(2026, 12, 15),
        )
    )
    db.add(
        AuditEvent(
            entity_type="CONTRACT",
            entity_id=c7.id,
            contract_id=c7.id,
            action=AuditAction.CONTRACT_CREATED,
            actor_user_id=admin.id,
            occurred_at=uploaded_at,
            details={"contract_ref": c7.contract_ref, "title": c7.title, "confidential": True},
        )
    )
    db.execute(text("SELECT setval('northstar.supplier_code_seq', GREATEST(7, (SELECT last_value FROM northstar.supplier_code_seq)), true)"))
    db.execute(text("SELECT setval('northstar.contract_ref_seq', GREATEST(7, (SELECT last_value FROM northstar.contract_ref_seq)), true)"))
    db.commit()
    print("Added confidential seed contract NS-2026-0007 (Lexis Partners – Legal Advisory Retainer).")


def _ensure_c8_renewal_seed(db: Session) -> None:
    """Idempotently add the R5/C8 pilot renewal contract (Apex IT Services) to the DB."""
    if db.scalar(select(Contract).where(Contract.contract_ref == "NS-2026-0008")) is not None:
        return
    meera = db.scalar(select(User).where(User.email == "meera.iyer@northstar.test"))
    kavya = db.scalar(select(User).where(User.email == "kavya.rao@northstar.test"))
    if not (meera and kavya):
        print("Seed skipped: required seed users missing for C8.")
        return

    s8 = db.scalar(select(Supplier).where(Supplier.supplier_code == "SUP-0008"))
    if s8 is None:
        s8 = Supplier(
            supplier_code="SUP-0008",
            name="Apex IT Services Ltd",
            country="IE",
            category="IT Services",
            erp_reference="ERP-VEND-10428",
            contact_name="Liam Gallagher",
            contact_email="renewals@apex-it.test",
            status=SupplierStatus.ACTIVE,
        )
        db.add(s8)
        db.flush()

    c8 = Contract(
        contract_ref="NS-2026-0008",
        category=ContractCategory.IT_SERVICES,
        title="Apex IT Services – Managed Support 2025",
        supplier_id=s8.id,
        owner_user_id=kavya.id,
        created_by_user_id=meera.id,
        confidential=False,
        contract_type=ContractType.SERVICES,
        status=ContractStatus.ACTIVE,
        start_date=date(2025, 2, 1),
        effective_date=date(2025, 2, 1),
        expiry_date=date(2027, 1, 31),
        notice_period_days=60,
        value=Decimal("120000.00"),
        currency="EUR",
        next_action_text="Renewal decision due before notice deadline",
        next_action_owner_id=kavya.id,
        next_action_due=date(2026, 12, 2),
    )
    db.add(c8)
    db.flush()

    uploaded_at = datetime(2025, 2, 1, 9, 0, tzinfo=UTC)
    payload = build_synthetic_pdf(
        c8.title,
        f"{c8.contract_ref} · Version 1 (APPROVED / SIGNED)",
        [
            f"Contract Ref: {c8.contract_ref}",
            f"Supplier: {s8.name}",
            "Version: v1 (APPROVED / SIGNED)",
            "Term: 2025-02-01 to 2027-01-31 (60-day notice period).",
        ],
    )
    ver_id = uuid.uuid4()
    db.add(
        ContractVersion(
            id=ver_id,
            contract_id=c8.id,
            version_no=1,
            version_status=VersionStatus.APPROVED,
            is_signed=True,
            file_name="Apex_IT_Managed_Support_2025_v1_signed.pdf",
            mime_type=PDF_MIME,
            size_bytes=len(payload),
            sha256=hashlib.sha256(payload).hexdigest(),
            note="Executed managed support agreement (R5 pilot renewal contract).",
            uploaded_by=meera.id,
            uploaded_at=uploaded_at,
        )
    )
    db.flush()
    db.add(ContractVersionFile(version_id=ver_id, content=payload, created_at=uploaded_at))
    c8_cycle = ReviewCycle(
        contract_id=c8.id,
        round_no=1,
        current_round=1,
        purpose=ReviewCyclePurpose.INITIAL_APPROVAL,
        status=ReviewCycleStatus.APPROVED,
        contract_version_id=ver_id,
        baseline_version_id=ver_id,
        created_by=meera.id,
        submitted_by=meera.id,
        submitted_at=uploaded_at,
        closed_at=uploaded_at,
    )
    db.add(c8_cycle)
    db.flush()
    c8_steps = [
        ReviewStep(
            cycle_id=c8_cycle.id,
            role=ApproverRole.PROCUREMENT,
            sequence=1,
            status=ReviewStepStatus.APPROVED,
            reviewer_user_id=meera.id,
            decision=ReviewStepDecision.APPROVE,
            decided_at=uploaded_at,
        )
    ]
    db.add_all(c8_steps)
    db.add(
        AuditEvent(
            entity_type="CONTRACT",
            entity_id=c8.id,
            contract_id=c8.id,
            action=AuditAction.CONTRACT_CREATED,
            actor_user_id=meera.id,
            occurred_at=uploaded_at,
            details={"contract_ref": c8.contract_ref, "title": c8.title},
        )
    )
    db.execute(
        text(
            "SELECT setval('northstar.supplier_code_seq', "
            "GREATEST(8, (SELECT last_value FROM northstar.supplier_code_seq)), true)"
        )
    )
    db.execute(
        text(
            "SELECT setval('northstar.contract_ref_seq', "
            "GREATEST(8, (SELECT last_value FROM northstar.contract_ref_seq)), true)"
        )
    )
    db.execute(
        text(
            "INSERT INTO northstar.contract_ref_counters (year, last_seq) VALUES (2026, 8) "
            "ON CONFLICT (year) DO UPDATE SET last_seq = GREATEST(northstar.contract_ref_counters.last_seq, 8)"
        )
    )
    db.commit()
    print("Added pilot renewal seed contract NS-2026-0008 (Apex IT Services – Managed Support 2025).")


def _ensure_seed_review_cycles(db: Session, *, commit: bool = True) -> None:
    """Idempotently populate CC-06 ReviewCycle + ReviewStep rows for seeded C1..C8 contracts."""
    users = {u.email: u for u in db.scalars(select(User)).all()}
    contracts = {c.contract_ref: c for c in db.scalars(select(Contract)).all()}
    if not users or not contracts:
        return

    meera = users.get("meera.iyer@northstar.test")
    daniel = users.get("daniel.weber@northstar.test")
    sofia = users.get("sofia.marques@northstar.test")
    lucas = users.get("lucas.klein@northstar.test")
    admin = users.get("admin@northstar.test")
    nina = users.get("nina.patel@northstar.test")
    if not (meera and daniel and sofia and lucas and admin and nina):
        return

    submitted_ts = datetime(2026, 11, 19, 10, 0, tzinfo=UTC)

    specs: list[tuple[str, ReviewCyclePurpose, ReviewCycleStatus, User, list[tuple[User, ApproverRole, int, ReviewStepStatus, date | None]]]] = [
        (
            "NS-2026-0001",
            ReviewCyclePurpose.INITIAL_APPROVAL,
            ReviewCycleStatus.IN_REVIEW,
            meera,
            [
                (meera, ApproverRole.PROCUREMENT, 1, ReviewStepStatus.APPROVED, None),
                (daniel, ApproverRole.LEGAL, 2, ReviewStepStatus.IN_REVIEW, date(2026, 12, 10)),
                (sofia, ApproverRole.FINANCE, 3, ReviewStepStatus.PENDING, date(2026, 12, 15)),
            ],
        ),
        (
            "NS-2026-0002",
            ReviewCyclePurpose.AMENDMENT,
            ReviewCycleStatus.IN_REVIEW,
            meera,
            [
                (meera, ApproverRole.PROCUREMENT, 1, ReviewStepStatus.IN_REVIEW, date(2026, 12, 3)),
                (daniel, ApproverRole.LEGAL, 2, ReviewStepStatus.PENDING, date(2026, 12, 8)),
            ],
        ),
        (
            "NS-2026-0003",
            ReviewCyclePurpose.INITIAL_APPROVAL,
            ReviewCycleStatus.IN_REVIEW,
            meera,
            [
                (meera, ApproverRole.PROCUREMENT, 1, ReviewStepStatus.IN_REVIEW, date(2026, 12, 18)),
                (lucas, ApproverRole.SECURITY, 2, ReviewStepStatus.PENDING, date(2027, 1, 10)),
            ],
        ),
        (
            "NS-2026-0004",
            ReviewCyclePurpose.INITIAL_APPROVAL,
            ReviewCycleStatus.IN_REVIEW,
            meera,
            [
                (meera, ApproverRole.PROCUREMENT, 1, ReviewStepStatus.APPROVED, None),
                (sofia, ApproverRole.FINANCE, 2, ReviewStepStatus.IN_REVIEW, date(2026, 12, 20)),
            ],
        ),
        (
            "NS-2026-0005",
            ReviewCyclePurpose.INITIAL_APPROVAL,
            ReviewCycleStatus.APPROVED,
            meera,
            [
                (meera, ApproverRole.PROCUREMENT, 1, ReviewStepStatus.APPROVED, None),
                (sofia, ApproverRole.FINANCE, 2, ReviewStepStatus.APPROVED, None),
            ],
        ),
        (
            "NS-2026-0007",
            ReviewCyclePurpose.INITIAL_APPROVAL,
            ReviewCycleStatus.IN_REVIEW,
            admin,
            [
                (nina, ApproverRole.LEGAL, 1, ReviewStepStatus.IN_REVIEW, date(2026, 12, 15)),
            ],
        ),
        (
            "NS-2026-0008",
            ReviewCyclePurpose.INITIAL_APPROVAL,
            ReviewCycleStatus.APPROVED,
            meera,
            [
                (meera, ApproverRole.PROCUREMENT, 1, ReviewStepStatus.APPROVED, None),
            ],
        ),
    ]

    for ref, purpose, cstatus, creator, steps_def in specs:
        con = contracts.get(ref)
        if con is None:
            continue
        already = db.scalar(select(ReviewCycle.id).where(ReviewCycle.contract_id == con.id).limit(1))
        if already is not None:
            continue

        versions = list(
            db.scalars(
                select(ContractVersion)
                .where(ContractVersion.contract_id == con.id)
                .order_by(ContractVersion.version_no.desc())
            ).all()
        )
        latest_ver = versions[0] if versions else None
        approved_ver = next((v for v in versions if v.version_status == VersionStatus.APPROVED), None)

        cycle = ReviewCycle(
            contract_id=con.id,
            round_no=1,
            current_round=1,
            purpose=purpose,
            status=cstatus,
            contract_version_id=latest_ver.id if latest_ver else None,
            baseline_version_id=approved_ver.id if approved_ver else None,
            created_by=creator.id,
            submitted_by=creator.id,
            submitted_at=submitted_ts,
            closed_at=submitted_ts if cstatus == ReviewCycleStatus.APPROVED else None,
        )
        db.add(cycle)
        db.flush()
        for reviewer, role, seq, sstatus, due in steps_def:
            db.add(
                ReviewStep(
                    cycle_id=cycle.id,
                    role=role,
                    sequence=seq,
                    status=sstatus,
                    reviewer_user_id=reviewer.id,
                    due_date=due,
                    decision=(
                        ReviewStepDecision.APPROVE
                        if sstatus == ReviewStepStatus.APPROVED
                        else None
                    ),
                    decided_at=(
                        submitted_ts if sstatus == ReviewStepStatus.APPROVED else None
                    ),
                )
            )
    if commit:
        db.commit()
        print("Ensured CC-06 seed ReviewCycles for existing C1..C8 contracts.")


def _ensure_cc07_supplier_seed(db: Session) -> None:
    """Idempotently apply CC-07 supplier lifecycle/risk seed to an already-seeded DB."""
    meera = db.scalar(select(User).where(User.email == "meera.iyer@northstar.test"))
    risk_map = {
        "SUP-0001": (SupplierRisk.LOW, "Tier-1 strategic IT vendor; clean audit history."),
        "SUP-0002": (SupplierRisk.MEDIUM, "Single-carrier dependency in Benelux."),
        "SUP-0003": (SupplierRisk.LOW, "ISO 27001 certified; annual SOC2 verified."),
        "SUP-0004": (SupplierRisk.MEDIUM, "Data residency addendum under annual review."),
        "SUP-0005": (SupplierRisk.HIGH, "Three missed response SLAs in Q4 2026."),
        "SUP-0006": (SupplierRisk.LOW, "Standard print supplier; low operational exposure."),
    }
    changed = False
    for code, (rating, note) in risk_map.items():
        sup = db.scalar(select(Supplier).where(Supplier.supplier_code == code))
        if sup is None:
            continue
        if sup.risk_rating is None:
            sup.risk_rating = rating
            sup.risk_note = note
            changed = True
        if code == "SUP-0005" and sup.status == SupplierStatus.ACTIVE and sup.status_reason is None:
            sup.status = SupplierStatus.BLOCKED
            sup.status_reason = "Repeated SLA breaches – under review"
            sup.status_changed_at = datetime(2026, 11, 20, 14, 0, tzinfo=UTC)
            sup.status_changed_by = meera.id if meera else None
            changed = True

    sup9 = db.scalar(select(Supplier).where(Supplier.supplier_code == "SUP-0009"))
    if sup9 is None:
        db.add(
            Supplier(
                supplier_code="SUP-0009",
                name="Vanguard Consulting",
                country="LU",
                category="Consulting",
                erp_reference=None,
                contact_name="Elena Rostova",
                contact_email="elena@vanguard-consult.test",
                status=SupplierStatus.ONBOARDING,
            )
        )
        db.execute(
            text(
                "SELECT setval('northstar.supplier_code_seq', "
                "GREATEST(9, (SELECT last_value FROM northstar.supplier_code_seq)), true)"
            )
        )
        changed = True

    if changed:
        db.commit()
        print("Ensured CC-07 supplier lifecycle and risk seed data.")


if __name__ == "__main__":
    seed_database()
