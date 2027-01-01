"""SQLite 连接参数：WAL、忙等、外键（PRD 第 11 节声明的前提，必须实测生效）。"""

from pathlib import Path

from app.database import Database


def test_sqlite_connection_enables_wal_and_busy_timeout(tmp_path: Path):
    database = Database(f"sqlite:///{tmp_path / 'wal.db'}")
    with database.engine.connect() as connection:
        assert connection.exec_driver_sql("PRAGMA journal_mode").scalar() == "wal"
        assert connection.exec_driver_sql("PRAGMA busy_timeout").scalar() == 5000
        assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1


def test_every_new_connection_keeps_sqlite_pragmas(tmp_path: Path):
    database = Database(f"sqlite:///{tmp_path / 'wal.db'}")
    with database.engine.connect() as first:
        assert first.exec_driver_sql("PRAGMA journal_mode").scalar() == "wal"
    database.engine.dispose()
    with database.engine.connect() as second:
        assert second.exec_driver_sql("PRAGMA journal_mode").scalar() == "wal"
        assert second.exec_driver_sql("PRAGMA busy_timeout").scalar() == 5000
