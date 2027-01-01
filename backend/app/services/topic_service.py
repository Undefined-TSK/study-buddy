"""考点归纳：从已入库资料中提炼可复习单元。

两条通道：
1. 本地启发式（默认，零成本）：识别章节号、编号标题、定理/定义/公式等结构行；
2. 大模型结构化输出（配置 LLM_BASE_URL 后）：对抽样 chunks 归纳，输出受 JSON Schema 约束。

两条通道都只输出「考点候选」并保留页码出处，不做押题。
"""

# 类体里定义了 list() 方法，会遮蔽内置 list；注解必须延迟求值，否则 Python 3.12 建类即报错
from __future__ import annotations

import json
import re
from collections import defaultdict
from typing import Any
from uuid import uuid4

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import Settings
from app.errors import SpaceNotFound
from app.llm.client import LlmClient
from app.models import Topic
from app.repositories.spaces import SpaceRepository
from app.schemas import (
    Page,
    PaginationQuery,
    TopicAnalyzeResponse,
    TopicResponse,
)
from app.services.storage import parsed_root

HEADING_PATTERNS = (
    re.compile(r"^第[一二三四五六七八九十百零\d]+[章节讲部分单元]\s*"),
    re.compile(r"^\d+(?:\.\d+){1,3}[\s、.．]+"),
    re.compile(r"^[一二三四五六七八九十]+[、.．]\s*"),
)
# 教材编号标签行（「性质 1.1 …」「定义 2.3 …」）：标签与编号共同构成考点标识，
# 整行保留。旧实现按「标签 + 单个数字 + 一个分隔符」剥离，遇到「1.1」只吃掉前一个 1，
# 标题里会残留「1 定积分的值…」这种残缺编号。
KEYWORD_LINE = re.compile(r"^(?:考点|重点|难点|定义|定理|性质|推论|公式|结论|例题)")
MAX_SAMPLE_CHARS = 12000
MAX_LOCAL_TOPICS = 60

