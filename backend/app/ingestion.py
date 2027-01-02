import argparse
import hashlib
import json
import re
import unicodedata
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol
from uuid import NAMESPACE_URL, uuid5

import fitz

from app.config import DEFAULT_MODELS_DIR, DEFAULT_STORAGE_DIR

PARSER_NAME = "pymupdf-native-blocks"
PARSER_VERSION = fitz.VersionBind
VISION_PARSER_NAME = "llm-vision-structured"
PAGE_STATUSES = ("ready_text", "needs_ocr", "needs_advanced_parse", "blank")


class IngestionCancelled(Exception):
    """解析任务被调用方取消，Worker 负责清理残留产物。"""


@dataclass(slots=True)
class IngestionConfig:
    min_visible_chars: int = 40
    max_bad_char_ratio: float = 0.005
    ocr_image_coverage: float = 0.30
    target_chunk_chars: int = 800
    max_chunk_chars: int = 1200
    review_dpi: int = 120

    def __post_init__(self) -> None:
        if self.min_visible_chars < 0:
            raise ValueError("min_visible_chars must not be negative")
        if not 0 <= self.max_bad_char_ratio <= 1:
            raise ValueError("max_bad_char_ratio must be between 0 and 1")
        if not 0 < self.ocr_image_coverage <= 1:
            raise ValueError("ocr_image_coverage must be in (0, 1]")
        if not 0 < self.target_chunk_chars <= self.max_chunk_chars:
            raise ValueError("chunk sizes must satisfy 0 < target <= maximum")


class AdvancedParser(Protocol):
    """Future local or explicitly authorized advanced page parser boundary."""

    def parse_pages(
        self,
        pdf_path: Path,
        page_numbers: list[int],
        should_cancel: Callable[[], bool] | None = None,
    ) -> dict[int, dict[str, Any]]: ...


@dataclass(slots=True)
class PageProbe:
    report: dict[str, Any]
    text_blocks: list[dict[str, Any]]
    table_blocks: list[dict[str, Any]]
    image_blocks: list[dict[str, Any]]


@dataclass(slots=True)
class PDFProbe:
    source_sha256: str
    pages: list[PageProbe]


@dataclass(slots=True)
class ParseResult:
    manifest: dict[str, Any]
    chunks: list[dict[str, Any]]
    output_dir: Path
    manifest_path: Path
    blocks_path: Path
    chunks_path: Path


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for data in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(data)
    return digest.hexdigest()


def _text_quality(text: str) -> dict[str, Any]:
    visible_count = 0
    bad_counts = {
        "private_use_area": 0,
        "replacement_character": 0,
        "control_or_format": 0,
    }
    for char in text:
        category = unicodedata.category(char)
        if char == "\ufffd":
            visible_count += 1
            bad_counts["replacement_character"] += 1
        elif category == "Co":
            visible_count += 1
            bad_counts["private_use_area"] += 1
        elif category in {"Cc", "Cf"} and char not in "\n\t\r":
            bad_counts["control_or_format"] += 1
        elif not char.isspace() and category not in {"Cc", "Cf"}:
            visible_count += 1

    bad_count = sum(bad_counts.values())
    return {
        "visible_char_count": visible_count,
        "bad_char_count": bad_count,
        "bad_char_ratio": round(bad_count / max(visible_count, 1), 6),
        "bad_char_types": bad_counts,
    }


def _clean_block_text(text: str) -> str:
    lines = [re.sub(r"[\t ]+", " ", line).strip() for line in text.splitlines()]
    return "\n".join(line for line in lines if line).strip()


