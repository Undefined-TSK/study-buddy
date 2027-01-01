"""06 不抄答案的 1v1 讲题私教：先要思路，再给提示，连续卡住两次才给完整解答。

只在讲题会话内进行；前两轮回复不得包含最终答案；答对后可追加一步并进入下一考点。
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.config import Settings
from app.errors import PracticeSessionClosed, PracticeSessionNotFound, ValidationFailed
from app.models import PracticeItem, PracticeSession, Topic
from app.schemas import (
    PracticeItemResponse,
    TutoringFinishResponse,
    TutoringReplyRequest,
    TutoringSessionCreateRequest,
    TutoringTurnResponse,
)
from app.services.material_context import (
    chunks_for_pages,
    collect_space_chunks,
    page_excerpts,
)
from app.services.practice_service import (
    PracticeService,
    answers_match,
    build_mastery_response,
    normalize_text,
    recompute_mastery,
    record_error,
    utc_now,
)

STUCK_PHRASES = {
    "不知道",
    "不会",
    "没思路",
    "不懂",
    "跳过",
    "放弃",
    "想不出",
    "help",
    "?",
    "？",
    "…",
}
REVEAL_THRESHOLD = 2
SOLVE_OVERLAP = 0.45


def answer_overlap(expected: str, reply: str) -> float:
    standard = normalize_text(expected)
    actual = normalize_text(reply)
    if not standard or not actual:
        return 0.0
    if standard in actual:
        return 1.0
    if len(standard) <= 2:
        return 1.0 if standard == actual else 0.0
    grams = {standard[index : index + 2] for index in range(len(standard) - 1)}
    hit = sum(1 for gram in grams if gram in actual)
    return hit / len(grams)


def hide_answer(message: str, expected: str) -> str:
    if expected and expected in message:
        return message.replace(expected, "（答案已隐藏）")
    return message


class TutoringService:
    def __init__(self, session: Session, settings: Settings) -> None:
        self.session = session
        self.settings = settings

    def start(
        self, space_id: str, payload: TutoringSessionCreateRequest
    ) -> TutoringTurnResponse:
        practice = PracticeService(self.session)
        practice.require_space(space_id)
        topic = practice.require_topic(space_id, payload.topic_id)
        practice.require_task(space_id, payload.source_task_id)
        excerpts = self._excerpts(space_id, topic)
        expected = (topic.evidence or "").strip() or (
            excerpts[0]["excerpt"] if excerpts else ""
        )
        if not expected:
            raise ValidationFailed(
                "该考点缺少资料摘录，暂不能开始讲题；请先完成资料解析并重新分析考点。"
            )
        now = utc_now()
        tutoring_session = PracticeSession(
            space_id=space_id,
            kind="explain",
            topic_id=topic.id,
            source_task_id=payload.source_task_id,
            status="active",
            state={},
        )
        self.session.add(tutoring_session)
        self.session.flush()
        item = PracticeItem(
            space_id=space_id,
            session_id=tutoring_session.id,
            topic_id=topic.id,
            prompt=f"请结合资料，用自己的话说说「{topic.title}」的核心内容或解题思路。",
            expected_answer=expected,
            grading="self",
        )
        self.session.add(item)
        self.session.flush()
        tutoring_session.state = {
            "kind": "tutoring",
            "item_id": item.id,
            "topic_id": topic.id,
            "turn": 0,
            "stuck": 0,
            "solved": False,
            "revealed": False,
            "last_reply": None,
            "started_at": now.isoformat(),
        }
        self.session.commit()
        message = (
            f"我们先不急着看答案。请先用自己的话说说你对「{topic.title}」的理解或解题思路，"
            "想到多少说多少。"
        )
        return TutoringTurnResponse(
            session_id=tutoring_session.id,
            turn=0,
            message=hide_answer(message, expected),
            solved=False,
            revealed_answer=False,
            can_advance=False,
        )

    def reply(
        self, space_id: str, session_id: str, payload: TutoringReplyRequest
    ) -> TutoringTurnResponse:
        tutoring_session = self._require_session(space_id, session_id)
        if tutoring_session.status != "active":
            raise PracticeSessionClosed()
        state = dict(tutoring_session.state or {})
        item = self.session.get(PracticeItem, state.get("item_id"))
        topic = self.session.get(Topic, state.get("topic_id"))
        if item is None or topic is None:
            raise PracticeSessionNotFound()
        expected = item.expected_answer or topic.evidence or ""
        excerpts = self._excerpts(space_id, topic)
        text = payload.message.strip()

        state["turn"] = int(state.get("turn", 0)) + 1
        state["last_reply"] = text
        revealed = bool(state.get("revealed"))
        solved = bool(state.get("solved"))

        if solved:
            message = "你已经答对了，可以结束本次讲题并进入下一个考点。"
        else:
            overlap = answer_overlap(expected, text)
            stuck = normalize_text(text) in STUCK_PHRASES or overlap < 0.1
            correct = answers_match(expected, text) or overlap >= SOLVE_OVERLAP
            if correct:
                state["solved"] = True
                state["stuck"] = 0
                item.is_correct = True
                message = (
                    f"思路对了！再往前走一步：把「{topic.title}」用到一道具体题目或例子里，"
                    "说明每一步为什么这样做。"
                )
            elif stuck:
                state["stuck"] = int(state.get("stuck", 0)) + 1
                if int(state["stuck"]) >= REVEAL_THRESHOLD and int(state["turn"]) >= 2:
                    state["revealed"] = True
                    revealed = True
                    message = f"已经连续两次卡住了，我们直接看完整解答：{expected}"
                else:
                    message = self._hint(topic, excerpts, expected)
            else:
                state["stuck"] = 0
                message = self._partial_hint(topic, excerpts, expected)
        if not revealed:
            message = hide_answer(message, expected)
        item.user_answer = text
        tutoring_session.state = state
        self.session.commit()
        return TutoringTurnResponse(
            session_id=tutoring_session.id,
            turn=int(state["turn"]),
            message=message,
            solved=bool(state.get("solved")),
            revealed_answer=bool(state.get("revealed")),
            can_advance=bool(state.get("solved")),
        )

    def finish(
        self, space_id: str, session_id: str
    ) -> TutoringFinishResponse:
        tutoring_session = self._require_session(space_id, session_id)
        state = dict(tutoring_session.state or {})
        item = self.session.get(PracticeItem, state.get("item_id"))
        topic_id = state.get("topic_id")
        now = utc_now()
        if tutoring_session.status == "finished":
            mastery = (
                build_mastery_response(self.session, space_id, topic_id)
                if topic_id
                else None
            )
            return TutoringFinishResponse(
                session_id=tutoring_session.id,
                status="finished",
                finished_at=tutoring_session.finished_at or now,
                finalized_item=(
                    PracticeItemResponse.model_validate(item) if item else None
                ),
                mastery=mastery,
            )
        try:
            if item is not None:
                if state.get("last_reply"):
                    item.user_answer = state["last_reply"]
                if state.get("solved"):
                    item.is_correct = True
                    item.error_type = None
                elif int(state.get("turn", 0)) > 0 or state.get("revealed"):
                    item.is_correct = False
                    item.error_type = "concept"
                if item.is_correct is False:
                    record_error(
                        self.session,
                        space_id=space_id,
                        topic_id=topic_id,
                        item=item,
                        error_type="concept",
                        now=now,
                    )
            tutoring_session.status = "finished"
            tutoring_session.finished_at = now
            mastery = None
            if topic_id and item is not None and item.is_correct is not None:
                recompute_mastery(self.session, space_id, topic_id, now)
                self.session.flush()
                mastery = build_mastery_response(self.session, space_id, topic_id)
            self.session.commit()
        except Exception:
            self.session.rollback()
            raise
        if item is not None:
            self.session.refresh(item)
        return TutoringFinishResponse(
            session_id=tutoring_session.id,
            status="finished",
            finished_at=tutoring_session.finished_at,
            finalized_item=(
                PracticeItemResponse.model_validate(item) if item else None
            ),
            mastery=mastery,
        )

    def _excerpts(self, space_id: str, topic: Topic) -> list[dict[str, Any]]:
        chunks = collect_space_chunks(self.settings.storage_dir, space_id)
        return page_excerpts(chunks_for_pages(chunks, list(topic.page_refs)))

    def _hint(
        self, topic: Topic, excerpts: list[dict[str, Any]], expected: str
    ) -> str:
        if excerpts:
            excerpt = excerpts[0]
            text = excerpt["excerpt"]
            if expected and expected in text:
                text = text.replace(expected, "____")
            return (
                f"提示：回到第 {excerpt['page']} 页，注意原文「{text[:80]}」。"
                "再试着说完整一点。"
            )
        return f"提示：先在资料里找到「{topic.title}」所在页，再提炼关键句。"

    def _partial_hint(
        self, topic: Topic, excerpts: list[dict[str, Any]], expected: str
    ) -> str:
        page = excerpts[0]["page"] if excerpts else (topic.page_refs[0] if topic.page_refs else "?")
        head = expected[: max(3, len(expected) // 3)] if expected else topic.title
        if expected and len(head) >= len(expected):
            head = "____"
        return f"方向沾边了。提示：第 {page} 页的关键词从「{head}……」开始，再试着补充完整。"

    def _require_session(self, space_id: str, session_id: str) -> PracticeSession:
        PracticeService(self.session).require_space(space_id)
        tutoring_session = self.session.get(PracticeSession, session_id)
        state = tutoring_session.state if tutoring_session else None
        if (
            tutoring_session is None
            or tutoring_session.space_id != space_id
            or tutoring_session.kind != "explain"
            or not isinstance(state, dict)
            or state.get("kind") != "tutoring"
        ):
            raise PracticeSessionNotFound()
        return tutoring_session
