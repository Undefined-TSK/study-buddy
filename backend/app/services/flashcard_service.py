"""10 零代码互动抽背卡：从考点一键生成正反面卡片，按间隔复习到期提醒。

自评「记得 / 忘记」只写 review_cards（due_on / interval_days / lapses），
不回写 topic_mastery（对应 D-15 验收断言）。
"""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.errors import ReviewCardNotFound
from app.models import ReviewCard, Topic
from app.schemas import (
    FlashcardGenerateRequest,
    FlashcardGenerateResponse,
    FlashcardList,
    FlashcardResponse,
    PaginationQuery,
)
from app.services.material_context import (
    chunks_for_pages,
    collect_space_chunks,
    page_excerpts,
)
from app.services.practice_service import PracticeService, utc_now

MAX_INTERVAL_DAYS = 60


class FlashcardService:
    def __init__(self, session: Session, storage_dir: Path) -> None:
        self.session = session
        self.storage_dir = Path(storage_dir)

    def generate(
        self, space_id: str, payload: FlashcardGenerateRequest
    ) -> FlashcardGenerateResponse:
        practice = PracticeService(self.session)
        practice.require_space(space_id)
        warnings: list[str] = []
        if payload.topic_ids is not None:
            topics: list[Topic] = []
            seen: set[str] = set()
            for topic_id in payload.topic_ids:
                if topic_id in seen:
                    continue
                seen.add(topic_id)
                topics.append(practice.require_topic(space_id, topic_id))
            if not topics:
                warnings.append("未选择任何考点，请至少选择一个考点再生成抽背卡。")
                return FlashcardGenerateResponse(
                    created=0, total=self._count(space_id), warnings=warnings
                )
        else:
            topics = list(
                self.session.scalars(
                    select(Topic)
                    .where(Topic.space_id == space_id)
                    .order_by(Topic.weight.desc(), Topic.title)
                ).all()
            )
            if not topics:
                warnings.append("该空间还没有考点：请先上传资料并分析考点。")
                return FlashcardGenerateResponse(
                    created=0, total=self._count(space_id), warnings=warnings
                )

        chunks = collect_space_chunks(self.storage_dir, space_id)
        today = date.today()
        existing_fronts = {
            front
            for front in self.session.scalars(
                select(ReviewCard.front).where(ReviewCard.space_id == space_id)
            ).all()
        }
        created = 0
        for topic in topics:
            back = (topic.evidence or "").strip()
            if not back:
                excerpts = page_excerpts(
                    chunks_for_pages(chunks, list(topic.page_refs)), limit_per_page=1
                )
                back = excerpts[0]["excerpt"] if excerpts else ""
            if not back:
                warnings.append(f"考点「{topic.title}」缺少资料摘录，未生成卡片。")
                continue
            front = f"「{topic.title}」的核心内容是什么？"
            if front in existing_fronts:
                continue
            card = ReviewCard(
                space_id=space_id,
                topic_id=topic.id,
                front=front,
                back=back[:500],
                due_on=today,
                interval_days=1,
                lapses=0,
            )
            self.session.add(card)
            existing_fronts.add(front)
            created += 1
        self.session.commit()
        return FlashcardGenerateResponse(
            created=created, total=self._count(space_id), warnings=warnings
        )

    def list_cards(
        self,
        space_id: str,
        pagination: PaginationQuery,
        *,
        due_on_or_before: date | None = None,
    ) -> FlashcardList:
        practice = PracticeService(self.session)
        practice.require_space(space_id)
        conditions = [ReviewCard.space_id == space_id]
        if due_on_or_before is not None:
            conditions.append(ReviewCard.due_on <= due_on_or_before)
        total = (
            self.session.scalar(
                select(func.count()).select_from(ReviewCard).where(*conditions)
            )
            or 0
        )
        rows = self.session.scalars(
            select(ReviewCard)
            .where(*conditions)
            .order_by(ReviewCard.due_on, ReviewCard.created_at, ReviewCard.id)
            .limit(pagination.limit)
            .offset(pagination.offset)
        ).all()
        items = [self._response(row) for row in rows]
        return FlashcardList(
            items=items,
            total=total,
            limit=pagination.limit,
            offset=pagination.offset,
        )

    def due_cards(
        self, space_id: str, pagination: PaginationQuery, *, today: date | None = None
    ) -> FlashcardList:
        return self.list_cards(
            space_id, pagination, due_on_or_before=today or date.today()
        )

    def review(
        self, space_id: str, card_id: str, remembered: bool
    ) -> FlashcardResponse:
        practice = PracticeService(self.session)
        practice.require_space(space_id)
        card = self.session.get(ReviewCard, card_id)
        if card is None or card.space_id != space_id:
            raise ReviewCardNotFound()
        today = date.today()
        if remembered:
            card.interval_days = min(
                MAX_INTERVAL_DAYS, max(1, card.interval_days) * 2
            )
        else:
            card.interval_days = 1
            card.lapses += 1
        card.due_on = today + timedelta(days=card.interval_days)
        card.last_reviewed_at = utc_now()
        self.session.commit()
        self.session.refresh(card)
        return self._response(card)

    def _response(self, card: ReviewCard) -> FlashcardResponse:
        topic = self.session.get(Topic, card.topic_id) if card.topic_id else None
        return FlashcardResponse(
            id=card.id,
            space_id=card.space_id,
            topic_id=card.topic_id,
            topic_title=topic.title if topic else None,
            front=card.front,
            back=card.back,
            due_on=card.due_on,
            interval_days=card.interval_days,
            lapses=card.lapses,
            last_reviewed_at=card.last_reviewed_at,
            created_at=card.created_at,
        )

    def _count(self, space_id: str) -> int:
        return (
            self.session.scalar(
                select(func.count())
                .select_from(ReviewCard)
                .where(ReviewCard.space_id == space_id)
            )
            or 0
        )
