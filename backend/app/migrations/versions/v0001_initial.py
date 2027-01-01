"""初始结构：spaces / agents / documents。

用 SQLAlchemy 元数据建表，保证 ORM 与库结构同源；对已存在的表是幂等的。
"""

from sqlalchemy.engine import Connection

from app.models import Base

VERSION = "0001"
TITLE = "initial schema: spaces, agents, documents"


def up(connection: Connection) -> None:
    Base.metadata.create_all(connection)
