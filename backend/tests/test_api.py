import json
import logging
import threading
import time
from pathlib import Path
from uuid import UUID

import pytest
from app.config import Settings
from app.errors import register_error_handlers
from app.ingestion import IngestionCancelled
from app.main import create_app
from app.models import Agent, Document, Space
from fastapi import FastAPI
from fastapi.testclient import TestClient
from qdrant_client import models
from sqlalchemy import func, select

PDF_CONTENT = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n%%EOF\n"
TEST_DIMENSIONS = 8


def build_settings(tmp_path: Path, **overrides) -> Settings:
    defaults = {
        "database_url": f"sqlite:///{tmp_path / 'test.db'}",
        "storage_dir": tmp_path / "storage",
        "qdrant_path": tmp_path / "qdrant",
        "vector_dimensions": TEST_DIMENSIONS,
        "auto_ingest": False,
        "env": "dev",
    }
    defaults.update(overrides)
    return Settings(**defaults)


@pytest.fixture
def client(tmp_path: Path):
    with TestClient(create_app(build_settings(tmp_path))) as test_client:
        yield test_client


def create_space(client: TestClient, name: str = "高等数学") -> dict:
    response = client.post("/api/spaces", json={"name": name})
    assert response.status_code == 201, response.text
    return response.json()


def upload_pdf(
    client: TestClient, space_id: str, filename: str = "chapter1.pdf"
) -> dict:
    response = client.post(
        f"/api/spaces/{space_id}/documents",
        files={"file": (filename, PDF_CONTENT, "application/pdf")},
    )
    assert response.status_code == 201, response.text
    return response.json()


def error_code(response) -> str:
    return response.json()["error"]["code"]


def test_health_reports_env_version_and_vector_stores(client: TestClient):
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["env"] == "dev"
    assert body["version"]
    assert body["vector_stores"] == {"material": "ready", "space_profile": "ready"}


def test_space_creation_creates_one_agent_and_trims_name(client: TestClient):
    response = client.post("/api/spaces", json={"name": "  高等数学  "})
    assert response.status_code == 201
    space = response.json()
    assert space["name"] == "高等数学"
    assert UUID(space["id"])
    assert space["document_count"] == 0
    assert space["agent"]["space_id"] == space["id"]
    assert space["agent"]["display_name"] == "高等数学"
    assert space["agent"]["config"] == {}
    assert UUID(space["agent"]["id"])

    listed = client.get("/api/spaces").json()
    assert listed["total"] == 1
    assert listed["limit"] == 20
    assert listed["offset"] == 0
    assert [item["id"] for item in listed["items"]] == [space["id"]]


def test_duplicate_space_name_is_blocked_with_conflict_code(client: TestClient):
    create_space(client, "线性代数")
    response = client.post("/api/spaces", json={"name": "线性代数"})
    assert response.status_code == 409
    assert error_code(response) == "SPACE_NAME_TAKEN"
    assert client.get("/api/spaces").json()["total"] == 1


def test_rename_preserves_agent_identity_and_rejects_taken_name(client: TestClient):
    space = create_space(client)
    other = create_space(client, "大学物理")
    original_agent = space["agent"]

    response = client.patch(f"/api/spaces/{space['id']}", json={"name": "  线性代数  "})
    assert response.status_code == 200
    renamed = response.json()
    assert renamed["name"] == "线性代数"
    assert renamed["agent"]["display_name"] == "线性代数"
    assert renamed["agent"]["id"] == original_agent["id"]
    assert renamed["agent"]["config"] == original_agent["config"]
    assert renamed["agent"]["created_at"] == original_agent["created_at"]

    conflict = client.patch(
        f"/api/spaces/{other['id']}", json={"name": "线性代数"}
    )
    assert conflict.status_code == 409
    assert error_code(conflict) == "SPACE_NAME_TAKEN"


