"""风险页高级解析：视觉模型只处理质量闸门挡下的页面。"""

import json
from pathlib import Path

import fitz
import httpx
import pytest
from app.config import Settings
from app.ingestion import IngestionCancelled, ingest_document, parse_pdf
from app.llm.client import LlmClient
from app.llm.vision_parser import VisionAdvancedParser, build_advanced_parser


def make_image_only_pdf(path: Path) -> None:
    """整页只有一张图，本地解析应当判为 needs_ocr。"""
    image = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 600, 800), 0)
    image.clear_with(200)
    document = fitz.open()
    page = document.new_page()
    page.insert_image(page.rect, pixmap=image)
    document.save(path)
    document.close()


class RecordingParser:
    def __init__(self, text: str, fail_pages: set[int] | None = None) -> None:
        self.text = text
        self.fail_pages = fail_pages or set()
        self.calls: list[list[int]] = []

    def parse_pages(self, pdf_path: Path, page_numbers: list[int]):
        self.calls.append(list(page_numbers))
        results = {}
        for page_number in page_numbers:
            if page_number in self.fail_pages:
                results[page_number] = {
                    "status": "failed",
                    "text": "",
                    "blocks": [],
                    "error": "boom",
                }
            else:
                results[page_number] = {
                    "status": "parsed",
                    "text": self.text,
                    "blocks": [{"kind": "text", "text": self.text}],
                    "confidence": 0.9,
                    "model": "vision-test",
                }
        return results


def test_risk_pages_are_skipped_without_advanced_parser(tmp_path: Path):
    pdf_path = tmp_path / "scan.pdf"
    make_image_only_pdf(pdf_path)
    parsed = parse_pdf(pdf_path, "doc-scan", tmp_path / "storage", "space-1")
    assert parsed.manifest["risk_pages"] == [1]
    assert parsed.chunks == []


def test_advanced_parser_unlocks_risk_pages(tmp_path: Path):
    pdf_path = tmp_path / "scan.pdf"
    make_image_only_pdf(pdf_path)
    parser = RecordingParser("牛顿-莱布尼茨公式把定积分与原函数联系起来。")
    summary = ingest_document(
        pdf_path,
        "space-1",
        "doc-scan",
        storage_dir=tmp_path / "storage",
        probe_only=True,
        advanced_parser=parser,
    )
    assert parser.calls == [[1]]
    assert summary["status"] == "ready"
    assert summary["risk_pages"] == []
    assert summary["chunk_count"] == 1
    manifest = json.loads(
        (tmp_path / "storage" / "parsed" / "doc-scan" / "manifest.json").read_text(
            encoding="utf-8"
        )
    )
    assert manifest["risk_pages"] == []
    chunks = [
        json.loads(line)
        for line in (tmp_path / "storage" / "parsed" / "doc-scan" / "chunks.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
        if line.strip()
    ]
    assert chunks[0]["parser"] == "llm-vision-structured"
    advanced = summary["advanced_parse"]
    assert advanced["status"] == "completed"
    assert advanced["parsed_pages"] == [1]


def test_failed_pages_keep_document_in_review_state(tmp_path: Path):
    pdf_path = tmp_path / "scan.pdf"
    make_image_only_pdf(pdf_path)
    summary = ingest_document(
        pdf_path,
        "space-1",
        "doc-scan",
        storage_dir=tmp_path / "storage",
        probe_only=True,
        advanced_parser=RecordingParser("x", fail_pages={1}),
    )
    assert summary["status"] == "needs_review"
    assert summary["risk_pages"] == [1]
    assert summary["advanced_parse"]["failed_pages"] == [1]


def vision_client(handler) -> LlmClient:
    return LlmClient(
        base_url="https://llm.example.test/v1",
        api_key="k",
        model="vision-test",
        transport=httpx.MockTransport(handler),
    )


def test_vision_parser_structures_formula_blocks(tmp_path: Path):
    pdf_path = tmp_path / "scan.pdf"
    make_image_only_pdf(pdf_path)
    captured: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(json.loads(request.content))
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "page_number": 1,
                                    "blocks": [
                                        {"kind": "heading", "text": "第五章 定积分"},
                                        {"kind": "formula", "text": r"\int_0^1 x\,dx=\frac{1}{2}"},
                                        {"kind": "table", "text": "| 区间 | 值 |\n| --- | --- |"},
                                    ],
                                    "confidence": 0.82,
                                    "notes": "",
                                },
                                ensure_ascii=False,
                            )
                        }
                    }
                ]
            },
        )

    parser = VisionAdvancedParser(vision_client(handler))
    results = parser.parse_pages(pdf_path, [1])
    assert results[1]["status"] == "parsed"
    assert "公式：" in results[1]["text"]
    assert results[1]["confidence"] == 0.82
    user_content = captured[0]["messages"][1]["content"]
    assert isinstance(user_content, list)
    assert user_content[1]["image_url"]["url"].startswith("data:image/png;base64,")


