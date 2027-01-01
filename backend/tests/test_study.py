import json
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

import pytest
from app.config import Settings
from app.main import create_app
from fastapi.testclient import TestClient


def build_settings(tmp_path: Path) -> Settings:
    return Settings(
        database_url=f"sqlite:///{tmp_path / 'test.db'}",
        storage_dir=tmp_path / "storage",
        qdrant_path=tmp_path / "qdrant",
        vector_dimensions=8,
        auto_ingest=False,
        env="dev",
    )


@pytest.fixture
def client(tmp_path: Path):
    with TestClient(create_app(build_settings(tmp_path))) as test_client:
        yield test_client


def create_space(client: TestClient, name: str = "高等数学") -> dict:
    response = client.post("/api/spaces", json={"name": name})
    assert response.status_code == 201, response.text
    return response.json()


def write_chunks(
    storage: Path, document_id: str, space_id: str, texts: list[str]
) -> None:
    directory = storage / "parsed" / document_id
    directory.mkdir(parents=True, exist_ok=True)
    records = []
    for index, text in enumerate(texts, start=1):
        records.append(
            {
                "space_id": space_id,
                "document_id": document_id,
                "chunk_id": str(uuid5(NAMESPACE_URL, f"{document_id}:{index}")),
                "page_start": index,
                "page_end": index,
                "text": text,
                "source_sha256": "sha-test",
                "parser": "test",
                "parser_version": "1",
            }
        )
    (directory / "chunks.jsonl").write_text(
        "\n".join(json.dumps(item, ensure_ascii=False) for item in records) + "\n",
        encoding="utf-8",
    )


def test_profile_defaults_and_update_roundtrip(client: TestClient):
    space = create_space(client)
    initial = client.get(f"/api/spaces/{space['id']}/profile")
    assert initial.status_code == 200
    body = initial.json()
    assert body["space_id"] == space["id"]
    assert body["daily_minutes"] == 60
    assert body["self_level"] == "unknown"
    assert body["weak_topic_ids"] == []
    assert body["exam_date"] is None

    updated = client.put(
        f"/api/spaces/{space['id']}/profile",
        json={
            "exam_date": "2027-01-10",
            "daily_minutes": 120,
            "self_level": "weak",
            "weak_topic_ids": ["topic-1", "topic-1", "topic-2"],
            "notes": "极限与连续比较薄",
        },
    )
    assert updated.status_code == 200
    payload = updated.json()
    assert payload["daily_minutes"] == 120
    assert payload["exam_date"] == "2027-01-10"
    assert payload["self_level"] == "weak"
    assert payload["weak_topic_ids"] == ["topic-1", "topic-2"]
    assert payload["notes"] == "极限与连续比较薄"

    reread = client.get(f"/api/spaces/{space['id']}/profile").json()
    assert reread["daily_minutes"] == 120
    assert reread["weak_topic_ids"] == ["topic-1", "topic-2"]


