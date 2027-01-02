"""空间业务逻辑：事务边界、唯一性翻译、级联清理编排。"""

from pathlib import Path

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.errors import SpaceNameMismatch, SpaceNameTaken, SpaceNotFound
from app.models import Agent, Space
from app.repositories.spaces import SpaceRepository
from app.schemas import Page, PaginationQuery, SpaceResponse
from app.services.storage import parsed_dir, remove_tree, space_dir


class SpaceService:
    def __init__(
        self,
        session: Session,
        storage_dir: Path,
        vector_store,
        *,
        ingestion_queue=None,
    ) -> None:
        self.session = session
        self.storage_dir = Path(storage_dir)
        self.vector_store = vector_store
        self.ingestion_queue = ingestion_queue
        self.spaces = SpaceRepository(session)

    def list(self, pagination: PaginationQuery) -> Page[SpaceResponse]:
        items, total = self.spaces.list(pagination.limit, pagination.offset)
        return Page[SpaceResponse](
            items=[SpaceResponse.model_validate(item) for item in items],
            total=total,
            limit=pagination.limit,
            offset=pagination.offset,
        )

    def get(self, space_id: str) -> Space:
        space = self.spaces.get(space_id)
        if space is None:
            raise SpaceNotFound()
        return space

    def create(self, name: str) -> Space:
        if self.spaces.exists_name(name):
            raise SpaceNameTaken()
        space = Space(name=name)
        space.agent = Agent(display_name=name, config={})
        self.spaces.add(space)
        self._commit_unique(name)
        return self.get(space.id)

    def rename(self, space_id: str, name: str) -> Space:
        space = self.get(space_id)
        if self.spaces.exists_name(name, exclude_id=space_id):
            raise SpaceNameTaken()
        # 智能体若尚未单独改名（仍与旧空间名一致），跟随空间改名；已自定义的名称保持不变。
        if space.agent.display_name == space.name:
            space.agent.display_name = name
        space.name = name
        self._commit_unique(name)
        return self.get(space_id)

    def rename_agent(self, space_id: str, display_name: str) -> Agent:
        space = self.get(space_id)
        space.agent.display_name = display_name
        self.session.commit()
        return space.agent

    def delete(self, space_id: str, confirm_name: str) -> None:
        space = self.get(space_id)
        if confirm_name != space.name:
            raise SpaceNameMismatch()
        directory = space_dir(self.storage_dir, space_id)
        # 解析产物按 document_id 平铺在 storage/parsed 下，不随空间目录消失，
        # 提交前先取快照，避免删除后拿不到文档列表而漏清。
        document_ids = [document.id for document in space.documents]
        self.spaces.delete(space)
        self.session.commit()
        # 记录已提交后再取消解析任务并清理外部资源：向量与文件清理失败不影响一致性，可重跑。
        # 解析中的文件可能被 Worker 占用，删除交由 Worker 退出后补偿清理。
        if self.ingestion_queue is not None:
            for document_id in document_ids:
                self.ingestion_queue.cancel(document_id)
        self.vector_store.delete_space_points(space_id)
        remove_tree(directory)
        for document_id in document_ids:
            remove_tree(parsed_dir(self.storage_dir, document_id))

    def _commit_unique(self, name: str) -> None:
        try:
            self.session.commit()
        except IntegrityError as error:
            self.session.rollback()
            raise SpaceNameTaken(
                details={"name": name}, status_code=409
            ) from error
