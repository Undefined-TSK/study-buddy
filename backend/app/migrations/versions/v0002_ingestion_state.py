"""文档入库状态字段与唯一约束。

新增列全部可空或带默认值，老库可原地升级；唯一约束由 DB 层拦截重复。
"""

from sqlalchemy import inspect, text
from sqlalchemy.engine import Connection

VERSION = "0002"
TITLE = "document ingestion state columns and unique constraints"

NEW_COLUMNS = {
    "page_count": "ALTER TABLE documents ADD COLUMN page_count INTEGER NOT NULL DEFAULT 0",
    "risk_page_count": "ALTER TABLE documents ADD COLUMN risk_page_count INTEGER NOT NULL DEFAULT 0",
    "chunk_count": "ALTER TABLE documents ADD COLUMN chunk_count INTEGER NOT NULL DEFAULT 0",
    "vector_count": "ALTER TABLE documents ADD COLUMN vector_count INTEGER NOT NULL DEFAULT 0",
    "ingested_at": "ALTER TABLE documents ADD COLUMN ingested_at DATETIME",
    "error_message": "ALTER TABLE documents ADD COLUMN error_message VARCHAR",
}

UNIQUE_INDEXES = {
    "uq_spaces_name": "CREATE UNIQUE INDEX IF NOT EXISTS uq_spaces_name ON spaces (name)",
    "uq_documents_space_name": (
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_documents_space_name "
        "ON documents (space_id, name)"
    ),
}


def up(connection: Connection) -> None:
    inspector = inspect(connection)
    existing = {column["name"] for column in inspector.get_columns("documents")}
    for name, statement in NEW_COLUMNS.items():
        if name not in existing:
            connection.execute(text(statement))
    for statement in UNIQUE_INDEXES.values():
        connection.execute(text(statement))
