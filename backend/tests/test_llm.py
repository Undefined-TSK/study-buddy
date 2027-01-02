import json
from pathlib import Path

import httpx
import pytest
from app.config import Settings
from app.errors import (
    CrossSpaceAccess,
    LlmNotConfigured,
    LlmRequestFailed,
    RetrievalNotConfigured,
    SpaceNotFound,
)
from app.llm.client import LlmClient
from app.llm.tools import ToolRegistry, build_space_tools
from app.vector_store import MATERIAL_COLLECTION, VectorStore
from qdrant_client import models

TEST_DIMENSIONS = 8


def make_client(handler) -> LlmClient:
    return LlmClient(
        base_url="https://llm.example.test/v1",
        api_key="test-key",
        model="vision-test",
        transport=httpx.MockTransport(handler),
    )


def ok_body(payload: dict) -> httpx.Response:
    return httpx.Response(
        200,
        json={"choices": [{"message": {"content": json.dumps(payload)}}]},
    )


SCHEMA = {
    "type": "object",
    "properties": {"answer": {"type": "string"}},
    "required": ["answer"],
    "additionalProperties": False,
}


def test_complete_json_returns_parsed_object():
    client = make_client(lambda request: ok_body({"answer": "ok"}))
    result = client.complete_json(
        system="sys", user="hi", schema=SCHEMA, schema_name="demo"
    )
    assert result == {"answer": "ok"}


def test_response_format_fallback_keeps_schema_in_prompt():
    requests: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        requests.append(body)
        if "response_format" in body:
            return httpx.Response(400, text="response_format not supported")
        return ok_body({"answer": "fallback"})

    client = make_client(handler)
    result = client.complete_json(system="sys", user="hi", schema=SCHEMA)
    assert result == {"answer": "fallback"}
    assert len(requests) == 2
    assert "response_format" not in requests[1]
    assert "JSON Schema" in requests[1]["messages"][0]["content"]


def test_invalid_json_from_model_raises_typed_error():
    client = make_client(
        lambda request: httpx.Response(
            200, json={"choices": [{"message": {"content": "not json"}}]}
        )
    )
    with pytest.raises(LlmRequestFailed) as error:
        client.complete_json(system="sys", user="hi", schema=SCHEMA)
    assert error.value.code == "LLM_REQUEST_FAILED"


def test_server_error_raises_typed_error():
    client = make_client(lambda request: httpx.Response(500, text="boom"))
    with pytest.raises(LlmRequestFailed):
        client.complete_json(system="sys", user="hi", schema=SCHEMA)


def test_missing_configuration_raises_not_configured():
    settings = Settings(llm_base_url=None, llm_api_key=None)
    with pytest.raises(LlmNotConfigured):
        LlmClient.from_settings(settings)
    assert LlmClient.maybe_from_settings(settings) is None


def test_text_client_uses_text_model_and_reasoning_effort():
    captured: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(json.loads(request.content))
        return ok_body({"answer": "ok"})

    settings = Settings(
        llm_base_url="http://127.0.0.1:11434/v1",
        llm_api_key="ollama",
        llm_model="qwen3.5:9b",
        llm_reasoning_effort="none",
        llm_vision_model="qwen3-vl:8b-instruct",
    )
    client = LlmClient.from_settings(settings)
    client.transport = httpx.MockTransport(handler)
    assert client.model == "qwen3.5:9b"

    result = client.complete_json(system="sys", user="hi", schema=SCHEMA)

    assert result == {"answer": "ok"}
    assert captured[0]["model"] == "qwen3.5:9b"
    assert captured[0]["reasoning_effort"] == "none"
    assert captured[0]["temperature"] == 0


def test_per_call_reasoning_effort_overrides_client_default():
    captured: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(json.loads(request.content))
        return ok_body({"answer": "ok"})

    settings = Settings(
        llm_base_url="http://127.0.0.1:11434/v1",
        llm_api_key="ollama",
        llm_reasoning_effort="high",
    )
    client = LlmClient.from_settings(settings)
    client.transport = httpx.MockTransport(handler)
    client.complete_json(
        system="sys", user="hi", schema=SCHEMA, reasoning_effort="none"
    )
    assert captured[0]["reasoning_effort"] == "none"
    assert captured[0]["temperature"] == 0


def test_thinking_enabled_leaves_temperature_to_model_default():
    captured: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(json.loads(request.content))
        return ok_body({"answer": "ok"})

    settings = Settings(
        llm_base_url="http://127.0.0.1:11434/v1",
        llm_api_key="ollama",
        llm_reasoning_effort="high",
    )
    client = LlmClient.from_settings(settings)
    client.transport = httpx.MockTransport(handler)
    client.complete_json(system="sys", user="hi", schema=SCHEMA)
    assert captured[0]["reasoning_effort"] == "high"
    assert "temperature" not in captured[0]


def test_reasoning_effort_omitted_when_not_configured():
    captured: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(json.loads(request.content))
        return ok_body({"answer": "ok"})

    client = make_client(handler)
    client.complete_json(system="sys", user="hi", schema=SCHEMA)

    assert "reasoning_effort" not in captured[0]
    assert "temperature" not in captured[0]


