"""资料业务逻辑：上传流式落盘、唯一性翻译、外部资源清理、解析编排。"""

import json
from pathlib import Path
from typing import Any
from uuid import uuid4

from fastapi import UploadFile
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.errors import (
    DocumentFileMissing,
    DocumentNameTaken,
    DocumentNotFound,
    FileTooLarge,
    IngestionConflict,
    InvalidPdf,
    ReviewPageNotFound,
    SpaceNotFound,
    UnsupportedMedia,
    ValidationFailed,
)
from app.models import Document
from app.repositories.documents import DocumentRepository
from app.repositories.spaces import SpaceRepository
from app.schemas import (
    DocumentResponse,
    IngestionReport,
    Page,
    PaginationQuery,
    RiskPageDetail,
)
from app.services.storage import (
    document_file,
    manifest_path,
    parsed_dir,
    remove_file,
    remove_tree,
)

CHUNK_SIZE = 1024 * 1024
PDF_MAGIC = b"%PDF"


class DocumentService:
    def __init__(
        self,
        session: Session,
        storage_dir: Path,
        vector_store,
        *,
        max_size_bytes: int,
        ingestion_queue=None,
    ) -> None:
        self.session = session
        self.storage_dir = Path(storage_dir)
        self.vector_store = vector_store
        self.max_size_bytes = max_size_bytes
        self.ingestion_queue = ingestion_queue
        self.documents = DocumentRepository(session)
        self.spaces = SpaceRepository(session)

    def list(self, space_id: str, pagination: PaginationQuery) -> Page[DocumentResponse]:
        self._require_space(space_id)
        items, total = self.documents.list(
            space_id, pagination.limit, pagination.offset
        )
        return Page[DocumentResponse](
            items=[DocumentResponse.model_validate(item) for item in items],
            total=total,
            limit=pagination.limit,
            offset=pagination.offset,
        )

    def get(self, document_id: str) -> Document:
        document = self.documents.get(document_id)
        if document is None:
            raise DocumentNotFound()
        return document

    async def upload(
        self, space_id: str, file: UploadFile, name: str | None
    ) -> Document:
        self._require_space(space_id)
        original_filename = file.filename or ""
        if (
            Path(original_filename).suffix.lower() != ".pdf"
            or (file.content_type or "").lower() != "application/pdf"
        ):
            await file.close()
            raise UnsupportedMedia()

        document_name = (
            Path(original_filename).stem if name is None else name.strip()
        )
        if not document_name:
            await file.close()
            raise ValidationFailed("资料名称不能为空。")
        if len(document_name) > 120:
            await file.close()
            raise ValidationFailed("资料名称不能超过 120 个字符。")
        if self.documents.exists_name(space_id, document_name):
            await file.close()
            raise DocumentNameTaken()

        document_id = str(uuid4())
        path = document_file(self.storage_dir, space_id, document_id)
        try:
            size_bytes = await self._stream_to_disk(file, path)
            document = Document(
                id=document_id,
                space_id=space_id,
                name=document_name,
                original_filename=original_filename,
                mime_type="application/pdf",
                size_bytes=size_bytes,
                status="stored",
            )
            self.documents.add(document)
            try:
                self.session.commit()
            except IntegrityError as error:
                self.session.rollback()
                raise DocumentNameTaken() from error
        except Exception:
            self.session.rollback()
            path.unlink(missing_ok=True)
            raise
        finally:
            await file.close()

        self.enqueue(document.id)
        return self.get(document.id)

    async def _stream_to_disk(self, file: UploadFile, path: Path) -> int:
        header = await file.read(len(PDF_MAGIC))
        if header != PDF_MAGIC:
            raise InvalidPdf()
        path.parent.mkdir(parents=True, exist_ok=True)
        size_bytes = len(header)
        with path.open("xb") as output:
            output.write(header)
            while chunk := await file.read(CHUNK_SIZE):
                size_bytes += len(chunk)
                if size_bytes > self.max_size_bytes:
                    raise FileTooLarge(
                        f"PDF 文件不能超过 {self.max_size_bytes // (1024 * 1024)} MB。",
                        details={"max_size_bytes": self.max_size_bytes},
                    )
                output.write(chunk)
        return size_bytes

    def rename(self, document_id: str, name: str) -> Document:
        document = self.get(document_id)
        if self.documents.exists_name(
            document.space_id, name, exclude_id=document_id
        ):
            raise DocumentNameTaken()
        document.name = name
        try:
            self.session.commit()
        except IntegrityError as error:
            self.session.rollback()
            raise DocumentNameTaken() from error
        self.session.refresh(document)
        return document

    def delete(self, document_id: str) -> None:
        document = self.get(document_id)
        space_id = document.space_id
        path = document_file(self.storage_dir, space_id, document_id)
        self.documents.delete(document)
        self.session.commit()
        if self.ingestion_queue is not None:
            self.ingestion_queue.cancel(document_id)
        self.vector_store.delete_document_points(space_id, document_id)
        remove_file(path)
        remove_tree(parsed_dir(self.storage_dir, document_id))

    def content_path(self, document_id: str) -> Path:
        document = self.get(document_id)
        path = document_file(self.storage_dir, document.space_id, document_id)
        if not path.is_file():
            raise DocumentFileMissing()
        return path

    def review_image_path(self, document_id: str, page_number: int) -> Path:
        self.get(document_id)
        manifest = self._load_manifest(document_id)
        if manifest is None:
            raise ReviewPageNotFound()
        for page in manifest.get("pages", []):
            if page.get("page_number") != page_number:
                continue
            relative = page.get("review_image")
            if not relative:
                raise ReviewPageNotFound()
            path = (parsed_dir(self.storage_dir, document_id) / relative).resolve()
            root = parsed_dir(self.storage_dir, document_id).resolve()
            if root not in path.parents or not path.is_file():
                raise ReviewPageNotFound()
            return path
        raise ReviewPageNotFound()

    def ingestion_report(self, document_id: str) -> IngestionReport:
        document = self.get(document_id)
        manifest = self._load_manifest(document_id) or {}
        status_counts: dict[str, int] = manifest.get("status_counts") or {}
        generated_at = manifest.get("generated_at")
        risk_pages = [int(page) for page in manifest.get("risk_pages", [])]
        pages_by_number = {
            int(page["page_number"]): page
            for page in manifest.get("pages", [])
            if isinstance(page, dict) and isinstance(page.get("page_number"), int)
        }
        risk_page_details: list[tuple[int, str, list[str]]] = []
        for page_number in risk_pages:
            page = pages_by_number.get(page_number, {})
            status = page.get("status")
            if status not in {"ready_text", "needs_ocr", "needs_advanced_parse", "blank"}:
                status = "needs_advanced_parse"
            reasons = [str(reason) for reason in page.get("reasons", []) or []]
            risk_page_details.append((page_number, status, reasons))
        return IngestionReport(
            document_id=document.id,
            status=document.status,
            parser_name=manifest.get("parser_name", "pymupdf-native-blocks"),
            parser_version=str(manifest.get("parser_version", "-")),
            generated_at=generated_at,
            page_count=manifest.get("page_count", document.page_count),
            status_counts={str(key): int(value) for key, value in status_counts.items()},
            risk_pages=risk_pages,
            risk_page_details=[
                RiskPageDetail(
                    page_number=page_number,
                    status=status,
                    reasons=reasons,
                )
                for page_number, status, reasons in risk_page_details
            ],
            chunk_count=manifest.get("chunk_count", document.chunk_count),
            vector_count=document.vector_count,
            warnings=[str(item) for item in manifest.get("warnings", [])],
        )

    def reparse(self, document_id: str) -> Document:
        document = self.get(document_id)
        if document.status == "parsing":
            raise IngestionConflict()
        self.vector_store.delete_document_points(document.space_id, document.id)
        document.status = "stored"
        document.error_message = None
        self.session.commit()
        self.enqueue(document.id)
        return self.get(document_id)

    def enqueue(self, document_id: str) -> None:
        if self.ingestion_queue is not None:
            self.ingestion_queue.submit(document_id)

    def _require_space(self, space_id: str) -> None:
        if self.spaces.get(space_id) is None:
            raise SpaceNotFound()

    def _load_manifest(self, document_id: str) -> dict[str, Any] | None:
        path = manifest_path(self.storage_dir, document_id)
        if not path.is_file():
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None