def test_agent_rename_is_independent_and_survives_space_rename(client: TestClient):
    space = create_space(client)
    other = create_space(client, "大学物理")
    original_agent = space["agent"]
    assert original_agent["display_name"] == space["name"]

    response = client.patch(
        f"/api/spaces/{space['id']}/agent", json={"display_name": "  小高  "}
    )
    assert response.status_code == 200
    renamed_agent = response.json()
    assert renamed_agent["display_name"] == "小高"
    assert renamed_agent["id"] == original_agent["id"]
    assert renamed_agent["config"] == original_agent["config"]
    assert renamed_agent["created_at"] == original_agent["created_at"]
    assert client.get(f"/api/spaces/{space['id']}").json()["name"] == space["name"]
    assert client.get(f"/api/spaces/{other['id']}").json()["agent"]["display_name"] == "大学物理"

    space_renamed = client.patch(
        f"/api/spaces/{space['id']}", json={"name": "线性代数"}
    )
    assert space_renamed.status_code == 200
    body = space_renamed.json()
    assert body["name"] == "线性代数"
    assert body["agent"]["display_name"] == "小高"

    missing = client.patch(
        "/api/spaces/00000000-0000-4000-8000-000000000000/agent",
        json={"display_name": "不存在的智能体"},
    )
    assert missing.status_code == 404
    assert error_code(missing) == "SPACE_NOT_FOUND"

    blank = client.patch(
        f"/api/spaces/{space['id']}/agent", json={"display_name": "   "}
    )
    assert blank.status_code == 422
    assert error_code(blank) == "VALIDATION_ERROR"


def test_delete_rejects_incorrect_confirmation(client: TestClient):
    space = create_space(client)
    response = client.request(
        "DELETE",
        f"/api/spaces/{space['id']}",
        json={"confirm_name": "错误名称"},
    )
    assert response.status_code == 400
    assert error_code(response) == "SPACE_NAME_MISMATCH"
    assert client.get(f"/api/spaces/{space['id']}").status_code == 200


def test_missing_space_and_document_return_typed_errors(client: TestClient):
    missing = client.get("/api/spaces/does-not-exist")
    assert missing.status_code == 404
    assert error_code(missing) == "SPACE_NOT_FOUND"
    assert missing.json()["error"]["message"]

    missing_document = client.get("/api/documents/does-not-exist")
    assert missing_document.status_code == 404
    assert error_code(missing_document) == "DOCUMENT_NOT_FOUND"


def test_validation_errors_use_unified_envelope(client: TestClient):
    response = client.post("/api/spaces", json={"name": ""})
    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "VALIDATION_ERROR"
    fields = body["error"]["details"]["fields"]
    assert fields and fields[0]["field"].endswith("name")


def test_correct_delete_cascades_database_files_and_both_vector_collections(
    client: TestClient, tmp_path: Path
):
    space = create_space(client)
    other_space = create_space(client, "大学物理")
    document = upload_pdf(client, space["id"])
    vector_store = client.app.state.vector_store
    vector_store.client.upsert(
        collection_name="material_vectors",
        points=[
            models.PointStruct(
                id=1,
                vector=[0.1] * TEST_DIMENSIONS,
                payload={"space_id": space["id"], "document_id": document["id"]},
            ),
            models.PointStruct(
                id=2,
                vector=[0.2] * TEST_DIMENSIONS,
                payload={"space_id": other_space["id"]},
            ),
        ],
    )
    vector_store.client.upsert(
        collection_name="space_profile_vectors",
        points=[
            models.PointStruct(
                id=3, vector=[0.3] * TEST_DIMENSIONS, payload={"space_id": space["id"]}
            )
        ],
    )
    document_path = (
        tmp_path / "storage" / "spaces" / space["id"] / f"{document['id']}.pdf"
    )
    assert document_path.is_file()

    response = client.request(
        "DELETE",
        f"/api/spaces/{space['id']}",
        json={"confirm_name": space["name"]},
    )
    assert response.status_code == 204
    assert not document_path.exists()
    assert client.get(f"/api/spaces/{space['id']}").status_code == 404
    assert client.get(f"/api/documents/{document['id']}/content").status_code == 404
    assert vector_store.client.retrieve("material_vectors", ids=[1]) == []
    assert vector_store.client.retrieve("space_profile_vectors", ids=[3]) == []
    assert len(vector_store.client.retrieve("material_vectors", ids=[2])) == 1

    with client.app.state.database.session_factory() as session:
        assert session.scalar(select(func.count()).select_from(Space)) == 1
        assert session.scalar(select(func.count()).select_from(Agent)) == 1
        assert session.scalar(select(func.count()).select_from(Document)) == 0