def _formula_candidates(page_dict: dict[str, Any]) -> tuple[int, int]:
    candidate_count = 0
    suspect_char_count = 0
    math_font_markers = ("math", "symbol", "cmr", "cmti", "cmsy", "msbm")
    for block in page_dict.get("blocks", []):
        if block.get("type") != 0:
            continue
        for line in block.get("lines", []):
            for span in line.get("spans", []):
                text = span.get("text", "")
                suspect_count = sum(
                    unicodedata.category(char) == "Co" or char == "\ufffd"
                    for char in text
                )
                suspect_char_count += suspect_count
                font = span.get("font", "").lower()
                if text.strip() and (
                    suspect_count or any(marker in font for marker in math_font_markers)
                ):
                    candidate_count += 1
    return candidate_count, suspect_char_count


def _extract_tables(page: fitz.Page) -> tuple[list[dict[str, Any]], int, str | None]:
    try:
        tables = page.find_tables().tables
    except Exception as error:
        return [], 0, f"table_detection_failed: {type(error).__name__}"

    extracted = []
    unreliable_count = 0
    for index, table in enumerate(tables, start=1):
        try:
            rows = table.extract()
        except Exception:
            rows = []
        column_count = max((len(row) for row in rows), default=0)
        filled_cells = sum(
            bool(str(cell).strip()) for row in rows for cell in row if cell is not None
        )
        if len(rows) < 2 or column_count < 2 or filled_cells < 2:
            unreliable_count += 1
            continue
        cleaned_rows = [
            [re.sub(r"\s+", " ", str(cell or "")).strip() for cell in row]
            for row in rows
        ]
        extracted.append(
            {
                "kind": "table",
                "table_index": index,
                "bbox": [round(float(value), 3) for value in table.bbox],
                "text": "\n".join(" | ".join(row) for row in cleaned_rows),
                "rows": cleaned_rows,
            }
        )
    error = "unreliable_table_structure" if unreliable_count else None
    return extracted, len(tables), error


def probe_pdf(pdf_path: str | Path, config: IngestionConfig | None = None) -> PDFProbe:
    config = config or IngestionConfig()
    path = Path(pdf_path).resolve()
    source_sha256 = _sha256(path)
    pages: list[PageProbe] = []

    with fitz.open(path) as document:
        if document.needs_pass:
            raise ValueError("Encrypted PDFs require a password and are not supported")
        for page_index, page in enumerate(document):
            page_number = page_index + 1
            native_blocks = page.get_text("blocks", sort=False)
            page_dict = page.get_text("dict", sort=False)
            text_blocks = []
            raw_page_text = []
            for block in native_blocks:
                if len(block) < 7 or block[6] != 0:
                    continue
                raw_text = str(block[4])
                raw_page_text.append(raw_text)
                text = _clean_block_text(raw_text)
                if not text:
                    continue
                text_blocks.append(
                    {
                        "kind": "text",
                        "native_block_number": int(block[5]),
                        "bbox": [round(float(value), 3) for value in block[:4]],
                        "text": text,
                    }
                )

            image_blocks = []
            for block in page_dict.get("blocks", []):
                if block.get("type") == 1:
                    image_blocks.append(
                        {
                            "kind": "image",
                            "bbox": [
                                round(float(value), 3) for value in block.get("bbox", ())
                            ],
                        }
                    )
            image_count = len(page.get_images(full=True))
            page_area = max(float(page.rect.width * page.rect.height), 1.0)
            image_coverage = max(
                (
                    max(0.0, (block["bbox"][2] - block["bbox"][0]))
                    * max(0.0, (block["bbox"][3] - block["bbox"][1]))
                    / page_area
                    for block in image_blocks
                    if len(block["bbox"]) == 4
                ),
                default=0.0,
            )

            table_blocks, table_count, table_error = _extract_tables(page)
            quality = _text_quality("\n".join(raw_page_text))
            formula_count, suspect_formula_chars = _formula_candidates(page_dict)
            reasons: list[str] = []

            if (
                quality["visible_char_count"] == 0
                and quality["bad_char_count"] == 0
                and image_count == 0
                and not image_blocks
                and table_count == 0
            ):
                status = "blank"
                reasons.append("no_visible_content")
            elif quality["visible_char_count"] < config.min_visible_chars:
                if (image_count or image_blocks) and image_coverage >= config.ocr_image_coverage:
                    status = "needs_ocr"
                    reasons.append("low_visible_text_with_page_image")
                else:
                    status = "needs_advanced_parse"
                    reasons.append("insufficient_visible_text")
            else:
                status = "ready_text"

            bad_types = quality["bad_char_types"]
            if quality["bad_char_count"] and (
                quality["bad_char_ratio"] >= config.max_bad_char_ratio
            ):
                status = "needs_advanced_parse"
                reasons.append("bad_character_ratio_exceeded")
                reasons.extend(name for name, count in bad_types.items() if count)
            if table_error:
                reasons.append(table_error)
                if status != "blank":
                    status = "needs_advanced_parse"

            reasons = list(dict.fromkeys(reasons))
            if status == "needs_ocr":
                image_status = "ocr_required"
            elif image_count or image_blocks:
                image_status = "metadata_only_review_image_on_risk_page"
            else:
                image_status = "none"
            if suspect_formula_chars and status == "needs_advanced_parse":
                formula_status = "advanced_parse_required"
            elif formula_count:
                formula_status = "native_text_unverified"
            else:
                formula_status = "none_detected"
            if table_count and len(table_blocks) == table_count:
                table_status = "extracted"
            elif table_count:
                table_status = "advanced_parse_required"
            elif table_error:
                table_status = "detection_failed"
            else:
                table_status = "none_detected"

            report = {
                "page_number": page_number,
                **quality,
                "image_count": image_count,
                "image_block_count": len(image_blocks),
                "image_coverage_ratio": round(image_coverage, 6),
                "image_status": image_status,
                "table_count": table_count,
                "extracted_table_count": len(table_blocks),
                "table_status": table_status,
                "formula_candidate_count": formula_count,
                "suspect_formula_char_count": suspect_formula_chars,
                "formula_status": formula_status,
                "status": status,
                "reasons": reasons,
                "review_image": None,
            }
            pages.append(PageProbe(report, text_blocks, table_blocks, image_blocks))

    return PDFProbe(source_sha256=source_sha256, pages=pages)