def test_topic_analysis_requires_chunks(client: TestClient):
    space = create_space(client)
    response = client.post(
        f"/api/spaces/{space['id']}/topics/analyze", json={"max_topics": 10}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["created"] == 0
    assert body["total"] == 0
    assert body["warnings"]


def test_topic_analysis_extracts_headings_and_is_idempotent(
    client: TestClient, tmp_path: Path
):
    space = create_space(client)
    storage = tmp_path / "storage"
    write_chunks(
        storage,
        "doc-a",
        space["id"],
        [
            "5.1 定积分的概念\n定积分是黎曼和的极限。",
            "5.1 定积分的概念\n该定义用于计算曲边梯形面积。",
            "5.3 定积分基本公式\n牛顿-莱布尼茨公式把定积分与原函数联系起来。",
            "定理 微积分基本定理\n若函数连续，则变上限积分可导。",
        ],
    )

    first = client.post(
        f"/api/spaces/{space['id']}/topics/analyze", json={"max_topics": 10}
    ).json()
    assert first["created"] == 3
    assert first["updated"] == 0
    assert first["source"] == "local"
    assert first["total"] == 3

    second = client.post(
        f"/api/spaces/{space['id']}/topics/analyze", json={"max_topics": 10}
    ).json()
    assert second["created"] == 0
    assert second["updated"] == 3

    listed = client.get(f"/api/spaces/{space['id']}/topics").json()
    assert listed["total"] == 3
    titles = [item["title"] for item in listed["items"]]
    assert "定积分的概念" in titles
    weights = [item["weight"] for item in listed["items"]]
    assert weights == sorted(weights, reverse=True)
    integral = next(item for item in listed["items"] if item["title"] == "定积分的概念")
    assert integral["weight"] > 40
    assert integral["page_refs"] == [1, 2]
    assert integral["document_ids"] == ["doc-a"]


def test_topic_title_keeps_numbered_label_intact(client: TestClient, tmp_path: Path):
    """回归：教材编号标签（「性质 1.1」）要连标签一起保留，不能只剩残缺的序号。"""
    space = create_space(client)
    write_chunks(
        tmp_path / "storage",
        "doc-label",
        space["id"],
        [
            "性质 1.1 定积分的值只与被积函数和积分区间有关。",
            "定理 2.1 若 f(x) 在 [a, b] 上连续，则变上限积分可导。",
            "定义 3.1 定积分记作 ∫a^b f(x)dx。",
            "1.2 定积分的性质",
        ],
    )

    client.post(f"/api/spaces/{space['id']}/topics/analyze", json={"max_topics": 10})
    listed = client.get(f"/api/spaces/{space['id']}/topics").json()
    titles = [item["title"] for item in listed["items"]]

    assert "性质 1.1 定积分的值只与被积函数和积分区间有关。" in titles
    assert "定理 2.1 若 f(x) 在 [a, b] 上连续，则变上限积分可导。" in titles
    assert "定义 3.1 定积分记作 ∫a^b f(x)dx。" in titles
    # 章节号标题仍按原规则剥离编号，两种标题互不污染
    assert "定积分的性质" in titles
    # 任何标题都不允许以残缺序号开头（「1 定积分的值…」这种回归症状）
    assert all(not title[:1].isdigit() for title in titles)


def test_topics_are_isolated_between_spaces(client: TestClient, tmp_path: Path):
    math_space = create_space(client, "数学")
    physics_space = create_space(client, "物理")
    write_chunks(tmp_path / "storage", "doc-math", math_space["id"], ["3.1 导数定义"])

    client.post(f"/api/spaces/{math_space['id']}/topics/analyze", json={"max_topics": 5})
    client.post(
        f"/api/spaces/{physics_space['id']}/topics/analyze", json={"max_topics": 5}
    )

    assert client.get(f"/api/spaces/{math_space['id']}/topics").json()["total"] == 1
    assert client.get(f"/api/spaces/{physics_space['id']}/topics").json()["total"] == 0


def test_plan_generation_distributes_topics_and_is_idempotent(
    client: TestClient, tmp_path: Path
):
    space = create_space(client)
    write_chunks(
        tmp_path / "storage",
        "doc-b",
        space["id"],
        ["第1章 极限\n内容", "第2章 导数\n内容", "第3章 积分\n内容"],
    )
    client.post(f"/api/spaces/{space['id']}/topics/analyze", json={"max_topics": 10})
    client.put(
        f"/api/spaces/{space['id']}/profile",
        json={"daily_minutes": 90, "self_level": "medium"},
    )

    first = client.post(
        f"/api/spaces/{space['id']}/plan",
        json={"days": 3, "start_date": "2027-01-02"},
    )
    assert first.status_code == 200, first.text
    body = first.json()
    assert body["start_date"] == "2027-01-02"
    assert body["end_date"] == "2027-01-04"
    assert body["created"] == 9
    assert body["total"] == 9

    second = client.post(
        f"/api/spaces/{space['id']}/plan",
        json={"days": 3, "start_date": "2027-01-02"},
    ).json()
    assert second["created"] == 0
    assert second["total"] == 9

    tasks = client.get(
        f"/api/spaces/{space['id']}/tasks",
        params={"start": "2027-01-02", "end": "2027-01-02", "limit": 50},
    ).json()
    assert tasks["total"] == 3
    assert all(item["duration_minutes"] == 30 for item in tasks["items"])
    assert all(item["status"] == "pending" for item in tasks["items"])
    assert all(item["scheduled_on"] == "2027-01-02" for item in tasks["items"])

    task_id = tasks["items"][0]["id"]
    done = client.patch(
        f"/api/spaces/{space['id']}/tasks/{task_id}", json={"status": "done"}
    )
    assert done.status_code == 200
    assert done.json()["status"] == "done"


def test_plan_without_topics_returns_warning(client: TestClient):
    space = create_space(client)
    response = client.post(f"/api/spaces/{space['id']}/plan", json={"days": 3})
    assert response.status_code == 200
    assert response.json()["created"] == 0
    assert response.json()["warnings"]


def test_task_cannot_be_touched_from_another_space(
    client: TestClient, tmp_path: Path
):
    space = create_space(client, "数学")
    other = create_space(client, "物理")
    write_chunks(tmp_path / "storage", "doc-c", space["id"], ["第1章 极限"])
    client.post(f"/api/spaces/{space['id']}/topics/analyze", json={"max_topics": 5})
    client.post(f"/api/spaces/{space['id']}/plan", json={"days": 1})
    task_id = client.get(f"/api/spaces/{space['id']}/tasks").json()["items"][0]["id"]

    crossed = client.patch(
        f"/api/spaces/{other['id']}/tasks/{task_id}", json={"status": "done"}
    )
    assert crossed.status_code == 404
    assert crossed.json()["error"]["code"] == "STUDY_TASK_NOT_FOUND"
