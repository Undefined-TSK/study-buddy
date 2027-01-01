import base64
import json
from pathlib import Path

import fitz
import pytest
from app.embedding import FastEmbedVectorService
from app.ingestion import ingest_document, parse_pdf, semantic_chunks
from app.vector_store import MATERIAL_COLLECTION, SPACE_PROFILE_COLLECTION, VectorStore
from qdrant_client import QdrantClient, models


def make_ready_pdf(path: Path) -> None:
    document = fitz.open()
    page = document.new_page()
    page.insert_text(
        (72, 72),
        "This ready paragraph explains a mathematical limit using plain English text.",
        fontsize=12,
    )
    page.insert_text(
        (72, 108),
        "A second native PDF block provides enough visible characters for local parsing.",
        fontsize=12,
    )
    document.save(path)
    document.close()


def make_pua_pdf(path: Path) -> None:
    characters = [1] + [65] * 45 + [66] * 10
    codes = sorted(set(characters))
    mappings = "\n".join(
        f"<{code:02X}> <{0xE000 if code == 1 else code:04X}>" for code in codes
    )
    cmap = f"""/CIDInit /ProcSet findresource begin
12 dict begin begincmap
/CIDSystemInfo << /Registry (Adobe) /Ordering (UCS) /Supplement 0 >> def
/CMapName /Custom-UCS def
/CMapType 2 def
1 begincodespacerange
<00> <FF>
endcodespacerange
{len(codes)} beginbfchar
{mappings}
endbfchar
endcmap
CMapName currentdict /CMap defineresource pop
end
end""".encode()
    content = (
        f"BT /F1 12 Tf 72 720 Td <{bytes(characters).hex().upper()}> Tj ET".encode()
    )
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>",
        b"<< /Length %d >>\nstream\n" % len(content) + content + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /ToUnicode 6 0 R >>",
        b"<< /Length %d >>\nstream\n" % len(cmap) + cmap + b"\nendstream",
    ]
    output = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, value in enumerate(objects, start=1):
        offsets.append(len(output))
        output.extend(f"{number} 0 obj\n".encode() + value + b"\nendobj\n")
    xref_offset = len(output)
    output.extend(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode())
    for offset in offsets:
        output.extend(f"{offset:010d} 00000 n \n".encode())
    output.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
        f"startxref\n{xref_offset}\n%%EOF\n".encode()
    )
    path.write_bytes(output)


def test_ready_text_persists_artifacts_and_chunk_payload(tmp_path: Path):
    pdf_path = tmp_path / "ready.pdf"
    make_ready_pdf(pdf_path)

    result = parse_pdf(pdf_path, "doc-ready", tmp_path / "storage", "space-a")
    page = result.manifest["pages"][0]

    assert page["status"] == "ready_text"
    assert page["visible_char_count"] >= 40
    assert page["bad_char_ratio"] < 0.005
    assert result.chunks
    required = {
        "space_id",
        "document_id",
        "chunk_id",
        "page_start",
        "page_end",
        "text",
        "source_sha256",
        "parser_version",
    }
    assert all(required <= chunk.keys() for chunk in result.chunks)
    assert {chunk["space_id"] for chunk in result.chunks} == {"space-a"}
    assert result.manifest_path.is_file()
    assert result.blocks_path.is_file()
    assert result.chunks_path.is_file()
    assert len(result.chunks_path.read_text(encoding="utf-8").splitlines()) == len(
        result.chunks
    )
    assert result.manifest["source_sha256"] == result.chunks[0]["source_sha256"]


def test_pua_page_is_excluded_from_chunks_and_has_review_image(tmp_path: Path):
    pua_path = tmp_path / "pua.pdf"
    make_pua_pdf(pua_path)

    summary = ingest_document(
        pua_path,
        "space-a",
        "doc-pua",
        storage_dir=tmp_path / "storage",
        probe_only=True,
    )
    pages = json.loads(Path(summary["manifest_path"]).read_text(encoding="utf-8"))["pages"]

    assert [page["status"] for page in pages] == ["needs_advanced_parse"]
    assert pages[0]["bad_char_types"]["private_use_area"] == 1
    assert "private_use_area" in pages[0]["reasons"]
    assert Path(summary["chunks_path"]).read_text(encoding="utf-8") == ""
    assert summary["status"] == "needs_review"
    assert summary["vector_count"] == 0
    assert summary["embedding"]["status"] == "skipped_probe_only"
    assert (Path(summary["review_dir"]) / "page-0001.png").is_file()


def test_blank_and_full_page_image_are_separated(tmp_path: Path):
    pdf_path = tmp_path / "blank-scan.pdf"
    document = fitz.open()
    document.new_page()
    scan_page = document.new_page()
    png = base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
    )
    scan_page.insert_image(scan_page.rect, stream=png)
    document.save(pdf_path)
    document.close()

    result = parse_pdf(pdf_path, "doc-scan", tmp_path / "storage", "space-a")

    assert [page["status"] for page in result.manifest["pages"]] == [
        "blank",
        "needs_ocr",
    ]
    assert result.manifest["pages"][1]["image_count"] == 1
    assert result.manifest["pages"][1]["image_coverage_ratio"] >= 0.99
    assert result.chunks == []
    assert (result.output_dir / "review" / "page-0001.png").is_file()
    assert (result.output_dir / "review" / "page-0002.png").is_file()


