"""空间数据访问层：只做查询与持久化，不含业务判断。"""

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models import Space


def space_options():
    return (selectinload(Space.agent), selectinload(Space.documents))


class SpaceRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def list(self, limit: int, offset: int) -> tuple[list[Space], int]:
        total = self.session.scalar(select(func.count()).select_from(Space)) or 0
        items = self.session.scalars(
            select(Space)
            .options(*space_options())
            .order_by(Space.created_at, Space.id)
            .limit(limit)
            .offset(offset)
        ).all()
        return list(items), total

    def get(self, space_id: str) -> Space | None:
        return self.session.scalar(
            select(Space).where(Space.id == space_id).options(*space_options())
        )

    def exists_name(self, name: str, *, exclude_id: str | None = None) -> bool:
        statement = select(func.count()).select_from(Space).where(Space.name == name)
        if exclude_id is not None:
            statement = statement.where(Space.id != exclude_id)
        return bool(self.session.scalar(statement))

    def add(self, space: Space) -> Space:
        self.session.add(space)
        return space

    def delete(self, space: Space) -> None:
        self.session.delete(space)
