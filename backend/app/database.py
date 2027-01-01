from collections.abc import Generator

from fastapi import Request
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker


class Database:
    def __init__(self, database_url: str) -> None:
        self.engine = create_engine(
            database_url,
            connect_args={"check_same_thread": False}
            if database_url.startswith("sqlite")
            else {},
        )
        self.session_factory = sessionmaker(
            self.engine, class_=Session, expire_on_commit=False
        )
        if database_url.startswith("sqlite"):
            event.listen(self.engine, "connect", self._configure_sqlite)

    @staticmethod
    def _configure_sqlite(dbapi_connection, _connection_record) -> None:
        """每个连接都要设：外键约束、WAL 日志、5 秒忙等。

        WAL 让读写不互相阻塞，busy_timeout 让并发写等锁而不是立刻抛
        database is locked；两者都是 PRD 第 11 节声明的 SQLite 前提。
        """
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA busy_timeout=5000")
        cursor.close()


def get_db(request: Request) -> Generator[Session]:
    with request.app.state.database.session_factory() as session:
        yield session
