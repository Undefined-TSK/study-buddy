"""依赖装配：服务对象只在这里创建，路由不碰数据库与文件系统细节。"""

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.database import get_db
from app.services.agent_service import AgentService
from app.services.document_service import DocumentService
from app.services.exam_service import MockExamService
from app.services.explain_service import ExplainService
from app.services.flashcard_service import FlashcardService
from app.services.plan_service import PlanService
from app.services.practice_service import PracticeService
from app.services.profile_service import ProfileService
from app.services.space_service import SpaceService
from app.services.topic_service import TopicService
from app.services.tutoring_service import TutoringService
from app.services.verify_service import VerifyService


def get_space_service(
    request: Request, session: Session = Depends(get_db)
) -> SpaceService:
    return SpaceService(
        session,
        request.app.state.settings.storage_dir,
        request.app.state.vector_store,
        ingestion_queue=request.app.state.ingestion_queue,
    )


def get_document_service(
    request: Request, session: Session = Depends(get_db)
) -> DocumentService:
    settings = request.app.state.settings
    return DocumentService(
        session,
        settings.storage_dir,
        request.app.state.vector_store,
        max_size_bytes=settings.max_document_size_bytes,
        ingestion_queue=(
            request.app.state.ingestion_queue if settings.auto_ingest else None
        ),
    )


def get_topic_service(
    request: Request, session: Session = Depends(get_db)
) -> TopicService:
    return TopicService(session, request.app.state.settings)


def get_agent_service(
    request: Request, session: Session = Depends(get_db)
) -> AgentService:
    return AgentService(
        session,
        request.app.state.settings,
        request.app.state.vector_store,
        request.app.state.embedding_service,
    )


def get_profile_service(
    request: Request, session: Session = Depends(get_db)
) -> ProfileService:
    return ProfileService(session)


def get_plan_service(
    request: Request, session: Session = Depends(get_db)
) -> PlanService:
    return PlanService(session)


def get_practice_service(session: Session = Depends(get_db)) -> PracticeService:
    return PracticeService(session)


def get_error_service(session: Session = Depends(get_db)) -> PracticeService:
    return PracticeService(session)


def get_explain_service(
    request: Request, session: Session = Depends(get_db)
) -> ExplainService:
    return ExplainService(session, request.app.state.settings)


def get_tutoring_service(
    request: Request, session: Session = Depends(get_db)
) -> TutoringService:
    return TutoringService(session, request.app.state.settings)


def get_verify_service(session: Session = Depends(get_db)) -> VerifyService:
    return VerifyService(session)


def get_exam_service(
    request: Request, session: Session = Depends(get_db)
) -> MockExamService:
    return MockExamService(session, request.app.state.settings.storage_dir)


def get_flashcard_service(
    request: Request, session: Session = Depends(get_db)
) -> FlashcardService:
    return FlashcardService(session, request.app.state.settings.storage_dir)