@pytest.mark.parametrize("target", ["space", "document"])
def test_delete_while_parsing_cancels_worker_without_residue(
    tmp_path: Path, monkeypatch, target: str
):
    started = threading.Event()
    release = threading.Event()
    worker_done = threading.Event()
    holder: dict = {}

    def blocking_ingest(path, space_id, document_id, **kwargs):
        started.set()
        try:
            with path.open("rb"):
                release.wait(10)
                parsed_dir = tmp_path / "storage" / "parsed" / document_id
                parsed_dir.mkdir(parents=True, exist_ok=True)
                (parsed_dir / "manifest.json").write_text("{}", encoding="utf-8")
                holder["vector_store"].client.upsert(
                    collection_name="material_vectors",
                    points=[
                        models.PointStruct(
                            id=77,
                            vector=[0.5] * TEST_DIMENSIONS,
                            payload={"space_id": space_id, "document_id": document_id},
                        )
                    ],
                )
                holder["cancelled_seen"] = bool(kwargs["is_cancelled"]())
                if target == "document" and holder["cancelled_seen"]:
                    raise IngestionCancelled()
        finally:
            release.set()
            worker_done.set()
        return {
            "status": "ready",
            "page_count": 1,
            "risk_pages": [],
            "chunk_count": 1,
            "vector_count": 1,
        }

    monkeypatch.setattr(
        "app.services.ingestion_queue.ingest_document", blocking_ingest
    )
    with TestClient(create_app(build_settings(tmp_path, auto_ingest=True))) as client:
        holder["vector_store"] = client.app.state.vector_store
        space = create_space(client)
        document = upload_pdf(client, space["id"])
        assert started.wait(5), "后台解析未启动"

        try:
            if target == "space":
                response = client.request(
                    "DELETE",
                    f"/api/spaces/{space['id']}",
                    json={"confirm_name": space["name"]},
                )
            else:
                response = client.delete(f"/api/documents/{document['id']}")
        finally:
            release.set()
        assert response.status_code == 204
        assert worker_done.wait(5), "后台解析未退出"

        parsed_dir = tmp_path / "storage" / "parsed" / document["id"]
        space_directory = tmp_path / "storage" / "spaces" / space["id"]
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline and (
            parsed_dir.exists()
            or space_directory.exists()
            or holder["vector_store"].client.retrieve("material_vectors", ids=[77])
        ):
            time.sleep(0.05)

        assert holder["cancelled_seen"] is True
        assert not parsed_dir.exists()
        assert holder["vector_store"].client.retrieve("material_vectors", ids=[77]) == []
        if target == "space":
            assert not space_directory.exists()
            assert client.get(f"/api/spaces/{space['id']}").status_code == 404
        else:
            assert not space_directory.joinpath(f"{document['id']}.pdf").exists()
            assert client.get(f"/api/spaces/{space['id']}").status_code == 200
            assert client.get(f"/api/documents/{document['id']}").status_code == 404


def test_delete_space_leaves_no_parsed_residue(
    client: TestClient, tmp_path: Path
):
    """回归：删空间要连带清掉每个文档的 storage/parsed/<document_id>，不留孤儿目录。"""
    space = create_space(client)
    kept_space = create_space(client, "大学物理")
    removed = upload_pdf(client, space["id"])
    kept = upload_pdf(client, kept_space["id"], "chapter2.pdf")
    parsed_root = tmp_path / "storage" / "parsed"
    for document in (removed, kept):
        directory = parsed_root / document["id"]
        (directory / "pages").mkdir(parents=True)
        (directory / "manifest.json").write_text("{}", encoding="utf-8")
        (directory / "pages" / "1.png").write_bytes(b"png")
    assert (parsed_root / removed["id"]).is_dir()

    response = client.request(
        "DELETE",
        f"/api/spaces/{space['id']}",
        json={"confirm_name": space["name"]},
    )
    assert response.status_code == 204
    assert not (parsed_root / removed["id"]).exists()
    # 未删除空间的解析产物不能被误清
    assert (parsed_root / kept["id"] / "manifest.json").is_file()
    assert (parsed_root / kept["id"] / "pages" / "1.png").is_file()


