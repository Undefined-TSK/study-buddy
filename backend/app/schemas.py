"""接口契约（唯一来源）。

前端类型由 `scripts/export_contract.py` + `frontend/scripts/generate-contract.mjs`
从本文件的 OpenAPI 输出生成，禁止手写重复类型。
"""

from datetime import UTC, date, datetime
from typing import Annotated, Any, Generic, Literal, TypeVar

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, field_validator


def ensure_utc(value):
    if isinstance(value, datetime) and value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value


UtcDatetime = Annotated[datetime, BeforeValidator(ensure_utc)]

DocumentStatus = Literal[
    "stored", "parsing", "ready", "partial_ready", "needs_review", "failed"
]
PageStatus = Literal["ready_text", "needs_ocr", "needs_advanced_parse", "blank"]

T = TypeVar("T")


class ErrorBody(BaseModel):
    code: str = Field(description="全大写下划线错误码，见 app/errors.py")
    message: str
    details: dict[str, Any] | None = None


class ErrorResponse(BaseModel):
    error: ErrorBody


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    limit: int
    offset: int


class PaginationQuery(BaseModel):
    limit: int = Field(default=20, ge=1, le=200)
    offset: int = Field(default=0, ge=0)


class SpaceNameRequest(BaseModel):
    name: str = Field(min_length=1, max_length=60)

    @field_validator("name", mode="before")
    @classmethod
    def trim_name(cls, value):
        return value.strip() if isinstance(value, str) else value


class SpaceDeleteRequest(BaseModel):
    confirm_name: str


class DocumentNameRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)

    @field_validator("name", mode="before")
    @classmethod
    def trim_name(cls, value):
        return value.strip() if isinstance(value, str) else value


class AgentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    space_id: str
    display_name: str
    config: dict[str, Any]
    created_at: UtcDatetime
    updated_at: UtcDatetime


class SpaceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    agent: AgentResponse
    document_count: int
    created_at: UtcDatetime
    updated_at: UtcDatetime


class DocumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    space_id: str
    name: str
    original_filename: str
    mime_type: str
    size_bytes: int
    status: DocumentStatus
    page_count: int
    risk_page_count: int
    chunk_count: int
    vector_count: int
    ingested_at: UtcDatetime | None
    error_message: str | None
    created_at: UtcDatetime
    updated_at: UtcDatetime


class IngestionReport(BaseModel):
    document_id: str
    status: DocumentStatus
    parser_name: str
    parser_version: str
    generated_at: UtcDatetime | None
    page_count: int
    status_counts: dict[str, int]
    risk_pages: list[int]
    chunk_count: int
    vector_count: int
    warnings: list[str]


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    env: str
    version: str
    vector_stores: dict[str, str]


class SpaceProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    space_id: str
    exam_date: date | None
    daily_minutes: int
    self_level: Literal["unknown", "weak", "medium", "strong"]
    weak_topic_ids: list[str]
    notes: str | None
    updated_at: UtcDatetime


class SpaceProfileUpdateRequest(BaseModel):
    exam_date: date | None = None
    daily_minutes: int = Field(default=60, ge=15, le=720)
    self_level: Literal["unknown", "weak", "medium", "strong"] = "unknown"
    weak_topic_ids: list[str] = Field(default_factory=list, max_length=50)
    notes: str | None = Field(default=None, max_length=500)


class TopicResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    space_id: str
    title: str
    chapter: str | None
    weight: int
    source: Literal["local", "llm"]
    evidence: str | None
    page_refs: list[int]
    document_ids: list[str]
    created_at: UtcDatetime
    updated_at: UtcDatetime


class TopicAnalyzeRequest(BaseModel):
    max_topics: int = Field(default=20, ge=3, le=60)


class TopicAnalyzeResponse(BaseModel):
    created: int
    updated: int
    total: int
    source: Literal["local", "llm"]
    warnings: list[str]


class PlanGenerateRequest(BaseModel):
    days: int = Field(default=7, ge=1, le=60)
    start_date: date | None = None


class PlanGenerateResponse(BaseModel):
    created: int
    total: int
    start_date: date
    end_date: date
    warnings: list[str]


class StudyTaskResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    space_id: str
    topic_id: str | None
    title: str
    scheduled_on: date
    duration_minutes: int
    status: Literal["pending", "done", "skipped"]
    created_at: UtcDatetime
    updated_at: UtcDatetime


class StudyTaskUpdateRequest(BaseModel):
    status: Literal["pending", "done", "skipped"]


class SpaceList(Page[SpaceResponse]):
    pass


class DocumentList(Page[DocumentResponse]):
    pass


class TopicList(Page[TopicResponse]):
    pass


class StudyTaskList(Page[StudyTaskResponse]):
    pass
