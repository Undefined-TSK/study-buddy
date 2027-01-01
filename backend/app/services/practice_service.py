"""练习数据链核心：会话、作答批改、错题本、掌握度。

一次提交在同一事务里写 practice_items、error_records 与 topic_mastery：
任一步失败整笔回滚，不留下「有错题、没掌握度」的中间态。
"""

from __future__ import annotations

import re
import unicodedata
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.errors import (
    ErrorRecordNotFound,
    PracticeSessionClosed,
    PracticeSessionNotFound,
    SpaceNotFound,
    StudyTaskNotFound,
    TopicNotFound,
    ValidationFailed,
)
from app.models import (
    ErrorRecord,
    PracticeItem,
    PracticeSession,
    StudyTask,
    Topic,
    TopicMastery,
)
from app.repositories.spaces import SpaceRepository
from app.schemas import (
    ErrorRecordList,
    ErrorRecordResponse,
    ErrorRetryRequest,
    ErrorRetryResponse,
    MasteryList,
    PaginationQuery,
    PracticeItemResponse,
    PracticeItemSubmission,
    PracticeSessionCreateRequest,
    PracticeSessionResponse,
    PracticeSubmitRequest,
    PracticeSubmitResponse,
    TopicMasteryResponse,
)

_PUNCTUATION = re.compile(
    r"[\s\u3000，。、；：？！,.!?;:'\"“”‘’（）()\[\]【】{}<>《》·\-_—/\\]+"
)


def utc_now() -> datetime:
    return datetime.now(UTC)


def normalize_text(value: str | None) -> str:
    if not value:
        return ""
    normalized = unicodedata.normalize("NFKC", value).lower()
    return _PUNCTUATION.sub("", normalized)


def answers_match(expected: str | None, user: str | None) -> bool:
    standard = normalize_text(expected)
    actual = normalize_text(user)
    if not standard or not actual:
        return False
    if standard == actual:
        return True
    if len(standard) >= 2 and standard in actual:
        return True
    return (
        len(actual) >= 2
        and actual in standard
        and len(actual) * 2 >= len(standard)
    )


def record_error(
    session: Session,
    *,
    space_id: str,
    topic_id: str | None,
    item: PracticeItem,
    error_type: str,
    now: datetime | None = None,
) -> tuple[ErrorRecord, bool]:
    """写入或合并错题记录；返回 (记录, 是否新建)。"""
    timestamp = now or utc_now()
    if topic_id is not None:
        candidate = session.scalar(
            select(ErrorRecord).where(
                ErrorRecord.space_id == space_id,
                ErrorRecord.topic_id == topic_id,
                ErrorRecord.error_type == error_type,
            )
        )
    else:
        candidate = session.scalar(
            select(ErrorRecord).where(
                ErrorRecord.space_id == space_id,
                ErrorRecord.topic_id.is_(None),
                ErrorRecord.practice_item_id == item.id,
                ErrorRecord.error_type == error_type,
            )
        )
    if candidate is None:
        candidate = ErrorRecord(
            space_id=space_id,
            topic_id=topic_id,
            practice_item_id=item.id,
            error_type=error_type,
            first_seen_at=timestamp,
            last_seen_at=timestamp,
            occurrence_count=1,
            status="open",
        )
        session.add(candidate)
        return candidate, True
    candidate.practice_item_id = item.id
    candidate.occurrence_count += 1
    candidate.last_seen_at = timestamp
    candidate.status = "open"
    candidate.resolved_at = None
    return candidate, False


def resolve_open_error(
    session: Session,
    *,
    space_id: str,
    topic_id: str | None,
    error_type: str,
    now: datetime | None = None,
) -> bool:
    if topic_id is None:
        return False
    record = session.scalar(
        select(ErrorRecord).where(
            ErrorRecord.space_id == space_id,
            ErrorRecord.topic_id == topic_id,
            ErrorRecord.error_type == error_type,
            ErrorRecord.status == "open",
        )
    )
    if record is None:
        return False
    timestamp = now or utc_now()
    record.status = "resolved"
    record.resolved_at = timestamp
    record.last_seen_at = timestamp
    return True


