"""Text chunking strategies for extracted DocumentText segments (CC-10)."""

import uuid
from dataclasses import dataclass
from typing import Literal

from app.core.enums import DocumentSourceKind
from app.documents.models import DocumentText

ChunkStrategy = Literal["structure_recursive", "fixed"]

DEFAULT_MAX_CHARS = 800
DEFAULT_OVERLAP = 100
_SEPARATORS = ("\n\n", "\n", ". ", "? ", "! ", " ")


@dataclass(frozen=True, slots=True)
class TextChunk:
    """Single chunk derived from a DocumentText segment without crossing boundaries."""

    document_text_id: uuid.UUID
    source_kind: DocumentSourceKind
    contract_version_id: uuid.UUID | None
    document_version_id: uuid.UUID | None
    chunk_strategy: str
    chunk_index: int
    page_no: int | None
    section: str | None
    text: str


def _append_oversized(pieces: list[str], piece: str, max_chars: int, rest_seps: tuple[str, ...]) -> None:
    if len(piece) <= max_chars:
        pieces.append(piece)
    else:
        pieces.extend(_split_recursive(piece, max_chars, rest_seps))


def _split_recursive(text: str, max_chars: int, seps: tuple[str, ...]) -> list[str]:
    """Split text into pieces <= max_chars using the first separator that fits."""
    cleaned = text.strip()
    if not cleaned:
        return []
    if len(cleaned) <= max_chars:
        return [cleaned]
    if not seps:
        return [cleaned[i : i + max_chars].strip() for i in range(0, len(cleaned), max_chars)]

    sep = seps[0]
    parts = [p.strip() for p in cleaned.split(sep) if p.strip()]
    if len(parts) <= 1:
        return _split_recursive(cleaned, max_chars, seps[1:])

    pieces: list[str] = []
    current = ""
    for piece in parts:
        candidate = f"{current}{sep}{piece}" if current else piece
        if len(candidate) <= max_chars:
            current = candidate
            continue
        if current:
            pieces.append(current)
            current = ""
        if len(piece) <= max_chars:
            current = piece
        else:
            _append_oversized(pieces, piece, max_chars, seps[1:])
    if current:
        pieces.append(current)
    return pieces


def _merge_with_overlap(pieces: list[str], max_chars: int, overlap: int) -> list[str]:
    """Merge small pieces up to max_chars and prepend trailing overlap from prior chunk."""
    if not pieces:
        return []
    chunks: list[str] = []
    for piece in pieces:
        if not chunks:
            chunks.append(piece)
            continue
        prev = chunks[-1]
        if len(prev) + 1 + len(piece) <= max_chars:
            chunks[-1] = f"{prev}\n{piece}"
        else:
            tail = prev[-overlap:].lstrip() if overlap > 0 and len(prev) > overlap else ""
            if tail and len(tail) + 1 + len(piece) <= max_chars:
                chunks.append(f"{tail} {piece}")
            else:
                chunks.append(piece)
    return chunks


def _chunk_fixed(text: str, max_chars: int, overlap: int) -> list[str]:
    """Split text into fixed-size character windows with overlap."""
    cleaned = text.strip()
    if not cleaned:
        return []
    if len(cleaned) <= max_chars:
        return [cleaned]
    stride = max(1, max_chars - overlap)
    result: list[str] = []
    start = 0
    while start < len(cleaned):
        window = cleaned[start : start + max_chars].strip()
        if window:
            result.append(window)
        if start + max_chars >= len(cleaned):
            break
        start += stride
    return result


def chunk_text(
    text: str,
    *,
    strategy: ChunkStrategy = "structure_recursive",
    max_chars: int = DEFAULT_MAX_CHARS,
    overlap: int = DEFAULT_OVERLAP,
) -> list[str]:
    """Chunk a single segment's text using the requested strategy."""
    if strategy == "fixed":
        return _chunk_fixed(text, max_chars, overlap)
    if strategy == "structure_recursive":
        pieces = _split_recursive(text, max_chars, _SEPARATORS)
        return _merge_with_overlap(pieces, max_chars, overlap)
    raise ValueError(f"Unknown chunk strategy: {strategy}")


def chunk_segments(
    segments: list[DocumentText],
    *,
    strategy: ChunkStrategy = "structure_recursive",
    max_chars: int = DEFAULT_MAX_CHARS,
    overlap: int = DEFAULT_OVERLAP,
) -> list[TextChunk]:
    """Chunk ordered DocumentText rows without ever crossing page or section boundaries."""
    chunks: list[TextChunk] = []
    idx = 0
    for seg in segments:
        for piece in chunk_text(
            seg.text, strategy=strategy, max_chars=max_chars, overlap=overlap
        ):
            chunks.append(
                TextChunk(
                    document_text_id=seg.id,
                    source_kind=seg.source_kind,
                    contract_version_id=seg.contract_version_id,
                    document_version_id=seg.document_version_id,
                    chunk_strategy=strategy,
                    chunk_index=idx,
                    page_no=seg.page_no,
                    section=seg.section,
                    text=piece,
                )
            )
            idx += 1
    return chunks
