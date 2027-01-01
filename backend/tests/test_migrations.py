"""迁移测试：可追踪、幂等、已发布迁移被篡改必须阻断启动。"""

from pathlib import Path

import pytest
from app.migrations import apply_migrations, current_version
from sqlalchemy import create_engine, text


def make_engine(tmp_path: Path):
    return create_engine(f"sqlite:///{tmp_path / 'migration.db'}")


def test_migrations_apply_in_order_and_are_idempotent(tmp_path: Path):
    engine = make_engine(tmp_path)
    applied = apply_migrations(engine)
    assert applied == ["0001", "0002", "0003", "0004"]
    assert current_version(engine) == "0004"
    assert apply_migrations(engine) == []

    with engine.connect() as connection:
        tables = {
            row[0]
            for row in connection.execute(
                text("SELECT name FROM sqlite_master WHERE type='table'")
            )
        }
    assert {"spaces", "agents", "documents", "space_profiles", "topics", "study_tasks"} <= tables
    assert {
        "practice_sessions",
        "practice_items",
        "error_records",
        "topic_mastery",
        "review_cards",
    } <= tables

    with engine.connect() as connection:
        columns = {
            row[1] for row in connection.execute(text("PRAGMA table_info(documents)"))
        }
    assert {"page_count", "risk_page_count", "chunk_count", "vector_count"} <= columns


def test_tampered_migration_blocks_startup(tmp_path: Path):
    engine = make_engine(tmp_path)
    apply_migrations(engine)
    with engine.begin() as connection:
        connection.execute(
            text("UPDATE schema_migrations SET checksum = 'tampered' WHERE version = '0002'")
        )
    with pytest.raises(RuntimeError, match="禁止回改"):
        apply_migrations(engine)


def test_legacy_database_is_adopted_then_upgraded(tmp_path: Path):
    """老库（create_all 建的、没有迁移记录）应能原地升级并补齐新列。"""
    from app.models import Base

    engine = make_engine(tmp_path)
    with engine.begin() as connection:
        connection.execute(
            text(
                "CREATE TABLE spaces (id VARCHAR(36) PRIMARY KEY, name VARCHAR(60) NOT NULL,"
                " created_at DATETIME NOT NULL, updated_at DATETIME NOT NULL)"
            )
        )
        connection.execute(
            text(
                "CREATE TABLE agents (id VARCHAR(36) PRIMARY KEY, space_id VARCHAR(36) NOT NULL,"
                " display_name VARCHAR(60) NOT NULL, config JSON NOT NULL,"
                " created_at DATETIME NOT NULL, updated_at DATETIME NOT NULL)"
            )
        )
        connection.execute(
            text(
                "CREATE TABLE documents (id VARCHAR(36) PRIMARY KEY, space_id VARCHAR(36) NOT NULL,"
                " name VARCHAR NOT NULL, original_filename VARCHAR NOT NULL,"
                " mime_type VARCHAR(100) NOT NULL, size_bytes INTEGER NOT NULL,"
                " status VARCHAR(20) NOT NULL, created_at DATETIME NOT NULL,"
                " updated_at DATETIME NOT NULL)"
            )
        )
        insert_space = "INSERT INTO spaces VALUES ('s1','高数','2026-01-01','2026-01-01')"
        connection.execute(text(insert_space))

    applied = apply_migrations(engine)
    assert "0001" in applied and "0004" in applied
    assert Base.metadata is not None

    with engine.connect() as connection:
        assert connection.execute(text("SELECT COUNT(*) FROM spaces")).scalar() == 1
        columns = {
            row[1] for row in connection.execute(text("PRAGMA table_info(documents)"))
        }
    assert "ingested_at" in columns
