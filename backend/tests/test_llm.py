import json

import httpx
import pytest
from app.config import Settings
from app.errors import LlmNotConfigured, LlmRequestFailed
from app.llm.client import LlmClient
from app.llm.tools import ToolRegistry, build_space_tools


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


def test_space_tools_expose_scoped_read_only_tools(tmp_path):
    from app.migrations import apply_migrations
    from app.models import Space, Topic
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    engine = create_engine(f"sqlite:///{tmp_path / 'tools.db'}")
    apply_migrations(engine)
    with Session(engine) as session:
        space = Space(id="space-1", name="高数")
        session.add(space)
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

        registry = build_space_tools(session=session, vector_store=None)
        names = registry.names()
        assert names == ["list_topics", "search_material"]
        assert all(not tool["function"]["name"].startswith("delete") for tool in registry.specs())

        result = registry.call("list_topics", {"space_id": "space-1"})
        assert result["topics"][0]["title"] == "定积分"
        assert result["topics"][0]["page_refs"] == [3]

        other = registry.call("list_topics", {"space_id": "space-2"})
        assert other["topics"] == []
