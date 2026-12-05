"""Unit tests for text chunking strategies (CC-10 T1)."""

import uuid

import pytest

from app.core.enums import DocumentSourceKind
from app.documents.models import DocumentText
from app.knowledge.chunk import chunk_segments, chunk_text
from app.knowledge.embed import FakeEmbedder


def test_chunk_text_structure_recursive_respects_max_chars_and_overlap() -> None:
    paras = [f"Paragraph {i}: " + ("clause text " * 20).strip() for i in range(6)]
    body = "\n\n".join(paras)
    chunks = chunk_text(body, strategy="structure_recursive", max_chars=800, overlap=100)
    assert len(chunks) >= 2
    assert all(len(c) <= 800 for c in chunks)
    # Overlap: tail of chunk[0] appears at start of chunk[1]
    assert chunks[0][-40:].strip() in chunks[1]


def test_chunk_text_fixed_windows_and_stride() -> None:
    body = "A" * 1700
    chunks = chunk_text(body, strategy="fixed", max_chars=800, overlap=100)
    assert len(chunks) == 3
    assert len(chunks[0]) == 800
    assert len(chunks[1]) == 800
    assert len(chunks[2]) == 300


def test_chunk_segments_never_crosses_page_or_section_boundary() -> None:
    ver_id = uuid.uuid4()
    seg1 = DocumentText(
        id=uuid.uuid4(),
        source_kind=DocumentSourceKind.CONTRACT_VERSION,
        contract_version_id=ver_id,
        document_version_id=None,
        page_no=1,
        section="§1 Scope",
        text="Short scope clause.",
    )
    seg2 = DocumentText(
        id=uuid.uuid4(),
        source_kind=DocumentSourceKind.CONTRACT_VERSION,
        contract_version_id=ver_id,
        document_version_id=None,
        page_no=2,
        section="§5 Notice",
        text="Written notice of 90 days is required.",
    )

    for strategy in ("structure_recursive", "fixed"):
        chunks = chunk_segments([seg1, seg2], strategy=strategy)
        assert len(chunks) == 2
        assert chunks[0].page_no == 1
        assert chunks[0].section == "§1 Scope"
        assert chunks[0].document_text_id == seg1.id
        assert chunks[1].page_no == 2
        assert chunks[1].section == "§5 Notice"
        assert chunks[1].document_text_id == seg2.id
        assert [c.chunk_index for c in chunks] == [0, 1]


def test_ac_20_17_embedder_rejects_wrong_dimension() -> None:
    with pytest.raises(ValueError, match="384"):
        FakeEmbedder(dim=128).query_embed("notice period")