TOPIC_SCHEMA = {
    "type": "object",
    "properties": {
        "topics": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "chapter": {"type": "string"},
                    "weight": {"type": "integer"},
                    "page_refs": {"type": "array", "items": {"type": "integer"}},
                    "evidence": {"type": "string"},
                },
                "required": ["title", "chapter", "weight", "page_refs", "evidence"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["topics"],
    "additionalProperties": False,
}

SYSTEM_PROMPT = (
    "你是课程资料的考点归纳器。只依据给定原文片段归纳，不得引入外部知识，不得编造页码。"
    "考点是可复习的知识单元（如「定积分的换元法」），不是押题，也不是题目。"
    "weight 取 1-100，表示该考点在给定资料中的篇幅与强调程度，不是考试概率。"
    "evidence 必须是原文中的一句或一行，长度不超过 60 字。"
)


class TopicService:
    def __init__(self, session: Session, settings: Settings) -> None:
        self.session = session
        self.settings = settings
        self.spaces = SpaceRepository(session)

    def list(self, space_id: str, pagination: PaginationQuery) -> Page[TopicResponse]:
        self._require_space(space_id)
        total = (
            self.session.scalar(
                select(func.count()).select_from(Topic).where(Topic.space_id == space_id)
            )
            or 0
        )
        rows = self.session.scalars(
            select(Topic)
            .where(Topic.space_id == space_id)
            .order_by(Topic.weight.desc(), Topic.title)
            .limit(pagination.limit)
            .offset(pagination.offset)
        ).all()
        return Page[TopicResponse](
            items=[TopicResponse.model_validate(row) for row in rows],
            total=total,
            limit=pagination.limit,
            offset=pagination.offset,
        )

    def analyze(self, space_id: str, max_topics: int) -> TopicAnalyzeResponse:
        self._require_space(space_id)
        chunks = self._collect_chunks(space_id)
        if not chunks:
            return TopicAnalyzeResponse(
                created=0,
                updated=0,
                total=0,
                source="local",
                warnings=[
                    "该空间还没有可分析的资料片段：请先上传 PDF 并等待解析完成。"
                ],
            )

        warnings: list[str] = []
        source = "local"
        candidates = []
        client = LlmClient.maybe_from_settings(self.settings)
        if client is not None:
            try:
                candidates = self._llm_candidates(client, chunks, max_topics)
                source = "llm"
            except Exception as error:  # 模型不可用时退回本地启发式，功能不中断
                warnings.append(
                    f"大模型归纳失败，已退回本地启发式：{type(error).__name__}"
                )
        if not candidates:
            candidates = self._local_candidates(chunks)
            if source == "llm":
                warnings.append("大模型未返回可用考点，已使用本地启发式结果。")

        candidates = candidates[:max_topics]
        created, updated = self._upsert(space_id, candidates, source)
        total = len(
            self.session.scalars(
                select(Topic.id).where(Topic.space_id == space_id)
            ).all()
        )
        if not candidates:
            warnings.append("未识别出结构化考点，可能是资料以公式或图片为主。")
        return TopicAnalyzeResponse(
            created=created,
            updated=updated,
            total=total,
            source=source,
            warnings=warnings,
        )

    def _collect_chunks(self, space_id: str) -> list[dict[str, Any]]:
        records: list[dict[str, Any]] = []
        root = parsed_root(self.settings.storage_dir)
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
        records.sort(key=lambda item: (str(item.get("document_id")), item.get("page_start", 0)))
        return records

    def _llm_candidates(
        self, client: LlmClient, chunks: list[dict[str, Any]], max_topics: int
    ) -> list[dict[str, Any]]:
        sample: list[str] = []
        used = 0
        for chunk in chunks:
            text = str(chunk.get("text", "")).strip()
            if not text:
                continue
            piece = f"[p{chunk.get('page_start')}] {text}"
            if used + len(piece) > MAX_SAMPLE_CHARS:
                break
            sample.append(piece)
            used += len(piece)
        if not sample:
            return []
        payload = client.complete_json(
            system=SYSTEM_PROMPT,
            user=(
                f"最多归纳 {max_topics} 个考点。原文片段如下：\n\n"
                + "\n\n".join(sample)
            ),
            schema=TOPIC_SCHEMA,
            schema_name="topics",
        )
        topics = payload.get("topics", [])
        results: list[dict[str, Any]] = []
        for item in topics:
            title = str(item.get("title", "")).strip()
            if not title:
                continue
            results.append(
                {
                    "title": title[:120],
                    "chapter": str(item.get("chapter", "")).strip()[:120] or None,
                    "weight": max(1, min(int(item.get("weight", 50)), 100)),
                    "page_refs": sorted(
                        {int(page) for page in item.get("page_refs", []) if page}
                    ),
                    "evidence": str(item.get("evidence", "")).strip()[:300] or None,
                    "document_ids": [],
                }
            )
        return results

    def _local_candidates(self, chunks: list[dict[str, Any]]) -> list[dict[str, Any]]:
        buckets: dict[str, dict[str, Any]] = defaultdict(
            lambda: {"count": 0, "pages": set(), "documents": set(), "evidence": None}
        )
        for chunk in chunks:
            for raw_line in str(chunk.get("text", "")).splitlines():
                line = raw_line.strip()
                if not (3 <= len(line) <= 60):
                    continue
                title = self._heading_title(line)
                if title is None:
                    continue
                bucket = buckets[title]
                bucket["count"] += 1
                bucket["pages"].add(int(chunk.get("page_start", 0)))
                bucket["documents"].add(str(chunk.get("document_id", "")))
                if bucket["evidence"] is None:
                    bucket["evidence"] = line[:300]

        results: list[dict[str, Any]] = []
        for title, bucket in buckets.items():
            occurrences = int(bucket["count"])
            pages = sorted(page for page in bucket["pages"] if page)
            weight = min(100, 40 + occurrences * 8 + len(bucket["documents"]) * 6)
            results.append(
                {
                    "title": title,
                    "chapter": None,
                    "weight": weight,
                    "page_refs": pages[:20],
                    "evidence": bucket["evidence"],
                    "document_ids": sorted(bucket["documents"]),
                }
            )
        results.sort(key=lambda item: (-item["weight"], item["title"]))
        return results[:MAX_LOCAL_TOPICS]

    @staticmethod
    def _heading_title(line: str) -> str | None:
        for pattern in HEADING_PATTERNS:
            if pattern.match(line):
                title = pattern.sub("", line).strip(" ：:·-—")
                return title[:60] or None
        if KEYWORD_LINE.match(line):
            return " ".join(line.split())[:60] or None
        return None

    def _upsert(
        self, space_id: str, candidates: list[dict[str, Any]], source: str
    ) -> tuple[int, int]:
        created = 0
        updated = 0
        existing = {
            topic.title: topic
            for topic in self.session.scalars(
                select(Topic).where(Topic.space_id == space_id)
            ).all()
        }
        for candidate in candidates:
            page_refs = sorted({int(page) for page in candidate.get("page_refs", [])})
            document_ids = sorted({str(doc) for doc in candidate.get("document_ids", []) if doc})
            topic = existing.get(candidate["title"])
            if topic is None:
                document_ids = document_ids or self._documents_for_pages(
                    space_id, page_refs
                )
                topic = Topic(
                    id=str(uuid4()),
                    space_id=space_id,
                    title=candidate["title"],
                    chapter=candidate.get("chapter"),
                    weight=int(candidate["weight"]),
                    source=source,
                    evidence=candidate.get("evidence"),
                    page_refs=page_refs,
                    document_ids=document_ids,
                )
                self.session.add(topic)
                existing[topic.title] = topic
                created += 1
            else:
                topic.weight = int(candidate["weight"])
                topic.source = source
                if candidate.get("chapter"):
                    topic.chapter = candidate["chapter"]
                if candidate.get("evidence"):
                    topic.evidence = candidate["evidence"]
                if page_refs:
                    topic.page_refs = sorted(set(topic.page_refs) | set(page_refs))
                if document_ids:
                    topic.document_ids = sorted(
                        set(topic.document_ids) | set(document_ids)
                    )
                updated += 1
        self.session.commit()
        return created, updated

    def _documents_for_pages(self, space_id: str, page_refs: list[int]) -> list[str]:
        if not page_refs:
            return []
        documents: set[str] = set()
        for chunk in self._collect_chunks(space_id):
            if int(chunk.get("page_start", 0)) in page_refs:
                documents.add(str(chunk.get("document_id", "")))
        documents.discard("")
        return sorted(documents)

    def _require_space(self, space_id: str) -> None:
        if self.spaces.get(space_id) is None:
            raise SpaceNotFound()
