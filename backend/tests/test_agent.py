import json
from pathlib import Path

import httpx
import pytest
from app.config import Settings
from app.errors import LlmNotConfigured, SpaceNotFound
from app.llm.client import LlmClient
from app.main import create_app
from app.migrations import apply_migrations
from app.models import Document, Space
from app.schemas import AgentAskRequest
from app.services.agent_service import AgentService
from app.vector_store import MATERIAL_COLLECTION, VectorStore
from fastapi.testclient import TestClient
from qdrant_client import models
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

TEST_DIMENSIONS = 8


class StubEmbedding:
    """注入边界：只替换真实的 FastEmbed 编码，检索链路其余部分跑真实现。"""

    def __init__(self) -> None:
        self.calls: list[str] = []

    def embed_query(self, text: str) -> list[float]:
        self.calls.append(text)
        return [0.1] * TEST_DIMENSIONS


def make_llm(payload: dict, captured: list[dict] | None = None) -> LlmClient:
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        if captured is not None:
            captured.append(body)
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(payload, ensure_ascii=False)
                        }
                    }
                ]
            },
        )

    return LlmClient(
        base_url="https://llm.example.test/v1",
        api_key="test-key",
        model="qwen3.5:9b",
        transport=httpx.MockTransport(handler),
    )


@pytest.fixture
def agent_env(tmp_path: Path):
    engine = create_engine(f"sqlite:///{tmp_path / 'agent.db'}")
    apply_migrations(engine)
    session = Session(engine)
    session.add_all(
        [
            Space(id="space-1", name="高数"),
            Space(id="space-2", name="线代"),
            Space(id="space-empty", name="空空间"),
        ]
    )
    session.add_all(
        [
            Document(
                id="doc-1",
                space_id="space-1",
                name="定积分讲义",
                original_filename="calc.pdf",
                mime_type="application/pdf",
                size_bytes=10,
                status="ready",
            ),
            Document(
                id="doc-9",
                space_id="space-2",
                name="线代讲义",
                original_filename="linear.pdf",
                mime_type="application/pdf",
                size_bytes=10,
                status="ready",
            ),
        ]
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
                    "text": "定积分的定义是把曲边梯形\n拆成细条后求和，再取极限。",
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


def test_agent_ask_retrieves_space_material_and_keeps_verified_citations(agent_env):
    session, store = agent_env
    captured: list[dict] = []
    embedding = StubEmbedding()
    client = make_llm(
        {
            "answer": "定积分是把曲边梯形拆成细条求和再取极限，见第 3 页。",
            "citations": [
                {
                    "page": 3,
                    "excerpt": "定积分的定义是把曲边梯形 拆成细条后求和，再取极限。",
                }
            ],
        },
        captured,
    )
    service = AgentService(
        session,
        Settings(llm_base_url=None, llm_api_key=None),
        store,
        embedding,
        llm_client=client,
    )

    result = service.ask("space-1", AgentAskRequest(message="  定积分怎么定义？  "))

    assert result.answer.startswith("定积分")
    assert len(result.citations) == 1
    citation = result.citations[0]
    assert citation.document_id == "doc-1"
    assert citation.document_name == "定积分讲义"
    assert citation.page == 3
    assert "曲边梯形" in citation.excerpt
    assert result.warnings == []
    assert embedding.calls == ["定积分怎么定义？"]

    request = captured[0]
    assert request["model"] == "qwen3.5:9b"
    assert request["response_format"]["json_schema"]["name"] == "agent_answer"
    user_prompt = request["messages"][1]["content"]
    assert "定积分怎么定义？" in user_prompt
    assert "定积分的定义是把曲边梯形" in user_prompt
    assert "矩阵的秩" not in user_prompt


def test_agent_ask_filters_unverifiable_citations_and_warns(agent_env):
    session, store = agent_env
    client = make_llm(
        {
            "answer": "定积分是求和后取极限。",
            "citations": [
                {
                    "page": 3,
                    "excerpt": "定积分的定义是把曲边梯形 拆成细条后求和，再取极限。",
                },
                {"page": 3, "excerpt": "模型编造的一句原文"},
                {"page": 99, "excerpt": "定积分的定义是把曲边梯形"},
            ],
        }
    )
    service = AgentService(
        session,
        Settings(llm_base_url=None, llm_api_key=None),
        store,
        StubEmbedding(),
        llm_client=client,
    )

    result = service.ask("space-1", AgentAskRequest(message="定积分"))

    assert len(result.citations) == 1
    assert result.warnings == ["已过滤 2 条无法在检索片段中核对的引用。"]


def test_agent_ask_returns_guidance_when_no_material_hits(agent_env):
    session, store = agent_env
    service = AgentService(
        session,
        Settings(llm_base_url=None, llm_api_key=None),
        store,
        StubEmbedding(),
    )

    result = service.ask("space-empty", AgentAskRequest(message="定积分"))

    assert "还没有可检索的资料片段" in result.answer
    assert result.citations == []
    assert result.warnings == ["未检索到资料片段，未调用大模型。"]


def test_agent_ask_requires_llm_when_hits_exist(agent_env):
    session, store = agent_env
    service = AgentService(
        session,
        Settings(llm_base_url=None, llm_api_key=None),
        store,
        StubEmbedding(),
    )

    with pytest.raises(LlmNotConfigured):
        service.ask("space-1", AgentAskRequest(message="定积分"))


def test_agent_ask_rejects_missing_space(agent_env):
    session, store = agent_env
    service = AgentService(
        session,
        Settings(llm_base_url=None, llm_api_key=None),
        store,
        StubEmbedding(),
    )

    with pytest.raises(SpaceNotFound):
        service.ask("space-missing", AgentAskRequest(message="定积分"))


def test_agent_ask_route_validates_and_returns_typed_errors(tmp_path: Path):
    settings = Settings(
        database_url=f"sqlite:///{tmp_path / 'route.db'}",
        storage_dir=tmp_path / "storage",
        qdrant_path=tmp_path / "qdrant",
        vector_dimensions=TEST_DIMENSIONS,
        auto_ingest=False,
        env="dev",
    )
    with TestClient(create_app(settings)) as client:
        blank = client.post(
            "/api/spaces/space-missing/agent/ask", json={"message": "   "}
        )
        assert blank.status_code == 422
        assert blank.json()["error"]["code"] == "VALIDATION_ERROR"

        missing = client.post(
            "/api/spaces/space-missing/agent/ask", json={"message": "定积分"}
        )
        assert missing.status_code == 404
        assert missing.json()["error"]["code"] == "SPACE_NOT_FOUND"
