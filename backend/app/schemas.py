"""接口契约（唯一来源）。

前端类型由 `scripts/export_contract.py` + `frontend/scripts/generate-contract.mjs`
从本文件的 OpenAPI 输出生成，禁止手写重复类型。
"""

from datetime import UTC, date, datetime
from typing import Annotated, Any, Literal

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


class ErrorBody(BaseModel):
    code: str = Field(description="全大写下划线错误码，见 app/errors.py")
    message: str
    details: dict[str, Any] | None = None


class ErrorResponse(BaseModel):
    error: ErrorBody


class Page[T](BaseModel):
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


class AgentNameRequest(BaseModel):
    display_name: str = Field(min_length=1, max_length=60)

    @field_validator("display_name", mode="before")
    @classmethod
    def trim_display_name(cls, value):
        return value.strip() if isinstance(value, str) else value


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


class AgentAskRequest(BaseModel):
    message: str = Field(min_length=1, max_length=1000)

    @field_validator("message", mode="before")
    @classmethod
    def trim_message(cls, value):
        return value.strip() if isinstance(value, str) else value


class AgentCitation(BaseModel):
    document_id: str | None
    document_name: str | None
    page: int
    excerpt: str


class AgentAskResponse(BaseModel):
    answer: str
    citations: list[AgentCitation]
    warnings: list[str]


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


class RiskPageDetail(BaseModel):
    page_number: int
    status: PageStatus
    reasons: list[str]


class IngestionReport(BaseModel):
    document_id: str
    status: DocumentStatus
    parser_name: str
    parser_version: str
    generated_at: UtcDatetime | None
    page_count: int
    status_counts: dict[str, int]
    risk_pages: list[int]
    risk_page_details: list[RiskPageDetail]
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


PracticeKind = Literal["explain", "verify", "quiz", "flashcard"]
PracticeStatus = Literal["active", "finished", "abandoned"]
GradingMode = Literal["auto", "llm", "self"]
ErrorType = Literal["concept", "calculation", "reading", "unanswered"]
ErrorStatus = Literal["open", "resolved"]


class PracticeSessionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    space_id: str
    kind: PracticeKind
    topic_id: str | None
    source_task_id: str | None
    status: PracticeStatus
    started_at: UtcDatetime
    finished_at: UtcDatetime | None


class PracticeItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    space_id: str
    session_id: str
    topic_id: str | None
    prompt: str
    expected_answer: str | None
    user_answer: str | None
    is_correct: bool | None
    grading: GradingMode
    error_type: ErrorType | None
    verify_payload: dict[str, Any] | None
    duration_seconds: int | None
    created_at: UtcDatetime


class TopicMasteryResponse(BaseModel):
    space_id: str
    topic_id: str
    topic_title: str
    mastery_score: int
    practice_count: int
    correct_count: int
    last_practiced_at: UtcDatetime | None
    updated_at: UtcDatetime


class MasteryList(Page[TopicMasteryResponse]):
    pass


class PracticeSessionCreateRequest(BaseModel):
    kind: PracticeKind
    topic_id: str | None = None
    source_task_id: str | None = None


class PracticeItemSubmission(BaseModel):
    prompt: str = Field(min_length=1, max_length=500)
    expected_answer: str | None = Field(default=None, max_length=500)
    user_answer: str | None = Field(default=None, max_length=500)
    is_correct: bool | None = None
    grading: GradingMode = "self"
    error_type: ErrorType | None = None
    topic_id: str | None = None
    duration_seconds: int | None = Field(default=None, ge=0, le=86400)


class PracticeSubmitRequest(BaseModel):
    items: list[PracticeItemSubmission] = Field(min_length=1, max_length=50)
    finish: bool = True


class PracticeSubmitResponse(BaseModel):
    session_id: str
    status: PracticeStatus
    items: list[PracticeItemResponse]
    created_errors: int
    resolved_errors: int
    mastery: list[TopicMasteryResponse]


class ErrorRecordResponse(BaseModel):
    id: str
    space_id: str
    topic_id: str | None
    topic_title: str | None
    practice_item_id: str
    prompt: str | None
    error_type: ErrorType
    first_seen_at: UtcDatetime
    last_seen_at: UtcDatetime
    occurrence_count: int
    status: ErrorStatus
    resolved_at: UtcDatetime | None


