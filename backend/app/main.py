"""应用装配：迁移 → 向量库 → 解析队列 → 路由 → 静态托管。"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.config import APP_VERSION, Settings
from app.database import Database
from app.embedding import FastEmbedVectorService
from app.errors import register_error_handlers
from app.migrations import apply_migrations, current_version
from app.routers import agent, documents, practice, spaces, study
from app.schemas import ErrorResponse, HealthResponse
from app.services.ingestion_queue import IngestionQueue
from app.vector_store import MATERIAL_COLLECTION, SPACE_PROFILE_COLLECTION, VectorStore

logger = logging.getLogger("app")


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    logging.basicConfig(
        level=getattr(logging, settings.log_level, logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        settings.ensure_storage()
        applied = apply_migrations(app.state.database.engine)
        if applied:
            logger.info(
                "已应用迁移：%s（当前版本 %s）", applied, current_version(app.state.database.engine)
            )
        vector_store = VectorStore(settings.qdrant_path, settings.vector_dimensions)
        app.state.vector_store = vector_store
        embedding_service = FastEmbedVectorService(vector_store, settings.models_dir)
        app.state.embedding_service = embedding_service
        app.state.ingestion_queue = IngestionQueue(
            app.state.database.session_factory,
            vector_store,
            settings,
            embedding_service=embedding_service,
        )
        try:
            yield
        finally:
            app.state.ingestion_queue.shutdown()
            app.state.embedding_service = None
            vector_store.close()

    app = FastAPI(
        title="AI Study Space API",
        version=APP_VERSION,
        lifespan=lifespan,
        responses={
            400: {"model": ErrorResponse, "description": "请求不合法"},
            404: {"model": ErrorResponse, "description": "资源不存在"},
            409: {"model": ErrorResponse, "description": "唯一性冲突"},
            422: {"model": ErrorResponse, "description": "参数校验失败"},
            500: {"model": ErrorResponse, "description": "服务器内部错误"},
        },
    )
    app.state.settings = settings
    app.state.database = Database(settings.database_url)
    app.state.vector_store = None
    app.state.embedding_service = None
    app.state.ingestion_queue = None

    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_methods=["*"],
        allow_headers=["*"],
    )
    register_error_handlers(app)
    app.include_router(spaces.router)
    app.include_router(documents.router)
    app.include_router(agent.router)
    app.include_router(study.router)
    app.include_router(practice.router)

    @app.get("/api/health", response_model=HealthResponse, tags=["system"])
    def health() -> HealthResponse:
        store = app.state.vector_store
        collections = (
            {item.name for item in store.client.get_collections().collections}
            if store is not None
            else set()
        )
        ready = (
            "ready"
            if {MATERIAL_COLLECTION, SPACE_PROFILE_COLLECTION} <= collections
            else "unavailable"
        )
        return HealthResponse(
            status="ok" if ready == "ready" else "degraded",
            env=settings.env,
            version=APP_VERSION,
            vector_stores={"material": ready, "space_profile": ready},
        )

    if settings.frontend_dist.is_dir():
        app.mount(
            "/",
            StaticFiles(directory=settings.frontend_dist, html=True),
            name="frontend",
        )

    return app


app = create_app()
