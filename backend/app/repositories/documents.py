"""资料数据访问层：只做查询与持久化，不含业务判断。"""

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Document


class DocumentRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def list(
        self, space_id: str, limit: int, offset: int
    ) -> tuple[list[Document], int]:
        total = (
            self.session.scalar(
                select(func.count())
                .select_from(Document)
                .where(Document.space_id == space_id)
            )
            or 0
        )
        items = self.session.scalars(
            select(Document)
            .where(Document.space_id == space_id)
            .order_by(Document.created_at, Document.id)
            .limit(limit)
            .offset(offset)
        ).all()
        return list(items), total

    def get(self, document_id: str) -> Document | None:
        return self.session.get(Document, document_id)

    def exists_name(
        self, space_id: str, name: str, *, exclude_id: str | None = None
    ) -> bool:
        statement = (
            select(func.count())
            .select_from(Document)
            .where(Document.space_id == space_id, Document.name == name)
        )
        if exclude_id is not None:
            statement = statement.where(Document.id != exclude_id)
        return bool(self.session.scalar(statement))

    def add(self, document: Document) -> Document:
        self.session.add(document)
        return document

    def delete(self, document: Document) -> None:
        self.session.delete(document)

    def mark_parsing(self, document: Document) -> None:
        document.status = "parsing"
        document.error_message = None

    def mark_ingested(
        self,
        document: Document,
        *,
        status: str,
        page_count: int,
        risk_page_count: int,
        chunk_count: int,
        vector_count: int,
        ingested_at: datetime,
    ) -> None:
        document.status = status
        document.page_count = page_count
        document.risk_page_count = risk_page_count
        document.chunk_count = chunk_count
        document.vector_count = vector_count
        document.ingested_at = ingested_at
        document.error_message = None

    def mark_failed(self, document: Document, message: str) -> None:
        document.status = "failed"
        document.error_message = message[:500]
