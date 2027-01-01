"""每日复习清单：把考点按剩余天数与每日可用时间排成任务。

纯本地算法，不调用大模型：规则可解释、可复现、零 Token。
考点权重只代表资料中的篇幅与强调程度，不代表考试概率。
"""

from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.errors import SpaceNotFound, StudyTaskNotFound
from app.models import SpaceProfile, StudyTask, Topic
from app.repositories.spaces import SpaceRepository
from app.schemas import (
    Page,
    PaginationQuery,
    PlanGenerateRequest,
    PlanGenerateResponse,
    StudyTaskResponse,
)

MAX_SLOTS_PER_DAY = 3
MIN_TASK_MINUTES = 15
WEAK_TOPIC_BONUS = 30


class PlanService:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.spaces = SpaceRepository(session)

    def generate(
        self, space_id: str, payload: PlanGenerateRequest
    ) -> PlanGenerateResponse:
        self._require_space(space_id)
        warnings: list[str] = []
        profile = self.session.get(SpaceProfile, space_id)
        daily_minutes = profile.daily_minutes if profile else 60
        weak_ids = set(profile.weak_topic_ids) if profile else set()

        topics = list(
            self.session.scalars(
                select(Topic).where(Topic.space_id == space_id)
            ).all()
        )
        start = payload.start_date or date.today()
        days = payload.days
        if profile and profile.exam_date and profile.exam_date >= start:
            remaining = (profile.exam_date - start).days + 1
            if remaining < days:
                days = remaining
                warnings.append(f"按考试日期压缩为 {days} 天。")
        end = start + timedelta(days=days - 1)

        if not topics:
            return PlanGenerateResponse(
                created=0,
                total=self._count(space_id),
                start_date=start,
                end_date=end,
                warnings=["该空间还没有考点：请先上传资料并分析考点。"],
            )

        ordered = sorted(
            topics,
            key=lambda topic: (
                -(topic.weight + (WEAK_TOPIC_BONUS if topic.id in weak_ids else 0)),
                topic.title,
            ),
        )
        slots = min(MAX_SLOTS_PER_DAY, max(1, daily_minutes // 30))
        minutes = max(MIN_TASK_MINUTES, daily_minutes // slots)

        existing = {
            (row.scheduled_on, row.title)
            for row in self.session.scalars(
                select(StudyTask).where(StudyTask.space_id == space_id)
            ).all()
        }
        created = 0
        for day_index in range(days):
            scheduled_on = start + timedelta(days=day_index)
            for slot in range(slots):
                topic = ordered[(day_index * slots + slot) % len(ordered)]
                title = f"复习 · {topic.title}"[:140]
                key = (scheduled_on, title)
                if key in existing:
                    continue
                self.session.add(
                    StudyTask(
                        space_id=space_id,
                        topic_id=topic.id,
                        title=title,
                        scheduled_on=scheduled_on,
                        duration_minutes=minutes,
                        status="pending",
                    )
                )
                existing.add(key)
                created += 1
        self.session.commit()

        if len(ordered) < days * slots:
            warnings.append(
                f"考点数（{len(ordered)}）少于计划格子（{days * slots}），"
                "同一条考点会按间隔复习重复出现。"
            )
        if not profile:
            warnings.append("尚未填写空间画像，已按每日 60 分钟生成。")
        return PlanGenerateResponse(
            created=created,
            total=self._count(space_id),
            start_date=start,
            end_date=end,
            warnings=warnings,
        )

    def list_tasks(
        self,
        space_id: str,
        pagination: PaginationQuery,
        *,
        start: date | None = None,
        end: date | None = None,
        status: str | None = None,
    ) -> Page[StudyTaskResponse]:
        self._require_space(space_id)
        conditions = [StudyTask.space_id == space_id]
        if start is not None:
            conditions.append(StudyTask.scheduled_on >= start)
        if end is not None:
            conditions.append(StudyTask.scheduled_on <= end)
        if status is not None:
            conditions.append(StudyTask.status == status)
        total = (
            self.session.scalar(
                select(func.count()).select_from(StudyTask).where(*conditions)
            )
            or 0
        )
        rows = self.session.scalars(
            select(StudyTask)
            .where(*conditions)
            .order_by(StudyTask.scheduled_on, StudyTask.created_at)
            .limit(pagination.limit)
            .offset(pagination.offset)
        ).all()
        return Page[StudyTaskResponse](
            items=[StudyTaskResponse.model_validate(row) for row in rows],
            total=total,
            limit=pagination.limit,
            offset=pagination.offset,
        )

    def update_status(
        self, space_id: str, task_id: str, status: str
    ) -> StudyTaskResponse:
        task = self.session.get(StudyTask, task_id)
        if task is None or task.space_id != space_id:
            raise StudyTaskNotFound()
        task.status = status
        self.session.commit()
        self.session.refresh(task)
        return StudyTaskResponse.model_validate(task)

    def _count(self, space_id: str) -> int:
        return (
            self.session.scalar(
                select(func.count())
                .select_from(StudyTask)
                .where(StudyTask.space_id == space_id)
            )
            or 0
        )

    def _require_space(self, space_id: str) -> None:
        if self.spaces.get(space_id) is None:
            raise SpaceNotFound()
