"""空间资料片段读取的唯一入口：解析产物按 space_id 归组，供考点与练习共用。"""

import json
import re
from pathlib import Path
from typing import Any

from app.services.storage import parsed_root

SENTENCE_BREAK = re.compile(r"(?<=[。！？!?；;])|\n+")


def collect_space_chunks(storage_dir: Path, space_id: str) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    root = parsed_root(storage_dir)
    if not root.is_dir():
        return records
    for document_dir in sorted(root.iterdir()):
        chunks_path = document_dir / "chunks.jsonl"
        if not chunks_path.is_file():
            continue
        with chunks_path.open("r", encoding="utf-8") as source_file:
            for line in source_file:
                line = line.strip()
                if not line:
                    continue
                try:
                    record = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if record.get("space_id") == space_id:
                    records.append(record)
    records.sort(
        key=lambda item: (str(item.get("document_id")), item.get("page_start", 0))
    )
    return records


def chunks_for_pages(
    chunks: list[dict[str, Any]], page_refs: list[int]
) -> list[dict[str, Any]]:
    refs = {int(page) for page in page_refs}
    return [chunk for chunk in chunks if int(chunk.get("page_start", 0)) in refs]


def first_sentence(text: str, limit: int = 160) -> str:
    cleaned = re.sub(r"[ \t]+", " ", str(text)).strip()
    pieces = [piece.strip() for piece in SENTENCE_BREAK.split(cleaned) if piece.strip()]
    sentence = pieces[0] if pieces else cleaned
    return sentence[:limit]


def page_excerpts(
    chunks: list[dict[str, Any]], *, limit_per_page: int = 2, max_chars: int = 160
) -> list[dict[str, Any]]:
    """按页码顺序取每个 chunk 的首句，带 document_id 与 page，可直接作为出处引用。"""
    excerpts: list[dict[str, Any]] = []
    seen_pages: dict[int, int] = {}
    for chunk in chunks:
        page = int(chunk.get("page_start", 0))
        if not page:
            continue
        if seen_pages.get(page, 0) >= limit_per_page:
            continue
        text = first_sentence(str(chunk.get("text", "")), max_chars)
        if not text:
            continue
        seen_pages[page] = seen_pages.get(page, 0) + 1
        excerpts.append(
            {
                "document_id": str(chunk.get("document_id") or "") or None,
                "page": page,
                "excerpt": text,
            }
        )
    return excerpts
