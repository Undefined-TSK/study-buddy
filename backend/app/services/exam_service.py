"""09 自制本校模拟卷：按考点权重出题，题目与出处只来自本空间已入库资料。

本地填空式出题（默认，零 Token）：从考点关联页的原文句子挖空，题干与答案都出自原文；
不生成与资料无关的题，不生成依赖图表的题，不输出考试概率。
"""

from __future__ import annotations

import re
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.errors import (
    PracticeSessionClosed,
    PracticeSessionNotFound,
    TopicNotFound,
    ValidationFailed,
)
from app.models import PracticeItem, PracticeSession, Topic
from app.schemas import (
    MockExamGenerateRequest,
    MockExamGenerateResponse,
    MockExamQuestion,
    MockExamQuestionResult,
    MockExamSubmitRequest,
    MockExamSubmitResponse,
    TopicMasteryResponse,
)
from app.services.material_context import chunks_for_pages, collect_space_chunks
from app.services.practice_service import (
    PracticeService,
    answers_match,
    build_mastery_response,
    recompute_mastery,
    record_error,
    utc_now,
)

SENTENCE_BREAK = re.compile(r"(?<=[。！？!?；;])|\n+")
BLANK = "____"


class MockExamService:
    def __init__(self, session: Session, storage_dir=None) -> None:
        self.session = session
        self.storage_dir = storage_dir

    def generate(
        self, space_id: str, payload: MockExamGenerateRequest
    ) -> MockExamGenerateResponse:
        practice = PracticeService(self.session)
        practice.require_space(space_id)
        practice.require_task(space_id, payload.source_task_id)
        warnings: list[str] = []
        topics = list(
            self.session.scalars(
                select(Topic)
                .where(Topic.space_id == space_id)
                .order_by(Topic.weight.desc(), Topic.title)
            ).all()
        )
        if not topics:
            return MockExamGenerateResponse(
                session_id=None,
                question_count=0,
                questions=[],
                warnings=["该空间还没有考点：请先上传资料并分析考点。"],
            )
        chunks = (
            collect_space_chunks(self.storage_dir, space_id)
            if self.storage_dir is not None
            else []
        )
        candidates: list[tuple[Topic, dict[str, Any]]] = []
        per_topic: list[list[tuple[str, str, str, int]]] = []
        for topic in topics:
            questions = self._topic_questions(topic, chunks)
            per_topic.append(questions)
        # 轮询分配，避免高权重考点独占整张卷
        index = 0
        while len(candidates) < payload.question_count:
            added = False
            for topic_index, topic in enumerate(topics):
                if len(candidates) >= payload.question_count:
                    break
                bucket = per_topic[topic_index]
                if index >= len(bucket):
                    continue
                prompt, expected, excerpt, page = bucket[index]
                candidates.append(
                    (
                        topic,
                        {
                            "prompt": prompt,
                            "expected": expected,
                            "excerpt": excerpt,
                            "page": page,
                        },
                    )
                )
                added = True
            if not added:
                break
            index += 1
        if not candidates:
            return MockExamGenerateResponse(
                session_id=None,
                question_count=0,
                questions=[],
                warnings=["当前空间还缺少可用于出题的原文文本，请先完成资料解析与考点分析。"],
            )

        session = PracticeSession(
            space_id=space_id,
            kind="quiz",
            topic_id=None,
            source_task_id=payload.source_task_id,
            status="active",
            state={},
        )
        self.session.add(session)
        self.session.flush()
        questions: list[MockExamQuestion] = []
        try:
            for topic, question in candidates:
                item = PracticeItem(
                    space_id=space_id,
                    session_id=session.id,
                    topic_id=topic.id,
                    prompt=question["prompt"],
                    expected_answer=question["expected"],
                    grading="auto",
                )
                self.session.add(item)
                self.session.flush()
                page_refs = sorted(set(topic.page_refs)) or [question["page"]]
                questions.append(
                    MockExamQuestion(
                        item_id=item.id,
                        topic_id=topic.id,
                        topic_title=topic.title,
                        prompt=item.prompt,
                        page_refs=page_refs,
                        source_excerpt=question["excerpt"],
                    )
                )
            self.session.commit()
        except Exception:
            self.session.rollback()
            raise
        if len(questions) < payload.question_count:
            warnings.append(
                f"资料中可出题的内容不足，实际生成 {len(questions)} 题。"
            )
        return MockExamGenerateResponse(
            session_id=session.id,
            question_count=len(questions),
            questions=questions,
            warnings=warnings,
        )

    def _topic_questions(
        self, topic: Topic, chunks: list[dict[str, Any]]
    ) -> list[tuple[str, str, str, int]]:
        if not topic.page_refs:
            return []
        results: list[tuple[str, str, str, int]] = []
        seen_prompts: set[str] = set()
        sources: list[dict[str, Any]] = []
        if topic.evidence:
            sources.append(
                {
                    "text": topic.evidence,
                    "page": topic.page_refs[0],
                    "document_id": topic.document_ids[0] if topic.document_ids else None,
                }
            )
        sources.extend(chunks_for_pages(chunks, list(topic.page_refs)))
        for source in sources:
            text = str(source.get("text", "")).strip()
            page = int(source.get("page_start", source.get("page", 0)) or 0)
            if not text or not page:
                continue
            for raw_sentence in SENTENCE_BREAK.split(text):
                sentence = raw_sentence.strip()
                if len(sentence) < 8 or len(sentence) > 200:
                    continue
                target = self._choose_target(sentence, topic)
                if not target:
                    continue
                blanked = sentence.replace(target, BLANK, 1)
                if BLANK not in blanked or blanked.strip() == BLANK:
                    continue
                prompt = f"填空：{blanked}"
                if prompt in seen_prompts:
                    continue
                seen_prompts.add(prompt)
                results.append((prompt, target, sentence[:200], page))
        return results

    def _choose_target(self, sentence: str, topic: Topic) -> str | None:
        title = topic.title.strip()
        if title and title in sentence and title != sentence:
            return title
        evidence = (topic.evidence or "").strip()
        if evidence and evidence in sentence and evidence != sentence:
            return evidence
        if evidence:
            tokens = [
                token
                for token in re.findall(r"[\u4e00-\u9fffA-Za-z0-9]{2,}", evidence)
                if token in sentence and len(token) < len(sentence)
            ]
            if tokens:
                return max(tokens, key=len)
        return None

    def submit(
        self, space_id: str, session_id: str, payload: MockExamSubmitRequest
    ) -> MockExamSubmitResponse:
        practice = PracticeService(self.session)
        practice.require_space(space_id)
        session = self.session.get(PracticeSession, session_id)
        if (
            session is None
            or session.space_id != space_id
            or session.kind != "quiz"
        ):
            raise PracticeSessionNotFound()
        if session.status != "active":
            raise PracticeSessionClosed()
        items = list(
            self.session.scalars(
                select(PracticeItem)
                .where(PracticeItem.session_id == session.id)
                .order_by(PracticeItem.created_at, PracticeItem.id)
            ).all()
        )
        if not items:
            raise ValidationFailed("本次模拟卷没有题目，无法提交。")
        item_ids = {item.id for item in items}
        answers: dict[str, str] = {}
        for answer in payload.answers:
            if answer.item_id not in item_ids:
                raise ValidationFailed("存在不属于本次模拟卷的题目。")
            answers[answer.item_id] = answer.user_answer
        topic_ids = {item.topic_id for item in items if item.topic_id}
        topics = {
            topic.id: topic
            for topic in self.session.scalars(
                select(Topic).where(Topic.id.in_(topic_ids))
            ).all()
        }
        now = utc_now()
        created_errors = 0
        results: list[MockExamQuestionResult] = []
        try:
            for item in items:
                if item.topic_id is not None:
                    topic = topics.get(item.topic_id)
                    if topic is None or topic.space_id != space_id:
                        raise TopicNotFound()
                user_answer = answers.get(item.id, "")
                is_correct = bool(user_answer.strip()) and answers_match(
                    item.expected_answer, user_answer
                )
                error_type = None
                if not is_correct:
                    error_type = (
                        "unanswered" if not user_answer.strip() else "concept"
                    )
                item.user_answer = user_answer
                item.is_correct = is_correct
                item.error_type = error_type
                self.session.flush()
                if not is_correct:
                    _, created = record_error(
                        self.session,
                        space_id=space_id,
                        topic_id=item.topic_id,
                        item=item,
                        error_type=error_type or "concept",
                        now=now,
                    )
                    created_errors += 1 if created else 0
                topic = topics.get(item.topic_id) if item.topic_id else None
                results.append(
                    MockExamQuestionResult(
                        item_id=item.id,
                        topic_id=item.topic_id,
                        topic_title=topic.title if topic else None,
                        prompt=item.prompt,
                        user_answer=user_answer,
                        expected_answer=item.expected_answer,
                        is_correct=is_correct,
                    )
                )
            session.status = "finished"
            session.finished_at = now
            mastery: list[TopicMasteryResponse] = []
            for topic_id in sorted(topic_ids):
                recompute_mastery(self.session, space_id, topic_id, now)
                self.session.flush()
                response = build_mastery_response(self.session, space_id, topic_id)
                if response is not None:
                    mastery.append(response)
            self.session.commit()
        except Exception:
            self.session.rollback()
            raise
        correct_count = sum(1 for result in results if result.is_correct)
        return MockExamSubmitResponse(
            session_id=session.id,
            status=session.status,
            total_count=len(results),
            correct_count=correct_count,
            total_score=(correct_count * 100 + len(results) // 2) // len(results),
            created_errors=created_errors,
            results=results,
            mastery=mastery,
        )