def test_vision_parser_records_page_failure_without_raising(tmp_path: Path):
    pdf_path = tmp_path / "scan.pdf"
    make_image_only_pdf(pdf_path)
    parser = VisionAdvancedParser(
        vision_client(lambda request: httpx.Response(500, text="down"))
    )
    results = parser.parse_pages(pdf_path, [1])
    assert results[1]["status"] == "failed"
    assert "error" in results[1]


def test_build_advanced_parser_requires_configuration():
    assert build_advanced_parser(Settings(llm_base_url=None, llm_api_key=None)) is None
    parser = build_advanced_parser(
        Settings(llm_base_url="https://llm.example.test/v1", llm_api_key="k")
    )
    assert isinstance(parser, VisionAdvancedParser)
    assert parser.client.model == "qwen3-vl:8b-instruct"


def test_build_advanced_parser_uses_vision_model_and_can_be_disabled():
    parser = build_advanced_parser(
        Settings(
            llm_base_url="http://127.0.0.1:11434/v1",
            llm_api_key="ollama",
            llm_model="qwen3.5:9b",
            llm_vision_model="qwen3-vl:8b-instruct",
            llm_vision_reasoning_effort="none",
        )
    )
    assert parser is not None
    assert parser.client.model == "qwen3-vl:8b-instruct"
    assert parser.client.reasoning_effort == "none"

    disabled = build_advanced_parser(
        Settings(
            llm_base_url="http://127.0.0.1:11434/v1",
            llm_api_key="ollama",
            llm_vision_model="",
        )
    )
    assert disabled is None


def test_vision_parser_ignores_out_of_range_pages(tmp_path: Path):
    pdf_path = tmp_path / "scan.pdf"
    make_image_only_pdf(pdf_path)
    parser = VisionAdvancedParser(vision_client(lambda request: pytest.fail("不应请求")))
    assert parser.parse_pages(pdf_path, [9]) == {}


def test_ingest_document_aborts_before_parse_when_cancelled(tmp_path: Path):
    pdf_path = tmp_path / "scan.pdf"
    make_image_only_pdf(pdf_path)
    with pytest.raises(IngestionCancelled):
        ingest_document(
            pdf_path,
            "space-1",
            "doc-cancelled",
            storage_dir=tmp_path / "storage",
            probe_only=True,
            is_cancelled=lambda: True,
        )
    assert not (tmp_path / "storage" / "parsed" / "doc-cancelled").exists()


def test_vision_parser_stops_between_pages_when_cancelled(tmp_path: Path):
    pdf_path = tmp_path / "scan.pdf"
    make_image_only_pdf(pdf_path)
    checks = 0

    def should_cancel() -> bool:
        nonlocal checks
        checks += 1
        return True

    parser = VisionAdvancedParser(
        vision_client(lambda request: pytest.fail("取消后不应请求模型"))
    )
    assert parser.parse_pages(pdf_path, [1], should_cancel=should_cancel) == {}
    assert checks == 1