@pytest.mark.parametrize(
    ("filename", "mime_type", "content", "code", "status"),
    [
        ("notes.txt", "application/pdf", PDF_CONTENT, "UNSUPPORTED_MEDIA_TYPE", 415),
        ("notes.pdf", "text/plain", PDF_CONTENT, "UNSUPPORTED_MEDIA_TYPE", 415),
        ("fake.pdf", "application/pdf", b"not a pdf", "INVALID_PDF", 400),
    ],
)
def test_non_pdf_uploads_are_rejected(
    client: TestClient,
    filename: str,
    mime_type: str,
    content: bytes,
    code: str,
    status: int,
):
    space = create_space(client)
    response = client.post(
        f"/api/spaces/{space['id']}/documents",
        files={"file": (filename, content, mime_type)},
    )
    assert response.status_code == status
    assert error_code(response) == code
    assert client.get(f"/api/spaces/{space['id']}/documents").json()["items"] == []


def test_oversized_upload_is_rejected(tmp_path: Path):
    with TestClient(
        create_app(build_settings(tmp_path, max_document_size_bytes=64))
    ) as client:
        space = create_space(client)
        response = client.post(
            f"/api/spaces/{space['id']}/documents",
            files={"file": ("big.pdf", b"%PDF" + b"0" * 200, "application/pdf")},
        )
        assert response.status_code == 413
        assert error_code(response) == "FILE_TOO_LARGE"
        assert client.get(f"/api/spaces/{space['id']}/documents").json()["total"] == 0


def test_document_lists_are_isolated_and_paginated(client: TestClient):
    math_space = create_space(client, "数学")
    physics_space = create_space(client, "物理")
    math_document = upload_pdf(client, math_space["id"], "math.pdf")
    physics_document = upload_pdf(client, physics_space["id"], "physics.pdf")
    upload_pdf(client, math_space["id"], "math2.pdf")

    math_documents = client.get(
        f"/api/spaces/{math_space['id']}/documents", params={"limit": 1}
    ).json()
    assert math_documents["total"] == 2
    assert math_documents["limit"] == 1
    assert len(math_documents["items"]) == 1
    assert math_documents["items"][0]["id"] == math_document["id"]

    second_page = client.get(
        f"/api/spaces/{math_space['id']}/documents", params={"limit": 1, "offset": 1}
    ).json()
    assert len(second_page["items"]) == 1
    assert second_page["items"][0]["id"] != math_document["id"]

    physics_documents = client.get(
        f"/api/spaces/{physics_space['id']}/documents"
    ).json()
    assert [item["id"] for item in physics_documents["items"]] == [
        physics_document["id"]
    ]
    assert physics_documents["items"][0]["space_id"] == physics_space["id"]


def test_duplicate_document_name_in_same_space_is_blocked(client: TestClient):
    space = create_space(client)
    upload_pdf(client, space["id"], "chapter1.pdf")
    response = client.post(
        f"/api/spaces/{space['id']}/documents",
        files={"file": ("chapter1.pdf", PDF_CONTENT, "application/pdf")},
    )
    assert response.status_code == 409
    assert error_code(response) == "DOCUMENT_NAME_TAKEN"