def _split_oversized_block(
    text: str, target_chars: int, max_chars: int
) -> list[str]:
    if len(text) <= max_chars:
        return [text]

    parts = []
    remaining = text
    sentence_boundary = re.compile(r"[。！？!?；;]+|\.(?=\s)|\n{2,}")
    secondary_boundary = re.compile(r"[，,、：:]|\s+")
    while len(remaining) > max_chars:
        window = remaining[: max_chars + 1]
        boundaries = [match.end() for match in sentence_boundary.finditer(window)]
        boundaries = [position for position in boundaries if position <= max_chars]
        near_target = [
            position for position in boundaries if target_chars // 2 <= position <= target_chars
        ]
        if near_target:
            cut = near_target[-1]
        elif boundaries and boundaries[-1] >= target_chars // 2:
            cut = boundaries[-1]
        else:
            fallback = [
                match.end()
                for match in secondary_boundary.finditer(window)
                if target_chars // 2 <= match.end() <= max_chars
            ]
            cut = fallback[-1] if fallback else max_chars
        parts.append(remaining[:cut].strip())
        remaining = remaining[cut:].lstrip()
    if remaining:
        parts.append(remaining)
    return [part for part in parts if part]


def semantic_chunks(
    blocks: Iterable[str], target_chars: int = 800, max_chars: int = 1200
) -> list[str]:
    if not 0 < target_chars <= max_chars:
        raise ValueError("chunk sizes must satisfy 0 < target <= maximum")
    chunks = []
    current = ""
    for raw_block in blocks:
        block = _clean_block_text(raw_block)
        if not block:
            continue
        for segment in _split_oversized_block(block, target_chars, max_chars):
            candidate = f"{current}\n\n{segment}" if current else segment
            if current and (len(current) >= target_chars or len(candidate) > max_chars):
                chunks.append(current)
                current = segment
            else:
                current = candidate
    if current:
        chunks.append(current)
    return chunks


