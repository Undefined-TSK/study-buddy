"""学习能力表：空间画像、考点、每日复习清单。

`create_all` 只创建尚不存在的表，对已有库是幂等的。
"""

from sqlalchemy.engine import Connection

from app.models import Base

VERSION = "0003"
TITLE = "space profile, topics, study tasks"


def up(connection: Connection) -> None:
    Base.metadata.create_all(connection)
