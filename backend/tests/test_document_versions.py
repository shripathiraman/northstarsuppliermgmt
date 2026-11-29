import asyncio
import hashlib
import tempfile
import unittest
import zipfile
from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from fastapi import UploadFile
from sqlalchemy.dialects import postgresql
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.responses import FileResponse

from backend.app.errors import ApiError
from backend.app.models.user import User
from backend.app.routers.workspace import (
    stream_contract_version,
    upload_contract_version,
)
from backend.app.schemas.auth import UserRole
from backend.app.services.document_storage import (
    MAX_DOCUMENT_SIZE,
    LocalDocumentStorage,
)


class DocumentStorageTests(unittest.IsolatedAsyncioTestCase):
    async def test_pdf_is_staged_with_content_metadata_and_safe_name(self) -> None:
        content = b"%PDF-1.7\ncontract bytes"
        with tempfile.TemporaryDirectory() as directory:
            storage = LocalDocumentStorage(Path(directory))
            upload = UploadFile(
                BytesIO(content),
                filename=r"C:\client\agreement.pdf",
            )

            staged = await storage.stage(upload)

            self.assertEqual(staged.file_name, "agreement.pdf")
            self.assertEqual(staged.mime_type, "application/pdf")
            self.assertEqual(staged.extension, ".pdf")
            self.assertEqual(staged.size_bytes, len(content))
            self.assertEqual(staged.sha256, hashlib.sha256(content).hexdigest())
            self.assertEqual(staged.path.read_bytes(), content)
            storage.discard(staged.path)

    async def test_docx_is_detected_from_zip_package_contents(self) -> None:
        content_types = b"""<?xml version="1.0"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Override PartName="/word/document.xml"
    ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
</Types>"""
        buffer = BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("[Content_Types].xml", content_types)
            archive.writestr("word/document.xml", "<document/>")

        with tempfile.TemporaryDirectory() as directory:
            storage = LocalDocumentStorage(Path(directory))
            staged = await storage.stage(
                UploadFile(BytesIO(buffer.getvalue()), filename="uploaded.bin")
            )

            self.assertEqual(staged.file_name, "uploaded.bin")
            self.assertEqual(
                staged.mime_type,
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
            self.assertEqual(staged.extension, ".docx")
            storage.discard(staged.path)

    async def test_empty_unsupported_and_over_limit_files_are_rejected(self) -> None:
        cases = (
            (b"", "EMPTY_FILE", "empty.pdf"),
            (b"MZ executable", "UNSUPPORTED_FILE_TYPE", "file.exe"),
            (b"%PDF-" + b"x" * MAX_DOCUMENT_SIZE, "FILE_TOO_LARGE", "large.pdf"),
        )
        with tempfile.TemporaryDirectory() as directory:
            storage = LocalDocumentStorage(Path(directory))
            for content, expected_code, filename in cases:
                with self.subTest(expected_code=expected_code):
                    with self.assertRaises(ApiError) as error:
                        await storage.stage(UploadFile(BytesIO(content), filename=filename))
                    self.assertEqual(error.exception.code, expected_code)
            self.assertEqual(list((Path(directory) / ".staging").iterdir()), [])

    async def test_storage_keys_cannot_escape_storage_root(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            storage = LocalDocumentStorage(Path(directory))
            with self.assertRaises(ValueError):
                storage.resolve_key("../outside.pdf")
            with self.assertRaises(ValueError):
                storage.resolve_key(r"..\outside.pdf")


class DocumentVersionApiTests(unittest.TestCase):
    def test_approved_upload_numbers_versions_and_supersedes_previous(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            contract_id = uuid4()
            user = User(
                id=uuid4(),
                email="procurement@northstar.test",
                full_name="Procurement User",
                role=UserRole.PROCUREMENT.value,
                department="Procurement",
                password_hash="test",
                active=True,
            )
            contract = SimpleNamespace(id=contract_id)
            session = AsyncMock(spec=AsyncSession)
            session.scalar.side_effect = [contract, 2]
            session.get.return_value = user
            session.refresh.side_effect = lambda version: setattr(
                version,
                "uploaded_at",
                datetime.now(UTC),
            )
            upload = UploadFile(
                BytesIO(b"%PDF-1.7\napproved document"),
                filename="approved.pdf",
            )

            with (
                patch("backend.app.routers.workspace.require_database_tables"),
                patch(
                    "backend.app.routers.workspace._get_visible_contract",
                    return_value=contract,
                ),
                patch(
                    "backend.app.routers.workspace.settings",
                    SimpleNamespace(
                        document_storage_path=Path(directory),
                        visibility_mode="ALL",
                    ),
                ),
            ):
                response = asyncio.run(
                    upload_contract_version(
                        contract_id,
                        session,
                        user,
                        upload,
                        "APPROVED",
                        "Approved copy",
                    )
                )

            self.assertEqual(response.version_no, 3)
            self.assertEqual(response.version_status, "APPROVED")
            self.assertEqual(
                response.sha256, hashlib.sha256(b"%PDF-1.7\napproved document").hexdigest()
            )
            self.assertTrue((Path(directory) / str(contract_id) / f"{response.id}.pdf").is_file())
            self.assertEqual(session.add.call_count, 2)
            self.assertEqual(session.commit.await_count, 1)

            lock_sql = str(
                session.scalar.await_args_list[0]
                .args[0]
                .compile(
                    dialect=postgresql.dialect(),
                    compile_kwargs={"literal_binds": True},
                )
            )
            self.assertIn("FOR UPDATE", lock_sql)
            supersede_sql = str(
                session.execute.await_args.args[0].compile(
                    dialect=postgresql.dialect(),
                    compile_kwargs={"literal_binds": True},
                )
            )
            self.assertIn("SUPERSEDED", supersede_sql)
            self.assertIn("APPROVED", supersede_sql)

    def test_pdf_stream_is_inline_and_audited(self) -> None:
        content = b"%PDF-1.7\nstreamed contract"
        with tempfile.TemporaryDirectory() as directory:
            contract_id = uuid4()
            version_id = uuid4()
            user = User(
                id=uuid4(),
                email="reader@northstar.test",
                full_name="Reader",
                role=UserRole.PROCUREMENT.value,
                department="Procurement",
                password_hash="test",
                active=True,
            )
            storage_key = f"{contract_id}/{version_id}.pdf"
            file_path = Path(directory) / storage_key
            file_path.parent.mkdir(parents=True)
            file_path.write_bytes(content)
            version = SimpleNamespace(
                id=version_id,
                contract_id=contract_id,
                version_no=1,
                storage_key=storage_key,
                mime_type="application/pdf",
                file_name="contract.pdf",
            )
            session = AsyncMock(spec=AsyncSession)
            session.scalar.return_value = version

            with (
                patch("backend.app.routers.workspace.require_database_tables"),
                patch(
                    "backend.app.routers.workspace._get_visible_contract",
                    return_value=SimpleNamespace(id=contract_id),
                ),
                patch(
                    "backend.app.routers.workspace.settings",
                    SimpleNamespace(
                        document_storage_path=Path(directory),
                        visibility_mode="ALL",
                    ),
                ),
            ):
                response = asyncio.run(
                    stream_contract_version(
                        contract_id,
                        version_id,
                        session,
                        user,
                    )
                )

            self.assertIsInstance(response, FileResponse)
            self.assertEqual(response.media_type, "application/pdf")
            self.assertIn("inline", response.headers["content-disposition"])
            self.assertEqual(session.add.call_args.args[0].action, "DOCUMENT_VIEWED")
            session.commit.assert_awaited_once()

            messages: list[dict[str, object]] = []
            response_finished = asyncio.Event()

            async def receive() -> dict[str, object]:
                await response_finished.wait()
                return {"type": "http.disconnect"}

            async def send(message: dict[str, object]) -> None:
                messages.append(message)
                if message["type"] == "http.response.body" and not message.get("more_body", False):
                    response_finished.set()

            asyncio.run(
                response(
                    {
                        "type": "http",
                        "asgi": {"version": "3.0", "spec_version": "2.3"},
                        "http_version": "1.1",
                        "method": "GET",
                        "scheme": "http",
                        "path": "/document",
                        "raw_path": b"/document",
                        "query_string": b"",
                        "root_path": "",
                        "headers": [],
                        "client": ("test-client", 1234),
                        "server": ("test-server", 80),
                    },
                    receive,
                    send,
                )
            )
            streamed = b"".join(
                message.get("body", b"")
                for message in messages
                if message["type"] == "http.response.body"
            )
            self.assertEqual(streamed, content)

    def test_storage_failure_does_not_commit_a_version(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            contract_id = uuid4()
            user = User(
                id=uuid4(),
                email="procurement@northstar.test",
                full_name="Procurement User",
                role=UserRole.PROCUREMENT.value,
                department="Procurement",
                password_hash="test",
                active=True,
            )
            contract = SimpleNamespace(id=contract_id)
            session = AsyncMock(spec=AsyncSession)
            session.scalar.side_effect = [contract, 0]
            upload = UploadFile(
                BytesIO(b"%PDF-1.7\ncontract"),
                filename="contract.pdf",
            )

            with (
                patch("backend.app.routers.workspace.require_database_tables"),
                patch(
                    "backend.app.routers.workspace._get_visible_contract",
                    return_value=contract,
                ),
                patch(
                    "backend.app.routers.workspace.settings",
                    SimpleNamespace(
                        document_storage_path=Path(directory),
                        visibility_mode="ALL",
                    ),
                ),
                patch(
                    "backend.app.routers.workspace.LocalDocumentStorage.publish",
                    side_effect=OSError("disk unavailable"),
                ),
            ):
                with self.assertRaises(ApiError) as error:
                    asyncio.run(
                        upload_contract_version(
                            contract_id,
                            session,
                            user,
                            upload,
                            "DRAFT",
                        )
                    )

            self.assertEqual(error.exception.code, "STORAGE_UNAVAILABLE")
            session.rollback.assert_awaited_once()
            session.commit.assert_not_awaited()
            session.add.assert_not_called()


if __name__ == "__main__":
    unittest.main()
