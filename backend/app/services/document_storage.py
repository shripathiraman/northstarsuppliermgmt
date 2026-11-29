import hashlib
import logging
import os
import tempfile
import xml.etree.ElementTree as ET
import zipfile
import zlib
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from fastapi import UploadFile

from backend.app.errors import ApiError

MAX_DOCUMENT_SIZE = 20 * 1024 * 1024
_CHUNK_SIZE = 64 * 1024
_DOCX_CONTENT_TYPE = (
    "application/vnd.openxmlformats-officedocument."
    "wordprocessingml.document.main+xml"
)
_CONTENT_TYPES_NS = "{http://schemas.openxmlformats.org/package/2006/content-types}"
logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class StagedDocument:
    path: Path
    file_name: str
    mime_type: str
    extension: str
    size_bytes: int
    sha256: str


class LocalDocumentStorage:
    def __init__(self, root: Path) -> None:
        self.root = root

    async def stage(self, upload: UploadFile) -> StagedDocument:
        file_name = _safe_file_name(upload.filename)
        staging_path: Path | None = None
        try:
            staging_dir = self.root / ".staging"
            staging_dir.mkdir(parents=True, exist_ok=True)
            descriptor, temp_name = tempfile.mkstemp(
                prefix="upload-",
                suffix=".tmp",
                dir=staging_dir,
            )
            staging_path = Path(temp_name)
            digest = hashlib.sha256()
            size_bytes = 0
            header = bytearray()

            with os.fdopen(descriptor, "wb") as staged_file:
                while chunk := await upload.read(_CHUNK_SIZE):
                    size_bytes += len(chunk)
                    if size_bytes > MAX_DOCUMENT_SIZE:
                        raise ApiError(
                            413,
                            "FILE_TOO_LARGE",
                            "The document exceeds the 20 MB upload limit.",
                        )
                    if len(header) < 1024:
                        header.extend(chunk[: 1024 - len(header)])
                    digest.update(chunk)
                    staged_file.write(chunk)
        except ApiError:
            self.discard(staging_path)
            raise
        except OSError as error:
            self.discard(staging_path)
            raise ApiError(
                503,
                "STORAGE_UNAVAILABLE",
                "Document storage is unavailable.",
            ) from error
        except Exception:
            self.discard(staging_path)
            raise

        if size_bytes == 0:
            self.discard(staging_path)
            raise ApiError(422, "EMPTY_FILE", "The uploaded document is empty.")

        detected = _detect_document_type(staging_path, bytes(header))
        if detected is None:
            self.discard(staging_path)
            raise ApiError(
                415,
                "UNSUPPORTED_FILE_TYPE",
                "Only valid PDF and DOCX documents are supported.",
            )

        mime_type, extension = detected
        return StagedDocument(
            path=staging_path,
            file_name=file_name,
            mime_type=mime_type,
            extension=extension,
            size_bytes=size_bytes,
            sha256=digest.hexdigest(),
        )

    def publish(self, staged_path: Path, storage_key: str) -> Path:
        destination = self.resolve_key(storage_key)
        destination.parent.mkdir(parents=True, exist_ok=True)
        os.replace(staged_path, destination)
        return destination

    def resolve_key(self, storage_key: str) -> Path:
        if "\\" in storage_key:
            raise ValueError("Storage keys must use POSIX separators")
        key_path = PurePosixPath(storage_key)
        if key_path.is_absolute() or ".." in key_path.parts:
            raise ValueError("Storage key must be a relative path")

        root = self.root.resolve()
        candidate = (root / Path(*key_path.parts)).resolve()
        if candidate == root or root not in candidate.parents:
            raise ValueError("Storage key resolves outside the storage root")
        return candidate

    def discard(self, path: Path | None) -> None:
        if path is None:
            return
        try:
            path.unlink(missing_ok=True)
        except OSError:
            logger.exception("Could not remove staged document %s", path)

    def remove(self, storage_key: str) -> None:
        try:
            self.resolve_key(storage_key).unlink(missing_ok=True)
        except (OSError, ValueError):
            logger.exception("Could not remove document storage key %s", storage_key)


def _safe_file_name(filename: str | None) -> str:
    normalized = (filename or "").replace("\\", "/").rsplit("/", maxsplit=1)[-1]
    normalized = "".join(character for character in normalized if character.isprintable())
    normalized = normalized.strip()
    if not normalized:
        raise ApiError(422, "VALIDATION_ERROR", "A document filename is required.")
    return normalized[:255]


def _detect_document_type(
    path: Path,
    header: bytes,
) -> tuple[str, str] | None:
    if header.find(b"%PDF-") >= 0:
        return "application/pdf", ".pdf"
    if not header.startswith(b"PK"):
        return None

    try:
        with zipfile.ZipFile(path) as archive:
            names = set(archive.namelist())
            if "word/document.xml" not in names:
                return None
            content_types = archive.getinfo("[Content_Types].xml")
            if content_types.file_size > 1024 * 1024:
                return None
            root = ET.fromstring(archive.read(content_types))
            has_word_document = any(
                element.attrib.get("PartName") == "/word/document.xml"
                and element.attrib.get("ContentType") == _DOCX_CONTENT_TYPE
                for element in root.findall(f"{_CONTENT_TYPES_NS}Override")
            )
            if has_word_document:
                return (
                    "application/vnd.openxmlformats-officedocument."
                    "wordprocessingml.document",
                    ".docx",
                )
    except (
        OSError,
        KeyError,
        RuntimeError,
        ET.ParseError,
        zipfile.BadZipFile,
        zipfile.LargeZipFile,
        zlib.error,
    ):
        return None
    return None