def _validate_document_id(document_id: str) -> None:
    if not document_id or document_id in {".", ".."} or not re.fullmatch(
        r"[A-Za-z0-9._-]+", document_id
    ):
        raise ValueError("document_id must contain only letters, digits, '.', '_' or '-'")


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    temporary.replace(path)


def _write_jsonl(path: Path, records: Iterable[dict[str, Any]]) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8") as output:
        for record in records:
            output.write(json.dumps(record, ensure_ascii=False) + "\n")
    temporary.replace(path)


def _render_review_images(
    pdf_path: Path, probe: PDFProbe, review_dir: Path, dpi: int
) -> None:
    review_dir.mkdir(parents=True, exist_ok=True)
    for old_review in review_dir.glob("page-*.png"):
        old_review.unlink()
    page_numbers = [
        page.report["page_number"]
        for page in probe.pages
        if page.report["status"] != "ready_text"
    ]
    if not page_numbers:
        return
    with fitz.open(pdf_path) as document:
        for page_number in page_numbers:
            relative_path = Path("review") / f"page-{page_number:04d}.png"
            pixmap = document[page_number - 1].get_pixmap(dpi=dpi, alpha=False)
            pixmap.save(review_dir.parent / relative_path)
            pixmap = None
            probe.pages[page_number - 1].report["review_image"] = str(relative_path)


