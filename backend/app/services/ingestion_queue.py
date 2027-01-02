"""进程内解析队列：单 Worker 线程池 + 文档状态机。

不引入 Celery/Redis：当前只有一个异步动作（解析入库），单 Worker 顺序执行足够，
且状态全部落在 `documents` 表，进程重启后可重新触发（幂等键为 document_id）。
"""

import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import sessionmaker

from app.config import Settings
from app.ingestion import IngestionCancelled, ingest_document
from app.repositories.documents import DocumentRepository
from app.services.storage import (
    document_file,
    parsed_dir,
    remove_file,
    remove_tree,
    space_dir,
)

logger = logging.getLogger("app.ingestion")


class IngestionQueue:
    def __init__(
        self,
        session_factory: sessionmaker,
        vector_store: Any,
        settings: Settings,
        embedding_service: Any = None,
    ) -> None:
        self.session_factory = session_factory
        self.vector_store = vector_store
        self.settings = settings
        self._executor = ThreadPoolExecutor(
            max_workers=1, thread_name_prefix="ingestion"
        )
        self._embedding_service = embedding_service
        self._lock = threading.Lock()
        self._state_lock = threading.Lock()
        self._scheduled: set[str] = set()
        self._cancelled: set[str] = set()
        self._closed = False

    def submit(self, document_id: str) -> None:
        with self._state_lock:
            if self._closed or document_id in self._scheduled:
                return
            self._scheduled.add(document_id)
        self._executor.submit(self._run, document_id)

    def cancel(self, document_id: str) -> None:
        with self._state_lock:
            if document_id in self._scheduled:
                self._cancelled.add(document_id)

    def is_cancelled(self, document_id: str) -> bool:
        with self._state_lock:
            return document_id in self._cancelled

    def shutdown(self) -> None:
        self._closed = True
        self._executor.shutdown(wait=False, cancel_futures=True)

    def _run(self, document_id: str) -> None:
        space_id = ""
        cancelled = False
        try:
            with self.session_factory() as session:
                repository = DocumentRepository(session)
                document = repository.get(document_id)
                if document is None or document.status == "parsing":
                    return
                if self.is_cancelled(document_id):
                    return
                space_id = document.space_id
                repository.mark_parsing(document)
                session.commit()
                path = document_file(self.settings.storage_dir, space_id, document_id)

            if self.is_cancelled(document_id):
                return

            try:
                summary = ingest_document(
                    path,
                    space_id,
                    document_id,
                    storage_dir=self.settings.storage_dir,
                    vector_store=self.vector_store,
                    embedding_service=self._embedding(),
                    advanced_parser=self._advanced_parser(),
                    is_cancelled=lambda: self.is_cancelled(document_id),
                )
            except IngestionCancelled:
                cancelled = True
                return
            except Exception as error:  # 解析失败必须落库为 failed，并保留可读原因
                if self.is_cancelled(document_id):
                    cancelled = True
                    return
                logger.exception("解析失败 document_id=%s", document_id)
                if not self._mark_failed(document_id, f"{type(error).__name__}: {error}"):
                    cancelled = True
                return

            if self.is_cancelled(document_id):
                cancelled = True
                return

            with self.session_factory() as session:
                repository = DocumentRepository(session)
                document = repository.get(document_id)
                if document is None:
                    cancelled = True
                    return
                repository.mark_ingested(
                    document,
                    status=summary["status"],
                    page_count=summary["page_count"],
                    risk_page_count=len(summary["risk_pages"]),
                    chunk_count=summary["chunk_count"],
                    vector_count=summary["vector_count"],
                    ingested_at=datetime.now(UTC),
                )
                session.commit()
        finally:
            if cancelled and space_id:
                self._cleanup_cancelled(space_id, document_id)
            with self._state_lock:
                self._cancelled.discard(document_id)
                self._scheduled.discard(document_id)

    def _cleanup_cancelled(self, space_id: str, document_id: str) -> None:
        try:
            self.vector_store.delete_document_points(space_id, document_id)
        except Exception:
            logger.exception("取消后清理向量失败 document_id=%s", document_id)
        remove_tree(parsed_dir(self.settings.storage_dir, document_id))
        remove_file(
            document_file(self.settings.storage_dir, space_id, document_id)
        )
        directory = space_dir(self.settings.storage_dir, space_id)
        try:
            if directory.is_dir() and not any(directory.iterdir()):
                directory.rmdir()
        except OSError:
            logger.warning(
                "取消后清理空空间目录失败 space_id=%s", space_id, exc_info=True
            )

    def _mark_failed(self, document_id: str, message: str) -> bool:
        try:
            with self.session_factory() as session:
                repository = DocumentRepository(session)
                document = repository.get(document_id)
                if document is None:
                    return False
                repository.mark_failed(document, message)
                session.commit()
                return True
        except Exception:  # 失败落库本身失败时只能记录日志，避免掩盖原始错误
            logger.exception("写入解析失败状态出错 document_id=%s", document_id)
            return True

    def _embedding(self) -> Any:
        if self._embedding_service is None:
            with self._lock:
                if self._embedding_service is None:
                    from app.embedding import FastEmbedVectorService

                    self._embedding_service = FastEmbedVectorService(
                        self.vector_store, self.settings.models_dir
                    )
        return self._embedding_service

    def _advanced_parser(self) -> Any:
        from app.llm.vision_parser import build_advanced_parser

        return build_advanced_parser(self.settings)
