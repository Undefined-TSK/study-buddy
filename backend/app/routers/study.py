from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.deps import (
    get_plan_service,
    get_profile_service,
    get_topic_service,
)
from app.schemas import (
    PaginationQuery,
    PlanGenerateRequest,
    PlanGenerateResponse,
    SpaceProfileResponse,
    SpaceProfileUpdateRequest,
    StudyTaskList,
    StudyTaskResponse,
    StudyTaskUpdateRequest,
    TopicAnalyzeRequest,
    TopicAnalyzeResponse,
    TopicList,
)
from app.services.plan_service import PlanService
from app.services.profile_service import ProfileService
from app.services.topic_service import TopicService

router = APIRouter(prefix="/api/spaces/{space_id}", tags=["study"])
Pagination = Annotated[PaginationQuery, Query()]


@router.get("/profile", response_model=SpaceProfileResponse)
def get_profile(
    space_id: str, service: ProfileService = Depends(get_profile_service)
):
    return SpaceProfileResponse.model_validate(service.get(space_id))


@router.put("/profile", response_model=SpaceProfileResponse)
def update_profile(
    space_id: str,
    payload: SpaceProfileUpdateRequest,
    service: ProfileService = Depends(get_profile_service),
):
    return SpaceProfileResponse.model_validate(service.update(space_id, payload))


@router.get("/topics", response_model=TopicList)
def list_topics(
    space_id: str,
    pagination: Pagination,
    service: TopicService = Depends(get_topic_service),
):
    return service.list(space_id, pagination)


@router.post("/topics/analyze", response_model=TopicAnalyzeResponse)
def analyze_topics(
    space_id: str,
    payload: TopicAnalyzeRequest,
    service: TopicService = Depends(get_topic_service),
):
    return service.analyze(space_id, payload.max_topics)


@router.post("/plan", response_model=PlanGenerateResponse)
def generate_plan(
    space_id: str,
    payload: PlanGenerateRequest,
    service: PlanService = Depends(get_plan_service),
):
    return service.generate(space_id, payload)


@router.get("/tasks", response_model=StudyTaskList)
def list_tasks(
    space_id: str,
    limit: int = Query(default=20, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    start: date | None = Query(default=None),
    end: date | None = Query(default=None),
    status: str | None = Query(default=None, pattern="^(pending|done|skipped)$"),
    service: PlanService = Depends(get_plan_service),
):
    return service.list_tasks(
        space_id,
        PaginationQuery(limit=limit, offset=offset),
        start=start,
        end=end,
        status=status,
    )


@router.patch("/tasks/{task_id}", response_model=StudyTaskResponse)
def update_task(
    space_id: str,
    task_id: str,
    payload: StudyTaskUpdateRequest,
    service: PlanService = Depends(get_plan_service),
):
    return service.update_status(space_id, task_id, payload.status)