def test_llm_model_config_reads_environment(monkeypatch):
    monkeypatch.setenv("LLM_MODEL", "qwen3.5:9b")
    monkeypatch.setenv("LLM_REASONING_EFFORT", "none")
    monkeypatch.setenv("LLM_VISION_MODEL", "qwen3-vl:8b-instruct")
    monkeypatch.setenv("LLM_VISION_REASONING_EFFORT", "none")
    settings = Settings()
    assert settings.llm_model == "qwen3.5:9b"
    assert settings.llm_reasoning_effort == "none"
    assert settings.llm_vision_model == "qwen3-vl:8b-instruct"
    assert settings.llm_vision_reasoning_effort == "none"


def test_tool_registry_rejects_duplicates_and_unknown_calls():
    registry = ToolRegistry()
    from app.llm.tools import ToolSpec

    spec = ToolSpec(
        name="ping",
        description="ping",
        parameters={"type": "object", "properties": {}, "additionalProperties": False},
        handler=lambda: "pong",
    )
    registry.register(spec)
    with pytest.raises(ValueError):
        registry.register(spec)
    assert registry.call("ping", {}) == "pong"
    with pytest.raises(KeyError):
        registry.call("missing", {})


class StubEmbedding:
    """注入边界：只替换真实的 FastEmbed 编码，检索链路其余部分都跑真实现。"""

    def __init__(self) -> None:
        self.calls: list[str] = []

    def embed_query(self, text: str) -> list[float]:
        self.calls.append(text)
        return [0.1] * TEST_DIMENSIONS


@pytest.fixture
def tools_env(tmp_path: Path):
    from app.migrations import apply_migrations
    from app.models import Space, Topic
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    engine = create_engine(f"sqlite:///{tmp_path / 'tools.db'}")
    apply_migrations(engine)
    session = Session(engine)
    session.add_all(
        [Space(id="space-1", name="高数"), Space(id="space-2", name="线代")]
    )
    session.add(
        Topic(
            id="topic-1",
            space_id="space-1",
            title="定积分",
            weight=80,
            source="local",
            page_refs=[3],
            document_ids=["doc-1"],
        )
    )
    session.commit()

    store = VectorStore(tmp_path / "qdrant", TEST_DIMENSIONS)
    store.client.upsert(
        collection_name=MATERIAL_COLLECTION,
        points=[
            models.PointStruct(
                id=1,
                vector=[0.1] * TEST_DIMENSIONS,
                payload={
                    "space_id": "space-1",
                    "document_id": "doc-1",
                    "page_start": 3,
                    "text": "定积分的定义是把曲边梯形拆成细条求和。",
                },
            ),
            models.PointStruct(
                id=2,
                vector=[0.1] * TEST_DIMENSIONS,
                payload={
                    "space_id": "space-2",
                    "document_id": "doc-9",
                    "page_start": 1,
                    "text": "矩阵的秩等于行阶梯形非零行数。",
                },
            ),
        ],
        wait=True,
    )
    try:
        yield session, store
    finally:
        store.close()
        session.close()


def test_search_material_runs_once_and_returns_hits_of_the_injected_space(tools_env):
    session, store = tools_env
    embedding = StubEmbedding()
    registry = build_space_tools(
        session=session, vector_store=store, space_id="space-1", embedding_service=embedding
    )

    result = registry.call("search_material", {"query": "定积分", "limit": 5})

    assert embedding.calls == ["定积分"]
    assert [hit["document_id"] for hit in result["hits"]] == ["doc-1"]
    assert result["hits"][0]["page"] == 3
    assert result["hits"][0]["text"].startswith("定积分")
    for tool in registry.specs():
        properties = tool["function"]["parameters"]["properties"]
        assert "space_id" not in properties, "空间不能由模型传参"


def test_list_topics_returns_only_current_space_topics(tools_env):
    session, store = tools_env
    registry = build_space_tools(
        session=session, vector_store=store, space_id="space-1", embedding_service=StubEmbedding()
    )

    result = registry.call("list_topics", {"limit": 10})

    assert [topic["title"] for topic in result["topics"]] == ["定积分"]
    assert result["topics"][0]["page_refs"] == [3]


def test_tools_reject_model_supplied_space_id(tools_env):
    session, store = tools_env
    registry = build_space_tools(
        session=session, vector_store=store, space_id="space-1", embedding_service=StubEmbedding()
    )

    with pytest.raises(CrossSpaceAccess) as error:
        registry.call("list_topics", {"space_id": "space-2"})
    assert error.value.code == "CROSS_SPACE_ACCESS"
    assert error.value.status_code == 403

    with pytest.raises(CrossSpaceAccess):
        registry.call("search_material", {"space_id": "space-2", "query": "矩阵"})


def test_search_material_reports_503_when_retrieval_dependency_missing(tools_env):
    session, store = tools_env

    # 嵌入服务缺失、向量库缺失两种降级形态都必须报 503（服务端未就绪），不是 500。
    for kwargs in (
        {"vector_store": store, "embedding_service": None},
        {"vector_store": None, "embedding_service": StubEmbedding()},
    ):
        registry = build_space_tools(session=session, space_id="space-1", **kwargs)
        with pytest.raises(RetrievalNotConfigured) as error:
            registry.call("search_material", {"query": "定积分"})
        assert error.value.code == "RETRIEVAL_NOT_CONFIGURED"
        assert error.value.status_code == 503


def test_tools_refuse_space_outside_the_request_context(tools_env):
    session, store = tools_env
    registry = build_space_tools(
        session=session,
        vector_store=store,
        space_id="space-missing",
        embedding_service=StubEmbedding(),
    )

    with pytest.raises(SpaceNotFound):
        registry.call("list_topics", {})
    with pytest.raises(SpaceNotFound):
        registry.call("search_material", {"query": "定积分"})
