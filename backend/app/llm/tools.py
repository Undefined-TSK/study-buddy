"""工具注册表：给大模型暴露的强类型工具（OpenAI tools 格式）。

原则：工具只暴露「空间内」的只读查询，写操作必须由用户显式触发，
避免模型自己改数据；空间由服务端按请求上下文注入（不是模型参数），
工具执行前再校验该空间确实存在，模型无从跨空间读取。
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from app.errors import CrossSpaceAccess, RetrievalNotConfigured, SpaceNotFound


@dataclass(slots=True)
class ToolSpec:
    name: str
    description: str
    parameters: dict[str, Any]
    handler: Callable[..., Any]
    is_write: bool = False

    def as_openai_tool(self) -> dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, ToolSpec] = {}

    def register(self, spec: ToolSpec) -> None:
        if spec.name in self._tools:
            raise ValueError(f"工具重复注册：{spec.name}")
        self._tools[spec.name] = spec

    def names(self) -> list[str]:
        return sorted(self._tools)

    def specs(self) -> list[dict[str, Any]]:
        return [tool.as_openai_tool() for tool in self._tools.values()]

    def call(self, name: str, arguments: dict[str, Any]) -> Any:
        tool = self._tools.get(name)
        if tool is None:
            raise KeyError(f"未注册的工具：{name}")
        return tool.handler(**arguments)


def build_space_tools(
    *,
    session,
    vector_store,
    space_id: str,
    embedding_service=None,
    limit_default: int = 6,
) -> ToolRegistry:
    """按请求上下文里的 `space_id` 构建工具集。

    `space_id` 是必填的服务端参数，不进模型可见的参数表；
    模型若自行塞 `space_id` 一律按越权拒绝。
    """
    from sqlalchemy import select

    from app.models import Space, Topic

    registry = ToolRegistry()

    def require_space() -> None:
        if session.get(Space, space_id) is None:
            raise SpaceNotFound(details={"space_id": space_id})

    def scoped(handler: Callable[..., dict]) -> Callable[..., dict]:
        def guarded(*, space_id: str | None = None, **arguments: Any) -> dict:
            if space_id is not None:
                raise CrossSpaceAccess(details={"requested_space_id": space_id})
            require_space()
            return handler(**arguments)

        return guarded

    def search_material(query: str, limit: int = limit_default) -> dict:
        from qdrant_client import models

        from app.vector_store import MATERIAL_COLLECTION

        if not query.strip():
            return {"hits": [], "note": "检索问题为空"}
        if embedding_service is None or vector_store is None:
            raise RetrievalNotConfigured()
        vector = embedding_service.embed_query(query)
        hits = vector_store.client.query_points(
            collection_name=MATERIAL_COLLECTION,
            query=vector,
            limit=max(1, min(limit, 20)),
            query_filter=models.Filter(
                must=[
                    models.FieldCondition(
                        key="space_id", match=models.MatchValue(value=space_id)
                    )
                ]
            ),
        ).points
        return {
            "hits": [
                {
                    "document_id": hit.payload.get("document_id"),
                    "page": hit.payload.get("page_start"),
                    "score": round(float(hit.score), 4),
                    "text": str(hit.payload.get("text", ""))[:400],
                }
                for hit in hits
            ]
        }

    def list_topics(limit: int = 20) -> dict:
        rows = session.scalars(
            select(Topic)
            .where(Topic.space_id == space_id)
            .order_by(Topic.weight.desc(), Topic.title)
            .limit(max(1, min(limit, 60)))
        ).all()
        return {
            "topics": [
                {
                    "id": row.id,
                    "title": row.title,
                    "weight": row.weight,
                    "page_refs": row.page_refs,
                }
                for row in rows
            ]
        }

    registry.register(
        ToolSpec(
            name="search_material",
            description="在当前空间内检索资料原文片段，返回页码与摘录，用于给出有出处的回答。",
            parameters={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "检索问题或关键词"},
                    "limit": {
                        "type": "integer",
                        "minimum": 1,
                        "maximum": 20,
                        "default": limit_default,
                    },
                },
                "required": ["query"],
                "additionalProperties": False,
            },
            handler=scoped(search_material),
        )
    )
    registry.register(
        ToolSpec(
            name="list_topics",
            description="列出该空间已归纳的考点及权重，用于安排复习优先级。",
            parameters={
                "type": "object",
                "properties": {
                    "limit": {"type": "integer", "minimum": 1, "maximum": 60, "default": 20},
                },
                "required": [],
                "additionalProperties": False,
            },
            handler=scoped(list_topics),
        )
    )
    return registry