def test_ingestion_report_exposes_risk_page_details(client: TestClient, tmp_path: Path):
    space = create_space(client)
    document = upload_pdf(client, space["id"])
    manifest_dir = tmp_path / "storage" / "parsed" / document["id"]
    manifest_dir.mkdir(parents=True)
    manifest = {
        "parser_name": "pymupdf-native-blocks",
        "parser_version": 1,
        "generated_at": "2027-01-01T08:00:00Z",
        "page_count": 2,
        "status_counts": {"ready_text": 1, "needs_advanced_parse": 1},
        "risk_pages": [2],
        "chunk_count": 1,
        "pages": [
            {"page_number": 1, "status": "ready_text", "reasons": []},
            {
                "page_number": 2,
                "status": "needs_advanced_parse",
                "reasons": ["bad_character_ratio_exceeded", "private_use_area"],
            },
        ],
        "warnings": [],
    }
    (manifest_dir / "manifest.json").write_text(
        json.dumps(manifest), encoding="utf-8"
    )

    report = client.get(f"/api/documents/{document['id']}/ingestion")
    assert report.status_code == 200
    body = report.json()
    assert body["risk_pages"] == [2]
    assert body["risk_page_details"] == [
        {
            "page_number": 2,
            "status": "needs_advanced_parse",
            "reasons": ["bad_character_ratio_exceeded", "private_use_area"],
        }
    ]


def test_document_rename_content_reparse_and_delete(
    client: TestClient, tmp_path: Path
):
    space = create_space(client)
    document = upload_pdf(client, space["id"])
    assert document["name"] == "chapter1"
    assert document["original_filename"] == "chapter1.pdf"
    assert document["mime_type"] == "application/pdf"
    assert document["size_bytes"] == len(PDF_CONTENT)
    assert document["status"] == "stored"
    assert document["page_count"] == 0
    assert document["risk_page_count"] == 0

    renamed = client.patch(
        f"/api/documents/{document['id']}", json={"name": "  第一章  "}
    )
    assert renamed.status_code == 200
    assert renamed.json()["name"] == "第一章"
    assert renamed.json()["original_filename"] == "chapter1.pdf"

    content = client.get(f"/api/documents/{document['id']}/content")
    assert content.status_code == 200
    assert content.headers["content-type"] == "application/pdf"
    assert content.content == PDF_CONTENT

    report = client.get(f"/api/documents/{document['id']}/ingestion")
    assert report.status_code == 200
    assert report.json()["status"] == "stored"
    assert report.json()["chunk_count"] == 0
    assert report.json()["risk_page_details"] == []

    review = client.get(f"/api/documents/{document['id']}/review/1")
    assert review.status_code == 404
    assert error_code(review) == "REVIEW_PAGE_NOT_FOUND"

    reparse = client.post(f"/api/documents/{document['id']}/reparse")
    assert reparse.status_code == 202
    assert reparse.json()["status"] == "stored"

    vector_store = client.app.state.vector_store
    vector_store.client.upsert(
        collection_name="material_vectors",
        points=[
            models.PointStruct(
                id=9,
                vector=[0.5] * TEST_DIMENSIONS,
                payload={"space_id": space["id"], "document_id": document["id"]},
            )
        ],
    )
    document_path = (
        tmp_path / "storage" / "spaces" / space["id"] / f"{document['id']}.pdf"
    )
    response = client.delete(f"/api/documents/{document['id']}")
    assert response.status_code == 204
    assert not document_path.exists()
    assert vector_store.client.retrieve("material_vectors", ids=[9]) == []
    assert client.get(f"/api/spaces/{space['id']}/documents").json()["items"] == []


def test_unexpected_error_returns_envelope_and_logs_traceback(caplog):
    app = FastAPI()
    register_error_handlers(app)

    @app.get("/api/boom")
    def boom() -> None:
        raise RuntimeError("模拟未处理异常")

    with (
        TestClient(app, raise_server_exceptions=False) as test_client,
        caplog.at_level(logging.ERROR),
    ):
        response = test_client.get("/api/boom")

    assert response.status_code == 500
    body = response.json()["error"]
    assert body["code"] == "INTERNAL_ERROR"
    assert body["message"] == "服务器内部错误，请稍后重试。"
    assert body["details"] is None, "500 响应不得回传异常类名等内部信息"
    assert "RuntimeError" not in response.text
    assert any(record.exc_info for record in caplog.records), "500 必须带堆栈落日志"
    assert "RuntimeError" in caplog.text