def parse_pdf(
    pdf_path: str | Path,
    document_id: str,
    storage_dir: str | Path = DEFAULT_STORAGE_DIR,
    space_id: str = "",
    config: IngestionConfig | None = None,
) -> ParseResult:
    config = config or IngestionConfig()
    _validate_document_id(document_id)
    path = Path(pdf_path).resolve()
    output_dir = (Path(storage_dir).resolve() / "parsed" / document_id).resolve()
    storage_root = Path(storage_dir).resolve()
    if storage_root not in output_dir.parents:
        raise ValueError("Parsed output must remain inside storage_dir")
    output_dir.mkdir(parents=True, exist_ok=True)

    probe = probe_pdf(path, config)
    _render_review_images(path, probe, output_dir / "review", config.review_dpi)
    block_records: list[dict[str, Any]] = []
    chunks: list[dict[str, Any]] = []

    for page in probe.pages:
        page_number = page.report["page_number"]
        page_status = page.report["status"]
        page_sources = []
        for kind_blocks in (page.text_blocks, page.table_blocks, page.image_blocks):
            for index, block in enumerate(kind_blocks, start=1):
                kind = block["kind"]
                record = {
                    "block_id": f"p{page_number:04d}-{kind}-{index:04d}",
                    "document_id": document_id,
                    "page_number": page_number,
                    **block,
                }
                if kind == "image":
                    record["status"] = (
                        "review_image_only"
                        if page_status != "ready_text"
                        else "metadata_only"
                    )
                else:
                    record["status"] = (
                        "eligible" if page_status == "ready_text" else f"excluded_{page_status}"
                    )
                    if page_status == "ready_text" and block.get("text"):
                        page_sources.append(block["text"])
                block_records.append(record)

        if page_status != "ready_text":
            continue
        for chunk_index, text in enumerate(
            semantic_chunks(
                page_sources,
                target_chars=config.target_chunk_chars,
                max_chars=config.max_chunk_chars,
            ),
            start=1,
        ):
            chunk_key = f"{document_id}:{page_number}:{chunk_index}:{probe.source_sha256}:{text}"
            chunks.append(
                {
                    "space_id": space_id,
                    "document_id": document_id,
                    "chunk_id": str(uuid5(NAMESPACE_URL, chunk_key)),
                    "page_start": page_number,
                    "page_end": page_number,
                    "text": text,
                    "source_sha256": probe.source_sha256,
                    "parser": PARSER_NAME,
                    "parser_version": PARSER_VERSION,
                }
            )

    status_counts = Counter(page.report["status"] for page in probe.pages)
    status_counts = {status: status_counts.get(status, 0) for status in PAGE_STATUSES}
    risk_pages = [
        page.report["page_number"]
        for page in probe.pages
        if page.report["status"] in {"needs_ocr", "needs_advanced_parse"}
    ]
    warnings = [
        "本地管线只准入 ready_text 页；公式候选和表格检测是启发式的，不能保证识别所有复杂版面。"
    ]
    if risk_pages:
        warnings.append(f"{len(risk_pages)} 个风险页已隔离并渲染待复核页图像，未生成文本 chunks。")
    if not chunks:
        warnings.append("没有符合质量闸门的文本 chunks；需要 OCR、高级解析或人工复核。")

    manifest = {
        "schema_version": 1,
        "document_id": document_id,
        "space_id": space_id,
        "source_filename": path.name,
        "source_sha256": probe.source_sha256,
        "parser_name": PARSER_NAME,
        "parser_version": PARSER_VERSION,
        "reading_order": "pdf_native_blocks_sort_false",
        "generated_at": datetime.now(UTC).isoformat(),
        "quality_config": asdict(config),
        "page_count": len(probe.pages),
        "status_counts": status_counts,
        "risk_pages": risk_pages,
        "chunk_count": len(chunks),
        "pages": [page.report for page in probe.pages],
        "asset_summary": {
            "images": {
                "count": sum(page.report["image_count"] for page in probe.pages),
                "status": "metadata_recorded; risk pages rendered for review; not embedded as text",
            },
            "tables": {
                "count": sum(page.report["table_count"] for page in probe.pages),
                "extracted_count": sum(
                    page.report["extracted_table_count"] for page in probe.pages
                ),
                "status": (
                    "reliable tables stored as table blocks; "
                    "unreliable tables require advanced parsing"
                ),
            },
            "formulas": {
                "candidate_count": sum(
                    page.report["formula_candidate_count"] for page in probe.pages
                ),
                "suspect_bad_char_count": sum(
                    page.report["suspect_formula_char_count"] for page in probe.pages
                ),
                "status": (
                    "heuristic candidates only; "
                    "garbled formula pages require advanced parsing"
                ),
            },
        },
        "warnings": warnings,
    }
    manifest_path = output_dir / "manifest.json"
    blocks_path = output_dir / "blocks.jsonl"
    chunks_path = output_dir / "chunks.jsonl"
    _write_json(manifest_path, manifest)
    _write_jsonl(blocks_path, block_records)
    _write_jsonl(chunks_path, chunks)
    return ParseResult(
        manifest=manifest,
        chunks=chunks,
        output_dir=output_dir,
        manifest_path=manifest_path,
        blocks_path=blocks_path,
        chunks_path=chunks_path,
    )


