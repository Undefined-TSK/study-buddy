"""风险页的视觉解析器：只把质量闸门挡下的页面交给视觉模型。

原则（专人干专事）：
- 纯文字页仍走本地 PyMuPDF，零成本；
- 只有 `needs_ocr` / `needs_advanced_parse` 页渲染成图，送视觉模型；
- 输出必须是有 schema 的结构化 JSON，禁止自由文本，防止模型发挥。
"""

import base64
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import fitz
from pydantic import BaseModel, Field

from app.config import Settings
from app.llm.client import LlmClient

PARSER_NAME = "llm-vision-structured"

SYSTEM_PROMPT = (
    "你是理工科教材页面的结构化转录器。"
    "只转录页面真实内容，不解释、不补充、不推断缺失信息；"
    "看不清的内容用 [不确定] 标注原文位置，不要编造。"
    "文字保留原有顺序；公式写成 LaTeX；表格按行列写成 markdown；"
    "插图和图表用一句话描述其表达的信息，并标注为 figure。"
)

PAGE_SCHEMA = {
    "type": "object",
    "properties": {
        "page_number": {"type": "integer"},
        "blocks": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "kind": {
                        "type": "string",
                        "enum": ["heading", "text", "formula", "table", "figure"],
                    },
                    "text": {"type": "string"},
                },
                "required": ["kind", "text"],
                "additionalProperties": False,
            },
        },
        "confidence": {"type": "number"},
        "notes": {"type": "string"},
    },
    "required": ["page_number", "blocks", "confidence", "notes"],
    "additionalProperties": False,
}


class VisionBlock(BaseModel):
    kind: str
    text: str


class VisionPage(BaseModel):
    page_number: int
    blocks: list[VisionBlock] = Field(default_factory=list)
    confidence: float = 0.0
    notes: str = ""


@dataclass(slots=True)
class VisionAdvancedParser:
    client: LlmClient
    dpi: int = 150
    min_confidence: float = 0.35

    def parse_pages(
        self,
        pdf_path: Path,
        page_numbers: list[int],
        should_cancel: Callable[[], bool] | None = None,
    ) -> dict[int, dict[str, Any]]:
        results: dict[int, dict[str, Any]] = {}
        with fitz.open(pdf_path) as document:
            for page_number in page_numbers:
                if should_cancel is not None and should_cancel():
                    break
                if not 1 <= page_number <= document.page_count:
                    continue
                page = document.load_page(page_number - 1)
                image = page.get_pixmap(dpi=self.dpi).tobytes("png")
                try:
                    payload = self.client.complete_json(
                        system=SYSTEM_PROMPT,
                        user=self._user_content(page_number, image),
                        schema=PAGE_SCHEMA,
                        schema_name="page_transcript",
                    )
                    parsed = VisionPage.model_validate(payload)
                except Exception as error:  # 单页失败不拖垮整批，记录原因后由状态机隔离
                    results[page_number] = {
                        "status": "failed",
                        "text": "",
                        "blocks": [],
                        "error": f"{type(error).__name__}: {error}"[:200],
                    }
                    continue
                blocks = [
                    {"kind": block.kind, "text": block.text.strip()}
                    for block in parsed.blocks
                    if block.text.strip()
                ]
                text = "\n".join(
                    (
                        f"公式：{block['text']}"
                        if block["kind"] == "formula"
                        else block["text"]
                    )
                    for block in blocks
                )
                results[page_number] = {
                    "status": "parsed" if blocks else "empty",
                    "text": text,
                    "blocks": blocks,
                    "confidence": parsed.confidence,
                    "notes": parsed.notes,
                    "low_confidence": parsed.confidence < self.min_confidence,
                }
        return results

    @staticmethod
    def _user_content(page_number: int, image: bytes) -> list[dict[str, Any]]:
        encoded = base64.b64encode(image).decode("ascii")
        return [
            {
                "type": "text",
                "text": (
                    f"这是教材第 {page_number} 页的渲染图。"
                    "按块转录全部内容，包括公式、表格与插图说明。"
                ),
            },
            {
                "type": "image_url",
                "image_url": {"url": f"data:image/png;base64,{encoded}"},
            },
        ]


def build_advanced_parser(settings: Settings) -> VisionAdvancedParser | None:
    if not settings.llm_vision_model:
        return None
    if not settings.llm_base_url or not settings.llm_api_key:
        return None
    client = LlmClient(
        base_url=settings.llm_base_url.rstrip("/"),
        api_key=settings.llm_api_key,
        model=settings.llm_vision_model,
        timeout_seconds=settings.llm_timeout_seconds,
        reasoning_effort=settings.llm_vision_reasoning_effort,
    )
    return VisionAdvancedParser(client=client)
