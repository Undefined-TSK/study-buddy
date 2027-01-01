"""练习数据链：会话、作答条目、错题本、掌握度、抽背卡。"""

from sqlalchemy.engine import Connection

from app.models import Base

VERSION = "0004"
TITLE = "practice sessions, items, errors, mastery, review cards"


def up(connection: Connection) -> None:
    Base.metadata.create_all(connection)