def _apply_advanced_parse(
    parsed: ParseResult,
    pdf_path: Path,
    advanced_parser: AdvancedParser | None,
    config: IngestionConfig,
    should_cancel: Callable[[], bool] | None = None,
) -> dict[str, Any]:
    """把风险页交给高级解析器，成功的页面才补产出 chunks。"""
    manifest = parsed.manifest
    risk_pages = list(manifest.get("risk_pages", []))
    summary: dict[str, Any] = {
        "status": "skipped",
        "parsed_pages": [],
        "failed_pages": [],
        "chunk_count": 0,
        "reason": None,
    }
    if advanced_parser is None:
        summary["reason"] = "advanced_parser_not_configured"
        manifest["advanced_parse"] = summary
        return summary
    if not risk_pages:
        summary["reason"] = "no_risk_pages"
        manifest["advanced_parse"] = summary
        return summary

    try:
        if should_cancel is None:
            results = advanced_parser.parse_pages(Path(pdf_path), risk_pages)
        else:
            results = advanced_parser.parse_pages(
                Path(pdf_path), risk_pages, should_cancel=should_cancel
            )
    except Exception as error:  # 外部解析失败不能影响已完成的本地解析结果
        summary["status"] = "failed"
        summary["error"] = f"{type(error).__name__}: {error}"[:300]
        manifest.setdefault("warnings", []).append(
            f"视觉解析调用失败：{summary['error']}"
        )
        manifest["advanced_parse"] = summary
        return summary

    records: list[dict[str, Any]] = []
    new_chunks: list[dict[str, Any]] = []
    for page_number, result in sorted(results.items()):
        records.append({"page_number": page_number, **result})
        text = str(result.get("text") or "").strip()
        if result.get("status") != "parsed" or not text:
            summary["failed_pages"].append(page_number)
            continue
        summary["parsed_pages"].append(page_number)
        for index, piece in enumerate(
            semantic_chunks(
                [text],
                target_chars=config.target_chunk_chars,
                max_chars=config.max_chunk_chars,
            ),
            start=1,
        ):
            chunk_key = (
                f"{manifest['document_id']}:{page_number}:vision{index}:"
                f"{manifest['source_sha256']}:{piece}"
            )
            new_chunks.append(
                {
                    "space_id": manifest["space_id"],
                    "document_id": manifest["document_id"],
                    "chunk_id": str(uuid5(NAMESPACE_URL, chunk_key)),
                    "page_start": page_number,
                    "page_end": page_number,
                    "text": piece,
                    "source_sha256": manifest["source_sha256"],
                    "parser": VISION_PARSER_NAME,
                    "parser_version": str(result.get("model") or "vision"),
                }
            )

    summary["status"] = "completed" if summary["parsed_pages"] else "failed"
    summary["chunk_count"] = len(new_chunks)
    parsed_pages = set(summary["parsed_pages"])
    manifest["risk_pages"] = [
        page_number for page_number in risk_pages if page_number not in parsed_pages
    ]
    if summary["parsed_pages"]:
        manifest["warnings"] = [
            warning
            for warning in manifest.get("warnings", [])
            if not warning.startswith(f"{len(risk_pages)} 个风险页已隔离")
        ]
        if manifest["risk_pages"]:
            unresolved_count = len(manifest["risk_pages"])
            manifest["warnings"].append(
                f"{unresolved_count} 个风险页仍隔离并渲染待复核页图像，"
                "未生成文本 chunks。"
            )
        else:
            manifest["warnings"].append(
                f"{len(summary['parsed_pages'])} 个风险页已由视觉解析补充入库。"
            )
    if new_chunks:
        parsed.chunks.extend(new_chunks)
        _write_jsonl(parsed.chunks_path, parsed.chunks)
    _write_jsonl(parsed.output_dir / "advanced.jsonl", records)
    manifest["chunk_count"] = len(parsed.chunks)
    manifest["advanced_parse"] = summary
    if summary["failed_pages"]:
        manifest.setdefault("warnings", []).append(
            f"{len(summary['failed_pages'])} 个风险页视觉解析未产出文本。"
        )
    _write_json(parsed.manifest_path, manifest)
    return summary


