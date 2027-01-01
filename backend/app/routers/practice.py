"""练习与掌握度接口：06–10 共用「练习 → 错误 → 掌握度」数据链。"""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.deps import (
    get_error_service,
    get_exam_service,
    get_explain_service,
    get_flashcard_service,
    get_practice_service,
    get_tutoring_service,
    get_verify_service,
)
from app.schemas import (
    ErrorRecordList,
    ErrorRetryRequest,
    ErrorRetryResponse,
    ExplainRequest,
    ExplainResponse,
    FlashcardGenerateRequest,
    FlashcardGenerateResponse,
    FlashcardList,
    FlashcardResponse,
    FlashcardReviewRequest,
    MasteryList,
    MockExamGenerateRequest,
    MockExamGenerateResponse,
    MockExamSubmitRequest,
    MockExamSubmitResponse,
    PaginationQuery,
    PracticeSessionCreateRequest,
    PracticeSessionResponse,
    PracticeSubmitRequest,
    PracticeSubmitResponse,
    TutoringFinishResponse,
    TutoringReplyRequest,
    TutoringSessionCreateRequest,
    TutoringTurnResponse,
    VerifyRequest,
    VerifyResponse,
)
from app.services.exam_service import MockExamService
from app.services.explain_service import ExplainService
from app.services.flashcard_service import FlashcardService
from app.services.practice_service import PracticeService
from app.services.tutoring_service import TutoringService
from app.services.verify_service import VerifyService

router = APIRouter(prefix="/api/spaces/{space_id}", tags=["practice"])
Pagination = Annotated[PaginationQuery, Query()]


@router.get("/mastery", response_model=MasteryList)
def list_mastery(
    space_id: str,
    pagination: Pagination,
    service: PracticeService = Depends(get_error_service),
):
    return service.list_mastery(space_id, pagination)


@router.get("/errors", response_model=ErrorRecordList)
def list_errors(
    space_id: str,
    limit: int = Query(default=20, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    status: str | None = Query(default=None, pattern="^(open|resolved)$"),
    topic_id: str | None = Query(default=None),
    service: PracticeService = Depends(get_error_service),
):
    return service.list_errors(
        space_id,
        PaginationQuery(limit=limit, offset=offset),
        status=status,
        topic_id=topic_id,
    )


@router.post("/errors/{error_id}/retry", response_model=ErrorRetryResponse)
def retry_error(
    space_id: str,
    error_id: str,
    payload: ErrorRetryRequest,
    service: PracticeService = Depends(get_error_service),
):
    return service.retry_error(space_id, error_id, payload)


@router.post("/practice/sessions", response_model=PracticeSessionResponse)
def create_practice_session(
    space_id: str,
    payload: PracticeSessionCreateRequest,
    service: PracticeService = Depends(get_practice_service),
):
    return service.create_session(space_id, payload)


@router.post(
    "/practice/sessions/{session_id}/submit", response_model=PracticeSubmitResponse
)
def submit_practice(
    space_id: str,
    session_id: str,
    payload: PracticeSubmitRequest,
    service: PracticeService = Depends(get_practice_service),
):
    return service.submit(space_id, session_id, payload)


@router.post("/explain", response_model=ExplainResponse)
def explain_topic(
    space_id: str,
    payload: ExplainRequest,
    service: ExplainService = Depends(get_explain_service),
):
    return service.explain(space_id, payload)


@router.post("/tutoring/sessions", response_model=TutoringTurnResponse)
def start_tutoring(
    space_id: str,
    payload: TutoringSessionCreateRequest,
    service: TutoringService = Depends(get_tutoring_service),
):
    return service.start(space_id, payload)


@router.post(
    "/tutoring/sessions/{session_id}/reply", response_model=TutoringTurnResponse
)
def reply_tutoring(
    space_id: str,
    session_id: str,
    payload: TutoringReplyRequest,
    service: TutoringService = Depends(get_tutoring_service),
):
    return service.reply(space_id, session_id, payload)


@router.post(
    "/tutoring/sessions/{session_id}/finish", response_model=TutoringFinishResponse
)
def finish_tutoring(
    space_id: str,
    session_id: str,
    service: TutoringService = Depends(get_tutoring_service),
):
    return service.finish(space_id, session_id)


@router.post("/verify", response_model=VerifyResponse)
def verify_calculation(
    space_id: str,
    payload: VerifyRequest,
    service: VerifyService = Depends(get_verify_service),
):
    return service.verify(space_id, payload)


@router.post("/mock-exams/generate", response_model=MockExamGenerateResponse)
def generate_mock_exam(
    space_id: str,
    payload: MockExamGenerateRequest,
    service: MockExamService = Depends(get_exam_service),
):
    return service.generate(space_id, payload)


@router.post(
    "/mock-exams/{session_id}/submit", response_model=MockExamSubmitResponse
)
def submit_mock_exam(
    space_id: str,
    session_id: str,
    payload: MockExamSubmitRequest,
    service: MockExamService = Depends(get_exam_service),
):
    return service.submit(space_id, session_id, payload)


@router.post("/flashcards/generate", response_model=FlashcardGenerateResponse)
def generate_flashcards(
    space_id: str,
    payload: FlashcardGenerateRequest,
    service: FlashcardService = Depends(get_flashcard_service),
):
    return service.generate(space_id, payload)


@router.get("/flashcards", response_model=FlashcardList)
def list_flashcards(
    space_id: str,
    pagination: Pagination,
    service: FlashcardService = Depends(get_flashcard_service),
):
    return service.list_cards(space_id, pagination)


@router.get("/flashcards/due", response_model=FlashcardList)
def list_due_flashcards(
    space_id: str,
    limit: int = Query(default=20, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    on: date | None = Query(default=None),
    service: FlashcardService = Depends(get_flashcard_service),
):
    return service.due_cards(
        space_id, PaginationQuery(limit=limit, offset=offset), today=on
    )


@router.post("/flashcards/{card_id}/review", response_model=FlashcardResponse)
def review_flashcard(
    space_id: str,
    card_id: str,
    payload: FlashcardReviewRequest,
    service: FlashcardService = Depends(get_flashcard_service),
):
    return service.review(space_id, card_id, payload.remembered)
