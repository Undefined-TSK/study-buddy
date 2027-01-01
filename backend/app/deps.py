"""依赖装配：服务对象只在这里创建，路由不碰数据库与文件系统细节。"""

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.database import get_db
from app.services.document_service import DocumentService
from app.services.plan_service import PlanService
from app.services.profile_service import ProfileService
from app.services.space_service import SpaceService
from app.services.topic_service import TopicService


def get_space_service(
    request: Request, session: Session = Depends(get_db)
) -> SpaceService:
    return SpaceService(
        session,
        request.app.state.settings.storage_dir,
        request.app.state.vector_store,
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


def get_profile_service(
    request: Request, session: Session = Depends(get_db)
) -> ProfileService:
    return ProfileService(session)


def get_plan_service(
    request: Request, session: Session = Depends(get_db)
) -> PlanService:
    return PlanService(session)