def ingest_document(
    pdf_path: str | Path,
    space_id: str,
    document_id: str,
    *,
    storage_dir: str | Path = DEFAULT_STORAGE_DIR,
    qdrant_path: str | Path | None = None,
    models_dir: str | Path | None = None,
    config: IngestionConfig | None = None,
    probe_only: bool = False,
    vector_store: Any = None,
    embedding_service: Any = None,
    advanced_parser: AdvancedParser | None = None,
    is_cancelled: Callable[[], bool] | None = None,
) -> dict[str, Any]:
    def raise_if_cancelled() -> None:
        if is_cancelled is not None and is_cancelled():
            raise IngestionCancelled()

    config = config or IngestionConfig()
    raise_if_cancelled()
    parsed = parse_pdf(pdf_path, document_id, storage_dir, space_id, config)
    raise_if_cancelled()
    advanced = _apply_advanced_parse(
        parsed, Path(pdf_path), advanced_parser, config, is_cancelled
    )
    raise_if_cancelled()
    resolved_pages = set(advanced.get("parsed_pages", []))
    unresolved_pages = [
        page for page in parsed.manifest["risk_pages"] if page not in resolved_pages
    ]
    if not parsed.chunks:
        overall_status = "needs_review"
    elif unresolved_pages:
        overall_status = "partial_ready"
    else:
        overall_status = "ready"

    vector_count = 0
    embedding_result: dict[str, Any] = {
        "status": "skipped_probe_only" if probe_only else "pending",
        "model": "BAAI/bge-small-zh-v1.5",
        "dimensions": 512,
    }
    if not probe_only and parsed.chunks:
        from app.embedding import FastEmbedVectorService
        from app.vector_store import VectorStore

        owns_vector_store = vector_store is None
        store = vector_store or VectorStore(
            Path(qdrant_path) if qdrant_path else Path(storage_dir) / "qdrant", 512
        )
        try:
            service = embedding_service or FastEmbedVectorService(
                store, Path(models_dir) if models_dir else DEFAULT_MODELS_DIR
            )
            raise_if_cancelled()
            vector_count = service.embed_and_upsert(
                document_id=document_id,
                space_id=space_id,
                source_sha256=parsed.manifest["source_sha256"],
                chunks=parsed.chunks,
            )
            raise_if_cancelled()
            embedding_result["status"] = "upserted"
            embedding_result["vector_count"] = vector_count
        finally:
            if owns_vector_store:
                store.close()
    elif not probe_only:
        embedding_result["status"] = "skipped_no_eligible_chunks"
        embedding_result["vector_count"] = 0

    parsed.manifest["overall_status"] = overall_status
    parsed.manifest["vector_ingestion"] = embedding_result
    _write_json(parsed.manifest_path, parsed.manifest)
    return {
        "document_id": document_id,
        "space_id": space_id,
        "source_sha256": parsed.manifest["source_sha256"],
        "status": overall_status,
        "page_count": parsed.manifest["page_count"],
        "status_counts": parsed.manifest["status_counts"],
        "risk_pages": parsed.manifest["risk_pages"],
        "chunk_count": len(parsed.chunks),
        "vector_count": vector_count,
        "embedding": embedding_result,
        "advanced_parse": parsed.manifest.get("advanced_parse"),
        "manifest_path": str(parsed.manifest_path),
        "blocks_path": str(parsed.blocks_path),
        "chunks_path": str(parsed.chunks_path),
        "review_dir": str(parsed.output_dir / "review"),
        "warnings": parsed.manifest["warnings"],
    }


def build_argument_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Local PDF quality probe and ingestion")
    parser.add_argument("pdf", type=Path)
    parser.add_argument("space_id")
    parser.add_argument("document_id")
    parser.add_argument("--storage-dir", type=Path, default=DEFAULT_STORAGE_DIR)
    parser.add_argument("--qdrant-path", type=Path, default=None)
    parser.add_argument("--models-dir", type=Path, default=DEFAULT_MODELS_DIR)
    parser.add_argument(
        "--probe-only",
        action="store_true",
        help="Persist quality artifacts without loading the embedding model or writing vectors",
    )
    parser.add_argument(
        "--advanced",
        action="store_true",
        help="对风险页启用视觉模型解析（需要 LLM_BASE_URL 与 LLM_API_KEY）",
    )
    return parser


def main() -> None:
    arguments = build_argument_parser().parse_args()
    advanced_parser = None
    if arguments.advanced:
        from app.config import Settings
        from app.llm.vision_parser import build_advanced_parser

        advanced_parser = build_advanced_parser(Settings())
    summary = ingest_document(
        pdf_path=arguments.pdf,
        space_id=arguments.space_id,
        document_id=arguments.document_id,
        storage_dir=arguments.storage_dir,
        qdrant_path=arguments.qdrant_path,
        models_dir=arguments.models_dir,
        probe_only=arguments.probe_only,
        advanced_parser=advanced_parser,
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
