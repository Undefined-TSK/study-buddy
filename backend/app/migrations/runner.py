"""极简版本化迁移执行器。

设计约束（与 `.cursorrules` 一致）：
- 只追加：已发布的迁移文件被修改时校验和不匹配，直接启动失败。
- 可追踪：每次应用写入 `schema_migrations`（版本、标题、校验和、时间）。
- 不用 Alembic：当前只有 SQLite + 6 张表，多一个依赖不划算。
"""

from __future__ import annotations

import hashlib
import importlib
import pkgutil
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import inspect, text
from sqlalchemy.engine import Connection, Engine

VERSIONS_PACKAGE = "app.migrations.versions"
SCHEMA_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS schema_migrations (
    version TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    checksum TEXT NOT NULL,
    applied_at TEXT NOT NULL
)
"""


@dataclass(frozen=True, slots=True)
class Migration:
    version: str
    title: str
    path: Path
    up: Callable[[Connection], None]

    @property
    def checksum(self) -> str:
        return hashlib.sha256(self.path.read_bytes()).hexdigest()


def discover_migrations() -> list[Migration]:
    package = importlib.import_module(VERSIONS_PACKAGE)
    migrations: list[Migration] = []
    for module_info in pkgutil.iter_modules(package.__path__):
        module = importlib.import_module(f"{VERSIONS_PACKAGE}.{module_info.name}")
        migrations.append(
            Migration(
                version=module.VERSION,
                title=module.TITLE,
                path=Path(module.__file__),
                up=module.up,
            )
        )
    migrations.sort(key=lambda item: item.version)
    versions = [item.version for item in migrations]
    if len(versions) != len(set(versions)):
        raise RuntimeError(f"迁移版本号重复：{versions}")
    return migrations


def apply_migrations(engine: Engine) -> list[str]:
    applied: list[str] = []
    with engine.begin() as connection:
        connection.execute(text(SCHEMA_TABLE_SQL))
        rows = connection.execute(
            text("SELECT version, checksum FROM schema_migrations")
        ).all()
        recorded = {row[0]: row[1] for row in rows}

        for migration in discover_migrations():
            known_checksum = recorded.get(migration.version)
            if known_checksum is not None:
                if known_checksum != migration.checksum:
                    raise RuntimeError(
                        f"迁移 {migration.version} 已发布后被修改，"
                        "禁止回改历史迁移，请新增迁移版本。"
                    )
                continue
            migration.up(connection)
            connection.execute(
                text(
                    "INSERT INTO schema_migrations (version, title, checksum, applied_at) "
                    "VALUES (:version, :title, :checksum, :applied_at)"
                ),
                {
                    "version": migration.version,
                    "title": migration.title,
                    "checksum": migration.checksum,
                    "applied_at": datetime.now(UTC).isoformat(),
                },
            )
            applied.append(migration.version)
    return applied


def current_version(engine: Engine) -> str | None:
    with engine.connect() as connection:
        inspector = inspect(connection)
        if "schema_migrations" not in inspector.get_table_names():
            return None
        return connection.execute(
            text("SELECT version FROM schema_migrations ORDER BY version DESC LIMIT 1")
        ).scalar()
