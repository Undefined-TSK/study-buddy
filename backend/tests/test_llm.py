import json

import httpx
import pytest
from app.config import Settings
from app.errors import LlmNotConfigured, LlmRequestFailed
from app.llm.client import LlmClient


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
