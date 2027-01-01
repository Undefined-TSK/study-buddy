"""05 用大白话讲透专业课：一次只讲一个考点，所有结论落到资料页码出处。

配置大模型时由模型在原文约束下生成分段讲解，并校验每条引用都能在对应页命中；
未配置时退回「资料原文分层整理」，并明确提示这不是通俗讲解，不编造内容。
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.config import Settings
from app.errors import LlmRequestFailed
from app.llm.client import LlmClient
from app.models import PracticeSession, Topic
from app.schemas import Citation, ExplainRequest, ExplainResponse, ExplainSection
from app.services.material_context import (
    chunks_for_pages,
    collect_space_chunks,
    page_excerpts,
)
from app.services.practice_service import PracticeService, utc_now

EXPLAIN_SCHEMA = {
    "type": "object",
    "properties": {
        "sections": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "heading": {"type": "string"},
                    "content": {"type": "string"},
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
                "required": ["heading", "content", "citations"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["sections"],
    "additionalProperties": False,
}

SYSTEM_PROMPT = (
    "你是课程资料讲解器，用大白话讲透一个考点，按「是什么 → 为什么 → 怎么用」分段。"
    "只能使用给定资料原文，不得引入外部知识，不得编造页码或原文；"
    "每段都要给出 citations，excerpt 必须是给定原文中的一句或一行。"
    "资料不足时直说不足，不要补常识。"
)


class ExplainService:
    def __init__(self, session: Session, settings: Settings) -> None:
        self.session = session
        self.settings = settings

    def explain(self, space_id: str, payload: ExplainRequest) -> ExplainResponse:
        practice = PracticeService(self.session)
        practice.require_space(space_id)
        topic = practice.require_topic(space_id, payload.topic_id)
        practice.require_task(space_id, payload.source_task_id)

        chunks = collect_space_chunks(self.settings.storage_dir, space_id)
        excerpts = page_excerpts(
            chunks_for_pages(chunks, list(topic.page_refs)), limit_per_page=2
        )
        now = utc_now()
        explain_session = PracticeSession(
            space_id=space_id,
            kind="explain",
            topic_id=topic.id,
            source_task_id=payload.source_task_id,
            status="finished",
            state={},
            finished_at=now,
        )
        self.session.add(explain_session)
        warnings: list[str] = []

        if not topic.page_refs or not excerpts:
            warnings.append(
                "该考点缺少可核对的页码出处或资料摘录，暂不能给出有依据的讲解；"
                "请先完成资料解析并重新分析考点。"
            )
            self.session.commit()
            self.session.refresh(explain_session)
            return ExplainResponse(
                session_id=explain_session.id,
                topic_id=topic.id,
                title=topic.title,
                page_refs=list(topic.page_refs),
                sections=[],
                warnings=warnings,
            )

        sections: list[ExplainSection] | None = None
        client = LlmClient.maybe_from_settings(self.settings)
        if client is not None:
            try:
                sections = self._llm_sections(client, topic, excerpts)
            except Exception as error:  # 模型不可用时退回本地整理，不中断主流程
                warnings.append(
                    f"大模型讲解失败，已退回资料原文分层整理：{type(error).__name__}"
                )
        if not sections:
            sections = self._local_sections(topic, excerpts)
            if client is None:
                warnings.append(
                    "未配置大模型：当前为资料原文分层整理，不是通俗讲解；"
                    "配置 LLM_BASE_URL 与 LLM_API_KEY 后可生成通俗讲解。"
                )
        self.session.commit()
        self.session.refresh(explain_session)
        return ExplainResponse(
            session_id=explain_session.id,
            topic_id=topic.id,
            title=topic.title,
            page_refs=list(topic.page_refs),
            sections=sections,
            warnings=warnings,
        )

    def _local_sections(
        self, topic: Topic, excerpts: list[dict[str, Any]]
    ) -> list[ExplainSection]:
        citations = [
            Citation(
                document_id=item["document_id"],
                page=int(item["page"]),
                excerpt=item["excerpt"],
            )
            for item in excerpts[:6]
        ]
        pages = "、".join(str(page) for page in sorted(set(topic.page_refs))[:8])
        evidence = (topic.evidence or excerpts[0]["excerpt"]).strip()
        context_lines = [
            f"第 {item['page']} 页：{item['excerpt']}" for item in excerpts[:5]
        ]
        return [
            ExplainSection(
                heading="资料原文",
                content=f"{evidence}（出处：第 {pages} 页）",
                citations=citations[:1] or citations,
            ),
            ExplainSection(
                heading="前后文要点",
                content="\n".join(context_lines),
                citations=citations,
            ),
            ExplainSection(
                heading="自测提示",
                content=(
                    f"合上资料，尝试用自己的话说明「{topic.title}」，"
                    f"再回到第 {pages} 页逐句核对原文。"
                ),
                citations=[],
            ),
        ]

    def _llm_sections(
        self,
        client: LlmClient,
        topic: Topic,
        excerpts: list[dict[str, Any]],
    ) -> list[ExplainSection] | None:
        material = "\n".join(
            f"[p{item['page']}] {item['excerpt']}" for item in excerpts[:8]
        )
        result = client.complete_json(
            system=SYSTEM_PROMPT,
            user=f"考点：{topic.title}\n资料原文：\n{material}",
            schema=EXPLAIN_SCHEMA,
            schema_name="explanation",
        )
        sections: list[ExplainSection] = []
        for item in result.get("sections", []):
            heading = str(item.get("heading", "")).strip()
            content = str(item.get("content", "")).strip()
            if not heading or not content:
                continue
            citations: list[Citation] = []
            for citation in item.get("citations", []):
                page = int(citation.get("page", 0))
                excerpt = str(citation.get("excerpt", "")).strip()
                matched = next(
                    (
                        known
                        for known in excerpts
                        if int(known["page"]) == page
                        and excerpt
                        and (
                            excerpt in known["excerpt"]
                            or known["excerpt"] in excerpt
                        )
                    ),
                    None,
                )
                if matched is not None:
                    citations.append(
                        Citation(
                            document_id=matched["document_id"],
                            page=page,
                            excerpt=matched["excerpt"],
                        )
                    )
            if not citations:
                continue
            sections.append(
                ExplainSection(
                    heading=heading[:60],
                    content=content[:1200],
                    citations=citations[:4],
                )
            )
        if not sections:
            raise LlmRequestFailed("模型未产出可核对出处的讲解分段。")
        return sections