def recompute_mastery(
    session: Session, space_id: str, topic_id: str, now: datetime | None = None
) -> TopicMastery:
    """掌握度 = 已判正确条目 ÷ 已判条目 × 100（四舍五入取整）。"""
    graded = list(
        session.scalars(
            select(PracticeItem.is_correct).where(
                PracticeItem.space_id == space_id,
                PracticeItem.topic_id == topic_id,
                PracticeItem.is_correct.is_not(None),
            )
        ).all()
    )
    total = len(graded)
    correct = sum(1 for value in graded if value)
    score = (correct * 100 + total // 2) // total if total else 0
    mastery = session.get(TopicMastery, (space_id, topic_id))
    timestamp = now or utc_now()
    if mastery is None:
        mastery = TopicMastery(
            space_id=space_id,
            topic_id=topic_id,
            mastery_score=score,
            practice_count=total,
            correct_count=correct,
            last_practiced_at=timestamp,
        )
        session.add(mastery)
    else:
        mastery.mastery_score = score
        mastery.practice_count = total
        mastery.correct_count = correct
        mastery.last_practiced_at = timestamp
    return mastery


def build_mastery_response(
    session: Session, space_id: str, topic_id: str
) -> TopicMasteryResponse | None:
    mastery = session.get(TopicMastery, (space_id, topic_id))
    if mastery is None:
        return None
    topic = session.get(Topic, topic_id)
    return TopicMasteryResponse(
        space_id=mastery.space_id,
        topic_id=mastery.topic_id,
        topic_title=topic.title if topic else "",
        mastery_score=mastery.mastery_score,
        practice_count=mastery.practice_count,
        correct_count=mastery.correct_count,
        last_practiced_at=mastery.last_practiced_at,
        updated_at=mastery.updated_at,
    )


def build_error_response(
    session: Session, record: ErrorRecord
) -> ErrorRecordResponse:
    topic = session.get(Topic, record.topic_id) if record.topic_id else None
    item = session.get(PracticeItem, record.practice_item_id)
    return ErrorRecordResponse(
        id=record.id,
        space_id=record.space_id,
        topic_id=record.topic_id,
        topic_title=topic.title if topic else None,
        practice_item_id=record.practice_item_id,
        prompt=item.prompt if item else None,
        error_type=record.error_type,
        first_seen_at=record.first_seen_at,
        last_seen_at=record.last_seen_at,
        occurrence_count=record.occurrence_count,
        status=record.status,
        resolved_at=record.resolved_at,
    )


class PracticeService:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.spaces = SpaceRepository(session)

    def require_space(self, space_id: str) -> None:
        if self.spaces.get(space_id) is None:
            raise SpaceNotFound()

    def require_topic(self, space_id: str, topic_id: str) -> Topic:
        topic = self.session.get(Topic, topic_id)
        if topic is None or topic.space_id != space_id:
            raise TopicNotFound()
        return topic

    def require_task(self, space_id: str, task_id: str | None) -> None:
        if task_id is None:
            return
        task = self.session.get(StudyTask, task_id)
        if task is None or task.space_id != space_id:
            raise StudyTaskNotFound()

    def create_session(
        self, space_id: str, payload: PracticeSessionCreateRequest
    ) -> PracticeSessionResponse:
        self.require_space(space_id)
        if payload.topic_id is not None:
            self.require_topic(space_id, payload.topic_id)
        self.require_task(space_id, payload.source_task_id)
        session = PracticeSession(
            space_id=space_id,
            kind=payload.kind,
            topic_id=payload.topic_id,
            source_task_id=payload.source_task_id,
            status="active",
            state={},
        )
        self.session.add(session)
        self.session.commit()
        self.session.refresh(session)
        return PracticeSessionResponse.model_validate(session)

    def submit(
        self, space_id: str, session_id: str, payload: PracticeSubmitRequest
    ) -> PracticeSubmitResponse:
        self.require_space(space_id)
        session = self.session.get(PracticeSession, session_id)
        if session is None or session.space_id != space_id:
            raise PracticeSessionNotFound()
        if session.status != "active":
            raise PracticeSessionClosed()
        if session.kind not in {"quiz", "verify"}:
            raise ValidationFailed("该会话不支持通过练习接口提交。")
        self.require_task(space_id, session.source_task_id)

        now = utc_now()
        created_errors = 0
        resolved_errors = 0
        touched_topics: set[str] = set()
        items: list[PracticeItem] = []
        try:
            for submission in payload.items:
                topic_id = submission.topic_id or session.topic_id
                if topic_id is not None:
                    self.require_topic(space_id, topic_id)
                item = self._build_item(space_id, session.id, topic_id, submission)
                self.session.add(item)
                self.session.flush()
                items.append(item)
                if topic_id:
                    touched_topics.add(topic_id)
                if item.is_correct is False:
                    _, created = record_error(
                        self.session,
                        space_id=space_id,
                        topic_id=topic_id,
                        item=item,
                        error_type=item.error_type or "concept",
                        now=now,
                    )
                    created_errors += 1 if created else 0
                elif (
                    item.is_correct is True
                    and topic_id
                    and submission.error_type
                    and resolve_open_error(
                        self.session,
                        space_id=space_id,
                        topic_id=topic_id,
                        error_type=submission.error_type,
                        now=now,
                    )
                ):
                    resolved_errors += 1
            if payload.finish:
                session.status = "finished"
                session.finished_at = now
            mastery = [
                response
                for topic_id in sorted(touched_topics)
                if (response := self._recompute(space_id, topic_id, now)) is not None
            ]
            self.session.commit()
        except Exception:
            self.session.rollback()
            raise
        return PracticeSubmitResponse(
            session_id=session.id,
            status=session.status,
            items=[PracticeItemResponse.model_validate(item) for item in items],
            created_errors=created_errors,
            resolved_errors=resolved_errors,
            mastery=mastery,
        )

    def _build_item(
        self,
        space_id: str,
        session_id: str,
        topic_id: str | None,
        submission: PracticeItemSubmission,
    ) -> PracticeItem:
        if submission.grading == "auto":
            if submission.expected_answer is None or submission.user_answer is None:
                raise ValidationFailed(
                    "自动批改需要同时提供 expected_answer 与 user_answer。"
                )
            is_correct = answers_match(
                submission.expected_answer, submission.user_answer
            )
        else:
            if submission.is_correct is None:
                raise ValidationFailed("非自动批改必须给出 is_correct。")
            is_correct = submission.is_correct
        error_type = submission.error_type
        if is_correct is False and error_type is None:
            error_type = (
                "unanswered"
                if not (submission.user_answer or "").strip()
                else "concept"
            )
        if is_correct is True:
            error_type = None
        return PracticeItem(
            space_id=space_id,
            session_id=session_id,
            topic_id=topic_id,
            prompt=submission.prompt,
            expected_answer=submission.expected_answer,
            user_answer=submission.user_answer,
            is_correct=is_correct,
            grading=submission.grading,
            error_type=error_type,
            duration_seconds=submission.duration_seconds,
        )

    def _recompute(
        self, space_id: str, topic_id: str, now: datetime
    ) -> TopicMasteryResponse | None:
        recompute_mastery(self.session, space_id, topic_id, now)
        self.session.flush()
        return build_mastery_response(self.session, space_id, topic_id)

    def list_mastery(
        self, space_id: str, pagination: PaginationQuery
    ) -> MasteryList:
        self.require_space(space_id)
        conditions = [TopicMastery.space_id == space_id]
        total = (
            self.session.scalar(
                select(func.count()).select_from(TopicMastery).where(*conditions)
            )
            or 0
        )
        rows = self.session.scalars(
            select(TopicMastery)
            .where(*conditions)
            .order_by(TopicMastery.mastery_score, TopicMastery.updated_at)
            .limit(pagination.limit)
            .offset(pagination.offset)
        ).all()
        items = [
            response
            for row in rows
            if (
                response := build_mastery_response(
                    self.session, row.space_id, row.topic_id
                )
            )
            is not None
        ]
        return MasteryList(
            items=items,
            total=total,
            limit=pagination.limit,
            offset=pagination.offset,
        )

    def list_errors(
        self,
        space_id: str,
        pagination: PaginationQuery,
        *,
        status: str | None = None,
        topic_id: str | None = None,
    ) -> ErrorRecordList:
        self.require_space(space_id)
        conditions = [ErrorRecord.space_id == space_id]
        if status is not None:
            conditions.append(ErrorRecord.status == status)
        if topic_id is not None:
            conditions.append(ErrorRecord.topic_id == topic_id)
        total = (
            self.session.scalar(
                select(func.count()).select_from(ErrorRecord).where(*conditions)
            )
            or 0
        )
        rows = self.session.scalars(
            select(ErrorRecord)
            .where(*conditions)
            .order_by(ErrorRecord.last_seen_at.desc(), ErrorRecord.id)
            .limit(pagination.limit)
            .offset(pagination.offset)
        ).all()
        return ErrorRecordList(
            items=[build_error_response(self.session, row) for row in rows],
            total=total,
            limit=pagination.limit,
            offset=pagination.offset,
        )

    def retry_error(
        self, space_id: str, error_id: str, payload: ErrorRetryRequest
    ) -> ErrorRetryResponse:
        self.require_space(space_id)
        record = self.session.get(ErrorRecord, error_id)
        if record is None or record.space_id != space_id:
            raise ErrorRecordNotFound()
        original = self.session.get(PracticeItem, record.practice_item_id)
        now = utc_now()
        try:
            session = PracticeSession(
                space_id=space_id,
                kind="quiz",
                topic_id=record.topic_id,
                status="finished",
                state={"error_id": record.id},
                finished_at=now,
            )
            self.session.add(session)
            self.session.flush()
            item = PracticeItem(
                space_id=space_id,
                session_id=session.id,
                topic_id=record.topic_id,
                prompt=f"重练：{original.prompt if original else ''}"[:500],
                expected_answer=original.expected_answer if original else None,
                user_answer=payload.user_answer,
                is_correct=payload.is_correct,
                grading=payload.grading,
                error_type=None if payload.is_correct else record.error_type,
            )
            self.session.add(item)
            self.session.flush()
            record.last_seen_at = now
            if payload.is_correct:
                record.status = "resolved"
                record.resolved_at = now
            else:
                record.occurrence_count += 1
                record.status = "open"
                record.resolved_at = None
            mastery = (
                self._recompute(space_id, record.topic_id, now)
                if record.topic_id
                else None
            )
            self.session.commit()
        except Exception:
            self.session.rollback()
            raise
        self.session.refresh(record)
        self.session.refresh(item)
        return ErrorRetryResponse(
            error=build_error_response(self.session, record),
            item=PracticeItemResponse.model_validate(item),
            mastery=mastery,
        )