class ErrorRecordList(Page[ErrorRecordResponse]):
    pass


class ErrorRetryRequest(BaseModel):
    user_answer: str | None = Field(default=None, max_length=500)
    is_correct: bool
    grading: GradingMode = "self"


class ErrorRetryResponse(BaseModel):
    error: ErrorRecordResponse
    item: PracticeItemResponse
    mastery: TopicMasteryResponse | None


class Citation(BaseModel):
    document_id: str | None
    page: int
    excerpt: str


class ExplainSection(BaseModel):
    heading: str
    content: str
    citations: list[Citation]


class ExplainRequest(BaseModel):
    topic_id: str
    source_task_id: str | None = None


class ExplainResponse(BaseModel):
    session_id: str
    topic_id: str
    title: str
    page_refs: list[int]
    sections: list[ExplainSection]
    warnings: list[str]


class TutoringSessionCreateRequest(BaseModel):
    topic_id: str
    source_task_id: str | None = None


class TutoringTurnResponse(BaseModel):
    session_id: str
    turn: int
    message: str
    solved: bool
    revealed_answer: bool
    can_advance: bool


class TutoringReplyRequest(BaseModel):
    message: str = Field(min_length=1, max_length=500)


class TutoringFinishResponse(BaseModel):
    session_id: str
    status: PracticeStatus
    finished_at: UtcDatetime
    finalized_item: PracticeItemResponse | None
    mastery: TopicMasteryResponse | None


class VerifyStep(BaseModel):
    expression: str = Field(min_length=1, max_length=200)
    claimed_result: str = Field(min_length=1, max_length=100)


class VerifyRequest(BaseModel):
    steps: list[VerifyStep] = Field(min_length=1, max_length=20)
    topic_id: str | None = None
    source_task_id: str | None = None


class VerifiedStep(BaseModel):
    index: int
    expression: str
    claimed_result: str
    computed_result: str
    is_correct: bool


class VerifyResponse(BaseModel):
    session_id: str
    is_correct: bool
    first_error_step: int | None
    expected_result: str | None
    steps: list[VerifiedStep]
    message: str


class MockExamGenerateRequest(BaseModel):
    question_count: int = Field(default=5, ge=1, le=30)
    source_task_id: str | None = None


class MockExamQuestion(BaseModel):
    item_id: str
    topic_id: str
    topic_title: str
    prompt: str
    page_refs: list[int]
    source_excerpt: str


class MockExamGenerateResponse(BaseModel):
    session_id: str | None
    question_count: int
    questions: list[MockExamQuestion]
    warnings: list[str]


class MockExamAnswer(BaseModel):
    item_id: str
    user_answer: str = Field(default="", max_length=500)


class MockExamSubmitRequest(BaseModel):
    answers: list[MockExamAnswer] = Field(default_factory=list, max_length=50)


class MockExamQuestionResult(BaseModel):
    item_id: str
    topic_id: str | None
    topic_title: str | None
    prompt: str
    user_answer: str | None
    expected_answer: str | None
    is_correct: bool


class MockExamSubmitResponse(BaseModel):
    session_id: str
    status: PracticeStatus
    total_count: int
    correct_count: int
    total_score: int
    created_errors: int
    results: list[MockExamQuestionResult]
    mastery: list[TopicMasteryResponse]


class FlashcardGenerateRequest(BaseModel):
    topic_ids: list[str] | None = Field(default=None, max_length=60)


class FlashcardResponse(BaseModel):
    id: str
    space_id: str
    topic_id: str | None
    topic_title: str | None
    front: str
    back: str
    due_on: date
    interval_days: int
    lapses: int
    last_reviewed_at: UtcDatetime | None
    created_at: UtcDatetime


class FlashcardGenerateResponse(BaseModel):
    created: int
    total: int
    warnings: list[str]


class FlashcardList(Page[FlashcardResponse]):
    pass


class FlashcardReviewRequest(BaseModel):
    remembered: bool