def test_semantic_chunks_use_sentence_boundaries_and_respect_maximum():
    long_block = "甲" * 790 + "。" + "乙" * 790 + "。" + "丙" * 300 + "。"

    chunks = semantic_chunks([long_block], target_chars=800, max_chars=1200)

    assert len(chunks) == 2
    assert all(len(chunk) <= 1200 for chunk in chunks)
    assert chunks[0].endswith("。")
    assert chunks[1].endswith("。")
    assert "".join(chunks).replace("\n", "") == long_block


def test_empty_mismatched_material_collection_is_rebuilt_as_512(tmp_path: Path):
    qdrant_path = tmp_path / "qdrant"
    client = QdrantClient(path=str(qdrant_path))
    client.create_collection(
        collection_name=MATERIAL_COLLECTION,
        vectors_config=models.VectorParams(size=8, distance=models.Distance.COSINE),
    )
    client.close()

    store = VectorStore(qdrant_path, 512)
    try:
        assert store.client.get_collection(MATERIAL_COLLECTION).config.params.vectors.size == 512
        assert store.client.count(MATERIAL_COLLECTION, exact=True).count == 0
    finally:
        store.close()


def test_nonempty_mismatched_collection_raises_without_deleting_points(tmp_path: Path):
    qdrant_path = tmp_path / "qdrant"
    client = QdrantClient(path=str(qdrant_path))
    client.create_collection(
        collection_name=MATERIAL_COLLECTION,
        vectors_config=models.VectorParams(size=8, distance=models.Distance.COSINE),
    )
    client.upsert(
        collection_name=MATERIAL_COLLECTION,
        points=[models.PointStruct(id=7, vector=[0.1] * 8, payload={"keep": True})],
    )
    client.close()

    with pytest.raises(ValueError, match="refusing to delete or rebuild"):
        VectorStore(qdrant_path, 512)

    client = QdrantClient(path=str(qdrant_path))
    try:
        assert client.get_collection(MATERIAL_COLLECTION).config.params.vectors.size == 8
        assert client.retrieve(MATERIAL_COLLECTION, ids=[7])[0].payload == {"keep": True}
    finally:
        client.close()


def test_embedding_service_upserts_only_material_with_isolation_payload(tmp_path: Path):
    pdf_path = tmp_path / "ready.pdf"
    make_ready_pdf(pdf_path)
    parsed = parse_pdf(pdf_path, "doc-embed", tmp_path / "storage", "space-z")
    store = VectorStore(tmp_path / "qdrant", 512)

    class FakeModel:
        def embed(self, texts, batch_size):
            assert batch_size == 16
            return iter([[0.25] * 512 for _ in texts])

    try:
        service = FastEmbedVectorService(store, tmp_path / "models")
        service._model = FakeModel()
        count = service.embed_and_upsert(
            "doc-embed",
            "space-z",
            parsed.manifest["source_sha256"],
            parsed.chunks,
        )
        assert count == len(parsed.chunks)
        points, _ = store.client.scroll(
            collection_name=MATERIAL_COLLECTION, limit=10, with_payload=True
        )
        assert len(points) == len(parsed.chunks)
        for point in points:
            assert point.payload["space_id"] == "space-z"
            assert point.payload["document_id"] == "doc-embed"
            assert point.payload["source_sha256"] == parsed.manifest["source_sha256"]
            assert point.payload["embedding_dimensions"] == 512
        assert store.client.count(SPACE_PROFILE_COLLECTION, exact=True).count == 0
    finally:
        store.close()


def test_embed_query_goes_through_fastembed_text_embedding(tmp_path: Path):
    store = VectorStore(tmp_path / "qdrant", 512)
    calls: list[tuple[list[str], int]] = []

    class FakeModel:
        def embed(self, texts, batch_size):
            calls.append((list(texts), batch_size))
            return iter([[0.5] * 512 for _ in texts])

    service = FastEmbedVectorService(store, tmp_path / "models")
    service._model = FakeModel()
    try:
        vector = service.embed_query("定积分的定义")

        assert calls == [(["定积分的定义"], 1)]
        assert len(vector) == 512
        assert vector[0] == 0.5
    finally:
        store.close()


def test_embed_query_rejects_vector_with_wrong_dimensions(tmp_path: Path):
    store = VectorStore(tmp_path / "qdrant", 512)

    class WrongModel:
        def embed(self, texts, batch_size):
            return iter([[0.5] * 8 for _ in texts])

    service = FastEmbedVectorService(store, tmp_path / "models")
    service._model = WrongModel()
    try:
        with pytest.raises(ValueError, match="does not match 512"):
            service.embed_query("定积分的定义")
    finally:
        store.close()

