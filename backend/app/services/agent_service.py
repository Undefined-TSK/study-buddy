"""空间智能体问答：向量检索资料片段，再由模型生成带页码出处的单轮回答。

检索复用 `llm/tools.py` 的 `search_material`，空间由服务端注入；
模型返回的每条引用都必须在检索到的片段中按页码与原文核对，核对不过的丢弃并提示。
"""

from __future__ import annotations

import re
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.errors import LlmNotConfigured, LlmRequestFailed, SpaceNotFound
from app.llm.client import LlmClient
from app.llm.tools import build_space_tools
from app.models import Document
from app.repositories.spaces import SpaceRepository
from app.schemas import AgentAskRequest, AgentAskResponse, AgentCitation

RETRIEVAL_LIMIT = 6
MAX_ANSWER_CHARS = 4000
MAX_EXCERPT_CHARS = 300

AGENT_ANSWER_SCHEMA = {
    "type": "object",
    "properties": {
        "answer": {"type": "string"},
        "citations": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "page": {"type": "integer"},
                    "excerpt": {"type": "string"},
                },
                "required": ["page", "excerpt"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["answer", "citations"],
    "additionalProperties": False,
}

SYSTEM_PROMPT = (
    "你是学习空间里的课程资料助教，用清楚、亲切的中文回答用户问题。"
    "只能依据给定资料片段回答，不得引入资料之外的知识，不得编造页码或原文。"
    "answer 先直接回答问题，再简要说明依据，篇幅控制在 400 字以内。"
    "citations 至少给出 1 条可核对出处（资料确实无法回答时可空）；"
    "每条 citation 的 page 必须来自资料片段里的页码标记，"
    "excerpt 必须是从对应片段中原样连续复制的一段文字（最多 120 字，不要改写，"
    "不要省略中间内容或跨段拼接）。"
    "若资料不足以回答，就在 answer 中明确说资料未提及，citations 返回空数组。"
)


def _normalize_space(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


class AgentService:
    def __init__(
        self,
        session: Session,
        settings: Settings,
        vector_store,
        embedding_service=None,
        llm_client: LlmClient | None = None,
    ) -> None:
        self.session = session
        self.settings = settings
        self.vector_store = vector_store
        self.embedding_service = embedding_service
        self.llm_client = llm_client

    def ask(self, space_id: str, payload: AgentAskRequest) -> AgentAskResponse:
        if SpaceRepository(self.session).get(space_id) is None:
            raise SpaceNotFound()

        registry = build_space_tools(
            session=self.session,
            vector_store=self.vector_store,
            space_id=space_id,
            embedding_service=self.embedding_service,
            limit_default=RETRIEVAL_LIMIT,
        )
        result = registry.call(
            "search_material", {"query": payload.message, "limit": RETRIEVAL_LIMIT}
        )
        hits = result.get("hits", [])
        if not hits:
            return AgentAskResponse(
                answer="当前空间还没有可检索的资料片段，请先上传 PDF 并等待解析入库后再提问。",
                citations=[],
                warnings=["未检索到资料片段，未调用大模型。"],
            )

        client = self.llm_client or LlmClient.maybe_from_settings(self.settings)
        if client is None:
            raise LlmNotConfigured()

        document_names = self._document_names(space_id, hits)
        material = "\n\n".join(
            self._format_hit(hit, document_names) for hit in hits
        )
        response = client.complete_json(
            system=SYSTEM_PROMPT,
            user=f"问题：{payload.message}\n\n资料片段：\n{material}",
            schema=AGENT_ANSWER_SCHEMA,
            schema_name="agent_answer",
        )
        answer = str(response.get("answer", "")).strip()
        if not answer:
            raise LlmRequestFailed("模型未返回回答内容。")

        citations, dropped_count = self._verified_citations(
            response.get("citations", []), hits, document_names
        )
        warnings: list[str] = []
        if dropped_count:
            warnings.append(f"已过滤 {dropped_count} 条无法在检索片段中核对的引用。")
        if not citations:
            warnings.append("本次回答未给出可核对的页码出处，请对照资料原文核实。")
        return AgentAskResponse(
            answer=answer[:MAX_ANSWER_CHARS],
            citations=citations,
            warnings=warnings,
        )

    def _document_names(
        self, space_id: str, hits: list[dict[str, Any]]
    ) -> dict[str, str]:
        document_ids = {
            str(hit["document_id"])
            for hit in hits
            if hit.get("document_id")
        }
        if not document_ids:
            return {}
        rows = self.session.execute(
            select(Document.id, Document.name).where(
                Document.space_id == space_id,
                Document.id.in_(document_ids),
            )
        ).all()
        return {str(row[0]): str(row[1]) for row in rows}

    @staticmethod
    def _format_hit(hit: dict[str, Any], document_names: dict[str, str]) -> str:
        document_id = str(hit.get("document_id") or "")
        name = document_names.get(document_id) or "未命名资料"
        return f"[资料：{name} | 第 {hit.get('page')} 页]\n{hit.get('text', '')}"

    @staticmethod
    def _verified_citations(
        raw_citations: Any,
        hits: list[dict[str, Any]],
        document_names: dict[str, str],
    ) -> tuple[list[AgentCitation], int]:
        if not isinstance(raw_citations, list):
            return [], 1
        citations: list[AgentCitation] = []
        dropped_count = 0
        seen: set[tuple[str | None, int, str]] = set()
        for item in raw_citations:
            if not isinstance(item, dict):
                dropped_count += 1
                continue
            try:
                page = int(item.get("page", 0) or 0)
            except (TypeError, ValueError):
                dropped_count += 1
                continue
            excerpt = str(item.get("excerpt", "")).strip()
            normalized = _normalize_space(excerpt)
            if not page or len(normalized) < 4:
                dropped_count += 1
                continue
            matched = next(
                (
                    hit
                    for hit in hits
                    if int(hit.get("page") or 0) == page
                    and normalized in _normalize_space(str(hit.get("text", "")))
                ),
                None,
            )
            if matched is None:
                dropped_count += 1
                continue
            document_id = matched.get("document_id")
            key = (document_id, page, normalized)
            if key in seen:
                continue
            seen.add(key)
            citations.append(
                AgentCitation(
                    document_id=document_id,
                    document_name=document_names.get(str(document_id)),
                    page=page,
                    excerpt=excerpt[:MAX_EXCERPT_CHARS],
                )
            )
            if len(citations) >= 4:
                break
        return citations, dropped_count
