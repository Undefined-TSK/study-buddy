"""验收测试：PRD 6.1 练习数据链 + 6.2 05–10 逐项验收口径。"""

import json
import re
from datetime import date, timedelta
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

import pytest
from app.config import Settings
from app.main import create_app
from fastapi.testclient import TestClient

DEFAULT_CHUNKS = [
    "5.1 定积分的概念\n定积分是黎曼和的极限。定积分用于计算曲边梯形面积。",
    "5.1 定积分的概念\n该定义把无限细分后的求和转化为确定数值。",
    "5.3 定积分基本公式\n牛顿-莱布尼茨公式把定积分与原函数联系起来。",
    "定理 微积分基本定理\n若函数连续，则变上限积分可导。",
]


def build_settings(tmp_path: Path) -> Settings:
    return Settings(
        database_url=f"sqlite:///{tmp_path / 'test.db'}",
        storage_dir=tmp_path / "storage",
        qdrant_path=tmp_path / "qdrant",
        vector_dimensions=8,
        auto_ingest=False,
        env="dev",
        llm_base_url=None,
        llm_api_key=None,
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


def setup_topics(
    client: TestClient,
    tmp_path: Path,
    name: str = "高等数学",
    document_id: str = "doc-a",
) -> tuple[dict, dict[str, dict]]:
    space = create_space(client, name)
    write_chunks(
        tmp_path / "storage", document_id, space["id"], DEFAULT_CHUNKS
    )
    response = client.post(
        f"/api/spaces/{space['id']}/topics/analyze", json={"max_topics": 10}
    )
    assert response.status_code == 200, response.text
    topics = {
        item["title"]: item
        for item in client.get(f"/api/spaces/{space['id']}/topics").json()["items"]
    }
    assert "定积分的概念" in topics
    return space, topics


def start_session(
    client: TestClient,
    space_id: str,
    *,
    kind: str = "quiz",
    topic_id: str | None = None,
) -> dict:
    response = client.post(
        f"/api/spaces/{space_id}/practice/sessions",
        json={"kind": kind, "topic_id": topic_id},
    )
    assert response.status_code == 200, response.text
    return response.json()


def placement_for(question: dict) -> str:
    """用题干与原文摘录反推出挖空答案，顺带验证题目确实来自原文。"""
    blanked = question["prompt"].removeprefix("填空：")
    pattern = (
        "^"
        + re.escape(blanked).replace(re.escape("____"), "(.+?)")
        + "$"
    )
    match = re.match(pattern, question["source_excerpt"])
    assert match, f"题干与原文摘录对不上：{question}"
    return match.group(1)


def test_explain_citations_hit_pages_and_flag_missing_source(
    client: TestClient, tmp_path: Path
):
    space, topics = setup_topics(client, tmp_path)
    topic = topics["定积分的概念"]

    response = client.post(
        f"/api/spaces/{space['id']}/explain", json={"topic_id": topic["id"]}
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["topic_id"] == topic["id"]
    assert body["page_refs"] == topic["page_refs"] == [1, 2]
    assert body["sections"]
    headings = [section["heading"] for section in body["sections"]]
    assert "资料原文" in headings
    assert any("未配置大模型" in warning for warning in body["warnings"])

    page_texts = {
        index: text for index, text in enumerate(DEFAULT_CHUNKS, start=1)
    }
    citations = [
        citation
        for section in body["sections"]
        for citation in section["citations"]
    ]
    assert len(citations) >= 2
    for citation in citations:
        assert citation["document_id"] == "doc-a"
        assert citation["page"] in page_texts
        assert citation["excerpt"] in page_texts[citation["page"]]
    assert {citation["page"] for citation in citations} == {1, 2}

    (tmp_path / "storage" / "parsed" / "doc-a" / "chunks.jsonl").unlink()
    missing = client.post(
        f"/api/spaces/{space['id']}/explain", json={"topic_id": topic["id"]}
    )
    assert missing.status_code == 200, missing.text
    missing_body = missing.json()
    assert missing_body["sections"] == []
    assert missing_body["warnings"]
    assert "暂不能给出有依据的讲解" in missing_body["warnings"][0]

    other = create_space(client, "物理")
    crossed = client.post(
        f"/api/spaces/{other['id']}/explain", json={"topic_id": topic["id"]}
    )
    assert crossed.status_code == 404
    assert crossed.json()["error"]["code"] == "TOPIC_NOT_FOUND"


def test_tutoring_withholds_answer_then_advances_when_solved(
    client: TestClient, tmp_path: Path
):
    space, topics = setup_topics(client, tmp_path)
    topic = topics["定积分的概念"]
    expected = topic["evidence"]
    assert expected

    started = client.post(
        f"/api/spaces/{space['id']}/tutoring/sessions",
        json={"topic_id": topic["id"]},
    )
    assert started.status_code == 200, started.text
    start_body = started.json()
    session_id = start_body["session_id"]
    assert start_body["turn"] == 0
    assert start_body["can_advance"] is False
    assert expected not in start_body["message"]

    first = client.post(
        f"/api/spaces/{space['id']}/tutoring/sessions/{session_id}/reply",
        json={"message": "定积分很重要"},
    )
    assert first.status_code == 200, first.text
    first_body = first.json()
    assert first_body["turn"] == 1
    assert first_body["solved"] is False
    assert first_body["revealed_answer"] is False
    assert first_body["can_advance"] is False
    assert expected not in first_body["message"]

    second = client.post(
        f"/api/spaces/{space['id']}/tutoring/sessions/{session_id}/reply",
        json={"message": "定积分和面积有关"},
    )
    assert second.status_code == 200, second.text
    second_body = second.json()
    assert second_body["turn"] == 2
    assert second_body["solved"] is False
    assert second_body["revealed_answer"] is False
    assert expected not in second_body["message"]

    solved = client.post(
        f"/api/spaces/{space['id']}/tutoring/sessions/{session_id}/reply",
        json={"message": expected},
    )
    assert solved.status_code == 200, solved.text
    solved_body = solved.json()
    assert solved_body["solved"] is True
    assert solved_body["can_advance"] is True
    assert expected not in solved_body["message"]
    assert "再往前走一步" in solved_body["message"]

    finished = client.post(
        f"/api/spaces/{space['id']}/tutoring/sessions/{session_id}/finish"
    )
    assert finished.status_code == 200, finished.text
    finish_body = finished.json()
    assert finish_body["status"] == "finished"
    assert finish_body["finished_at"]
    assert finish_body["finalized_item"]["is_correct"] is True
    assert finish_body["mastery"]["topic_id"] == topic["id"]
    assert finish_body["mastery"]["mastery_score"] == 100
    assert finish_body["mastery"]["practice_count"] == 1

    other = create_space(client, "物理")
    crossed = client.post(
        f"/api/spaces/{other['id']}/tutoring/sessions/{session_id}/reply",
        json={"message": expected},
    )
    assert crossed.status_code == 404
    assert crossed.json()["error"]["code"] == "PRACTICE_SESSION_NOT_FOUND"


def test_tutoring_reveals_after_two_stuck_replies_and_records_error(
    client: TestClient, tmp_path: Path
):
    space, topics = setup_topics(client, tmp_path)
    topic = topics["定积分的概念"]
    expected = topic["evidence"]

    started = client.post(
        f"/api/spaces/{space['id']}/tutoring/sessions",
        json={"topic_id": topic["id"]},
    )
    session_id = started.json()["session_id"]

    first = client.post(
        f"/api/spaces/{space['id']}/tutoring/sessions/{session_id}/reply",
        json={"message": "不知道"},
    ).json()
    assert first["turn"] == 1
    assert first["revealed_answer"] is False
    assert expected not in first["message"]

    second = client.post(
        f"/api/spaces/{space['id']}/tutoring/sessions/{session_id}/reply",
        json={"message": "不会"},
    ).json()
    assert second["turn"] == 2
    assert second["revealed_answer"] is True
    assert expected in second["message"]
    assert second["can_advance"] is False

    finished = client.post(
        f"/api/spaces/{space['id']}/tutoring/sessions/{session_id}/finish"
    ).json()
    assert finished["status"] == "finished"
    assert finished["finished_at"]
    assert finished["finalized_item"]["is_correct"] is False
    assert finished["finalized_item"]["error_type"] == "concept"
    assert finished["mastery"]["mastery_score"] == 0
    assert finished["mastery"]["practice_count"] == 1

    errors = client.get(f"/api/spaces/{space['id']}/errors").json()
    assert errors["total"] == 1
    record = errors["items"][0]
    assert record["topic_id"] == topic["id"]
    assert record["error_type"] == "concept"
    assert record["status"] == "open"

    again = client.post(
        f"/api/spaces/{space['id']}/tutoring/sessions/{session_id}/finish"
    )
    assert again.status_code == 200, again.text
    assert again.json()["finished_at"] == finished["finished_at"]
    assert client.get(f"/api/spaces/{space['id']}/errors").json()["total"] == 1


VERIFY_CORRECT_CASES = [
    ("1+2*3", "7"),
    ("2^10", "1024"),
    ("sqrt(16)+2^2", "8"),
    ("sin(pi/2)", "1"),
    ("-3*4+2", "-10"),
]
VERIFY_WRONG_CASES = [
    ([("1+2*3", "9")], 1, "7"),
    ([("10/2-3", "3")], 1, "2"),
    ([("2+3", "5"), ("5*4", "30")], 2, "20"),
    ([("sqrt(16)+2^2", "6")], 1, "8"),
    ([("ln(e)", "0")], 1, "1"),
]


def test_verify_ten_fixed_samples_all_located_correctly(client: TestClient):
    space = create_space(client)
    url = f"/api/spaces/{space['id']}/verify"

    for expression, claimed in VERIFY_CORRECT_CASES:
        response = client.post(
            url,
            json={"steps": [{"expression": expression, "claimed_result": claimed}]},
        )
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["is_correct"] is True, (expression, body)
        assert body["first_error_step"] is None
        assert body["expected_result"] is None
        assert all(step["is_correct"] for step in body["steps"])
        assert body["steps"][0]["computed_result"] == claimed

    for steps, error_step, expected in VERIFY_WRONG_CASES:
        payload = {
            "steps": [
                {"expression": expression, "claimed_result": claimed}
                for expression, claimed in steps
            ]
        }
        response = client.post(url, json=payload)
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["is_correct"] is False, (steps, body)
        assert body["first_error_step"] == error_step
        assert body["expected_result"] == expected
        assert f"第 {error_step} 步" in body["message"]
        flagged = body["steps"][error_step - 1]
        assert flagged["is_correct"] is False
        assert flagged["computed_result"] == expected
        assert all(step["is_correct"] for step in body["steps"][: error_step - 1])

    assert len(VERIFY_CORRECT_CASES) + len(VERIFY_WRONG_CASES) == 10


def test_verify_rejects_unsupported_expression_and_records_calculation_error(
    client: TestClient, tmp_path: Path
):
    space, topics = setup_topics(client, tmp_path)
    topic = topics["定积分的概念"]
    url = f"/api/spaces/{space['id']}/verify"

    for expression, claimed in [
        ("x+1", "2"),
        ("x=1", "1"),
        ("(-1)^0.5", "0"),
        ("sqrt((-1)^0.5)", "0"),
        ("abs((-1)^0.5)", "1"),
    ]:
        rejected = client.post(
            url,
            json={
                "steps": [{"expression": expression, "claimed_result": claimed}],
                "topic_id": topic["id"],
            },
        )
        assert rejected.status_code == 422, rejected.text
        assert rejected.json()["error"]["code"] == "UNSUPPORTED_EXPRESSION"

    divided_by_zero = client.post(
        url,
        json={"steps": [{"expression": "1/0", "claimed_result": "0"}]},
    )
    assert divided_by_zero.status_code == 422, divided_by_zero.text
    assert divided_by_zero.json()["error"]["code"] == "VALIDATION_ERROR"
    assert client.get(f"/api/spaces/{space['id']}/errors").json()["total"] == 0
    assert client.get(f"/api/spaces/{space['id']}/mastery").json()["total"] == 0

    wrong = client.post(
        url,
        json={
            "steps": [{"expression": "1+2*3", "claimed_result": "9"}],
            "topic_id": topic["id"],
        },
    )
    assert wrong.status_code == 200, wrong.text
    errors = client.get(f"/api/spaces/{space['id']}/errors").json()
    assert errors["total"] == 1
    record = errors["items"][0]
    assert record["error_type"] == "calculation"
    assert record["topic_id"] == topic["id"]
    assert record["status"] == "open"
    assert "验算" in record["prompt"]
    mastery = client.get(f"/api/spaces/{space['id']}/mastery").json()
    assert mastery["total"] == 1
    assert mastery["items"][0]["mastery_score"] == 0
    assert mastery["items"][0]["practice_count"] == 1

    right = client.post(
        url,
        json={
            "steps": [{"expression": "1+2*3", "claimed_result": "7"}],
            "topic_id": topic["id"],
        },
    )
    assert right.status_code == 200, right.text
    assert right.json()["is_correct"] is True
    assert client.get(f"/api/spaces/{space['id']}/errors").json()["total"] == 1
    mastery = client.get(f"/api/spaces/{space['id']}/mastery").json()
    assert mastery["items"][0]["mastery_score"] == 50
    assert mastery["items"][0]["practice_count"] == 2
    assert mastery["items"][0]["correct_count"] == 1


def test_error_book_records_merges_resolves_and_rolls_back(
    client: TestClient, tmp_path: Path
):
    space, topics = setup_topics(client, tmp_path)
    space_id = space["id"]
    t1 = topics["定积分的概念"]["id"]
    t2 = topics["定积分基本公式"]["id"]

    session1 = start_session(client, space_id)
    submitted = client.post(
        f"/api/spaces/{space_id}/practice/sessions/{session1['id']}/submit",
        json={
            "items": [
                {
                    "prompt": "定积分的值只与被积函数有关吗？",
                    "user_answer": "只与区间有关",
                    "is_correct": False,
                    "grading": "self",
                    "topic_id": t1,
                },
                {
                    "prompt": "牛顿-莱布尼茨公式把什么联系起来？",
                    "user_answer": "无关内容",
                    "is_correct": False,
                    "grading": "self",
                    "topic_id": t2,
                },
            ]
        },
    )
    assert submitted.status_code == 200, submitted.text
    body = submitted.json()
    assert body["status"] == "finished"
    assert body["created_errors"] == 2
    assert body["resolved_errors"] == 0
    assert len(body["items"]) == 2

    errors = client.get(f"/api/spaces/{space_id}/errors").json()
    assert errors["total"] == 2
    by_topic = {item["topic_id"]: item for item in errors["items"]}
    assert set(by_topic) == {t1, t2}
    assert all(item["occurrence_count"] == 1 for item in by_topic.values())
    assert all(item["status"] == "open" for item in by_topic.values())
    assert all(item["error_type"] == "concept" for item in by_topic.values())

    session2 = start_session(client, space_id)
    repeated = client.post(
        f"/api/spaces/{space_id}/practice/sessions/{session2['id']}/submit",
        json={
            "items": [
                {
                    "prompt": "同类错误再错一次",
                    "user_answer": "还是错",
                    "is_correct": False,
                    "grading": "self",
                    "error_type": "concept",
                    "topic_id": t1,
                }
            ]
        },
    ).json()
    assert repeated["created_errors"] == 0
    errors = client.get(f"/api/spaces/{space_id}/errors").json()
    assert errors["total"] == 2
    merged = {item["topic_id"]: item for item in errors["items"]}[t1]
    assert merged["occurrence_count"] == 2
    assert merged["id"] == by_topic[t1]["id"]

    session3 = start_session(client, space_id)
    all_right = client.post(
        f"/api/spaces/{space_id}/practice/sessions/{session3['id']}/submit",
        json={
            "items": [
                {
                    "prompt": "全对练习 1",
                    "user_answer": "对",
                    "is_correct": True,
                    "grading": "self",
                    "topic_id": t1,
                },
                {
                    "prompt": "全对练习 2",
                    "user_answer": "对",
                    "is_correct": True,
                    "grading": "self",
                    "topic_id": t2,
                },
            ]
        },
    ).json()
    assert all_right["created_errors"] == 0
    assert client.get(f"/api/spaces/{space_id}/errors").json()["total"] == 2
    mastery = {
        item["topic_id"]: item
        for item in client.get(f"/api/spaces/{space_id}/mastery").json()["items"]
    }
    assert mastery[t1]["mastery_score"] == 33
    assert mastery[t1]["practice_count"] == 3
    assert mastery[t2]["mastery_score"] == 50
    assert mastery[t2]["practice_count"] == 2

    resolved = client.post(
        f"/api/spaces/{space_id}/errors/{by_topic[t1]['id']}/retry",
        json={"is_correct": True, "user_answer": "重练答对", "grading": "self"},
    )
    assert resolved.status_code == 200, resolved.text
    resolved_body = resolved.json()
    assert resolved_body["error"]["status"] == "resolved"
    assert resolved_body["error"]["resolved_at"] is not None
    assert resolved_body["error"]["occurrence_count"] == 2
    assert resolved_body["item"]["is_correct"] is True
    assert resolved_body["mastery"]["topic_id"] == t1
    assert resolved_body["mastery"]["mastery_score"] == 50
    assert resolved_body["mastery"]["practice_count"] == 4

    still_wrong = client.post(
        f"/api/spaces/{space_id}/errors/{by_topic[t2]['id']}/retry",
        json={"is_correct": False, "user_answer": "又错了", "grading": "self"},
    ).json()
    assert still_wrong["error"]["status"] == "open"
    assert still_wrong["error"]["occurrence_count"] == 2
    assert still_wrong["mastery"]["mastery_score"] == 33

    open_errors = client.get(
        f"/api/spaces/{space_id}/errors", params={"status": "open"}
    ).json()
    resolved_errors = client.get(
        f"/api/spaces/{space_id}/errors", params={"status": "resolved"}
    ).json()
    assert open_errors["total"] == 1
    assert open_errors["items"][0]["topic_id"] == t2
    assert resolved_errors["total"] == 1
    assert resolved_errors["items"][0]["topic_id"] == t1

    other = create_space(client, "物理")
    crossed_retry = client.post(
        f"/api/spaces/{other['id']}/errors/{by_topic[t1]['id']}/retry",
        json={"is_correct": True},
    )
    assert crossed_retry.status_code == 404
    assert crossed_retry.json()["error"]["code"] == "ERROR_RECORD_NOT_FOUND"
    crossed_submit = client.post(
        f"/api/spaces/{other['id']}/practice/sessions/{session1['id']}/submit",
        json={
            "items": [
                {"prompt": "跨空间提交", "is_correct": True, "grading": "self"}
            ]
        },
    )
    assert crossed_submit.status_code == 404
    assert crossed_submit.json()["error"]["code"] == "PRACTICE_SESSION_NOT_FOUND"

    write_chunks(tmp_path / "storage", "doc-other", other["id"], ["第1章 力学\n内容"])
    client.post(
        f"/api/spaces/{other['id']}/topics/analyze", json={"max_topics": 5}
    )
    other_topic = client.get(f"/api/spaces/{other['id']}/topics").json()["items"][0]
    crossed_topic = start_session(client, space_id)
    bad_topic = client.post(
        f"/api/spaces/{space_id}/practice/sessions/{crossed_topic['id']}/submit",
        json={
            "items": [
                {
                    "prompt": "用了别的空间的考点",
                    "is_correct": False,
                    "grading": "self",
                    "topic_id": other_topic["id"],
                }
            ]
        },
    )
    assert bad_topic.status_code == 404
    assert bad_topic.json()["error"]["code"] == "TOPIC_NOT_FOUND"

    before_errors = client.get(f"/api/spaces/{space_id}/errors").json()["total"]
    before_mastery = {
        item["topic_id"]: item
        for item in client.get(f"/api/spaces/{space_id}/mastery").json()["items"]
    }
    rollback = start_session(client, space_id)
    failed = client.post(
        f"/api/spaces/{space_id}/practice/sessions/{rollback['id']}/submit",
        json={
            "items": [
                {
                    "prompt": "第一条合法",
                    "user_answer": "错",
                    "is_correct": False,
                    "grading": "self",
                    "topic_id": t1,
                },
                {
                    "prompt": "第二条缺自动批改字段",
                    "grading": "auto",
                    "topic_id": t1,
                },
            ]
        },
    )
    assert failed.status_code == 422, failed.text
    assert client.get(f"/api/spaces/{space_id}/errors").json()["total"] == before_errors
    after_mastery = {
        item["topic_id"]: item
        for item in client.get(f"/api/spaces/{space_id}/mastery").json()["items"]
    }
    assert after_mastery[t1]["mastery_score"] == before_mastery[t1]["mastery_score"]
    assert after_mastery[t1]["practice_count"] == before_mastery[t1]["practice_count"]

    retry_submit = client.post(
        f"/api/spaces/{space_id}/practice/sessions/{rollback['id']}/submit",
        json={
            "items": [
                {
                    "prompt": "回滚后会话仍可用",
                    "user_answer": "对的",
                    "is_correct": True,
                    "grading": "self",
                    "topic_id": t1,
                }
            ]
        },
    )
    assert retry_submit.status_code == 200, retry_submit.text


def test_mock_exam_generates_from_space_materials_and_grades(
    client: TestClient, tmp_path: Path
):
    space, topics = setup_topics(client, tmp_path)
    space_id = space["id"]
    topic_ids = {item["id"] for item in topics.values()}

    client.post(f"/api/spaces/{space_id}/plan", json={"days": 1})
    tasks = client.get(f"/api/spaces/{space_id}/tasks").json()["items"]
    task_id = tasks[0]["id"]

    generated = client.post(
        f"/api/spaces/{space_id}/mock-exams/generate",
        json={"question_count": 3, "source_task_id": task_id},
    )
    assert generated.status_code == 200, generated.text
    body = generated.json()
    assert body["warnings"] == []
    assert body["question_count"] == 3
    assert len(body["questions"]) == 3
    assert body["session_id"]
    expected_by_item: dict[str, str] = {}
    for question in body["questions"]:
        assert question["topic_id"] in topic_ids
        topic = next(
            item for item in topics.values() if item["id"] == question["topic_id"]
        )
        assert question["page_refs"]
        assert set(question["page_refs"]) <= set(topic["page_refs"])
        assert question["prompt"].startswith("填空：")
        assert "____" in question["prompt"]
        expected_by_item[question["item_id"]] = placement_for(question)

    first, second, third = body["questions"]
    submitted = client.post(
        f"/api/spaces/{space_id}/mock-exams/{body['session_id']}/submit",
        json={
            "answers": [
                {
                    "item_id": first["item_id"],
                    "user_answer": expected_by_item[first["item_id"]],
                },
                {"item_id": second["item_id"], "user_answer": "完全不沾边的答案"},
            ]
        },
    )
    assert submitted.status_code == 200, submitted.text
    result = submitted.json()
    assert result["status"] == "finished"
    assert result["total_count"] == 3
    assert result["correct_count"] == 1
    assert result["total_score"] == 33
    assert result["created_errors"] == 2
    assert len(result["results"]) == 3
    by_item = {item["item_id"]: item for item in result["results"]}
    assert by_item[first["item_id"]]["is_correct"] is True
    assert by_item[second["item_id"]]["is_correct"] is False
    assert by_item[second["item_id"]]["expected_answer"] == (
        expected_by_item[second["item_id"]]
    )
    assert by_item[third["item_id"]]["is_correct"] is False
    assert by_item[third["item_id"]]["user_answer"] == ""
    assert result["mastery"]
    assert all(0 <= item["mastery_score"] <= 100 for item in result["mastery"])

    errors = client.get(f"/api/spaces/{space_id}/errors").json()
    assert errors["total"] == 2
    assert {item["error_type"] for item in errors["items"]} == {
        "concept",
        "unanswered",
    }

    closed = client.post(
        f"/api/spaces/{space_id}/mock-exams/{body['session_id']}/submit",
        json={"answers": []},
    )
    assert closed.status_code == 409
    assert closed.json()["error"]["code"] == "PRACTICE_SESSION_CLOSED"

    smaller = client.post(
        f"/api/spaces/{space_id}/mock-exams/generate",
        json={"question_count": 2},
    ).json()
    assert smaller["question_count"] == 2
    assert len(smaller["questions"]) == 2

    scarce = client.post(
        f"/api/spaces/{space_id}/mock-exams/generate",
        json={"question_count": 12},
    ).json()
    assert scarce["question_count"] == len(scarce["questions"]) < 12
    assert scarce["warnings"]

    other = create_space(client, "物理")
    crossed_generate = client.post(
        f"/api/spaces/{other['id']}/mock-exams/generate",
        json={"question_count": 1, "source_task_id": task_id},
    )
    assert crossed_generate.status_code == 404
    assert crossed_generate.json()["error"]["code"] == "STUDY_TASK_NOT_FOUND"
    crossed_submit = client.post(
        f"/api/spaces/{other['id']}/mock-exams/{smaller['session_id']}/submit",
        json={"answers": []},
    )
    assert crossed_submit.status_code == 404
    assert crossed_submit.json()["error"]["code"] == "PRACTICE_SESSION_NOT_FOUND"

    empty = client.post(
        f"/api/spaces/{other['id']}/mock-exams/generate",
        json={"question_count": 3},
    )
    assert empty.status_code == 200
    assert empty.json()["session_id"] is None
    assert empty.json()["question_count"] == 0
    assert empty.json()["warnings"]


def test_flashcards_schedule_reviews_without_touching_mastery(
    client: TestClient, tmp_path: Path
):
    space, topics = setup_topics(client, tmp_path)
    space_id = space["id"]
    t1 = topics["定积分的概念"]["id"]
    t2 = topics["定积分基本公式"]["id"]

    practiced = start_session(client, space_id, topic_id=t1)
    client.post(
        f"/api/spaces/{space_id}/practice/sessions/{practiced['id']}/submit",
        json={
            "items": [
                {
                    "prompt": "先建立掌握度基线",
                    "user_answer": "对",
                    "is_correct": True,
                    "grading": "self",
                    "topic_id": t1,
                }
            ]
        },
    )
    mastery_before = client.get(f"/api/spaces/{space_id}/mastery").json()
    assert mastery_before["total"] == 1
    assert mastery_before["items"][0]["mastery_score"] == 100

    generated = client.post(
        f"/api/spaces/{space_id}/flashcards/generate", json={"topic_ids": [t1]}
    )
    assert generated.status_code == 200, generated.text
    assert generated.json() == {"created": 1, "total": 1, "warnings": []}

    again = client.post(
        f"/api/spaces/{space_id}/flashcards/generate",
        json={"topic_ids": [t1, t1]},
    ).json()
    assert again["created"] == 0
    assert again["total"] == 1

    all_cards = client.post(
        f"/api/spaces/{space_id}/flashcards/generate", json={}
    ).json()
    assert all_cards["created"] == 2
    assert all_cards["total"] == 3

    today = date.today()
    listed = client.get(
        f"/api/spaces/{space_id}/flashcards", params={"limit": 50}
    ).json()
    assert listed["total"] == 3
    cards = listed["items"]
    for card in cards:
        assert card["due_on"] == today.isoformat()
        assert card["interval_days"] == 1
        assert card["lapses"] == 0
        assert card["last_reviewed_at"] is None
        assert card["front"] == f"「{card['topic_title']}」的核心内容是什么？"
        assert card["back"]
    assert {card["topic_id"] for card in cards} == {
        item["id"] for item in topics.values()
    }

    due_today = client.get(
        f"/api/spaces/{space_id}/flashcards/due", params={"limit": 50}
    ).json()
    assert due_today["total"] == 3
    due_yesterday = client.get(
        f"/api/spaces/{space_id}/flashcards/due",
        params={"limit": 50, "on": (today - timedelta(days=1)).isoformat()},
    ).json()
    assert due_yesterday["total"] == 0

    t1_card = next(card for card in cards if card["topic_id"] == t1)
    remembered = client.post(
        f"/api/spaces/{space_id}/flashcards/{t1_card['id']}/review",
        json={"remembered": True},
    )
    assert remembered.status_code == 200, remembered.text
    remembered_body = remembered.json()
    assert remembered_body["interval_days"] == 2
    assert remembered_body["due_on"] == (today + timedelta(days=2)).isoformat()
    assert remembered_body["lapses"] == 0
    assert remembered_body["last_reviewed_at"] is not None

    due_after = client.get(
        f"/api/spaces/{space_id}/flashcards/due", params={"limit": 50}
    ).json()
    assert due_after["total"] == 2
    assert t1_card["id"] not in {card["id"] for card in due_after["items"]}

    t2_card = next(card for card in cards if card["topic_id"] == t2)
    forgot = client.post(
        f"/api/spaces/{space_id}/flashcards/{t2_card['id']}/review",
        json={"remembered": False},
    ).json()
    assert forgot["interval_days"] == 1
    assert forgot["lapses"] == 1
    assert forgot["due_on"] == (today + timedelta(days=1)).isoformat()

    grown = client.post(
        f"/api/spaces/{space_id}/flashcards/{t1_card['id']}/review",
        json={"remembered": True},
    ).json()
    assert grown["interval_days"] == 4
    assert grown["due_on"] == (today + timedelta(days=4)).isoformat()

    mastery_after = client.get(f"/api/spaces/{space_id}/mastery").json()
    assert mastery_after == mastery_before

    other = create_space(client, "物理")
    crossed_review = client.post(
        f"/api/spaces/{other['id']}/flashcards/{t1_card['id']}/review",
        json={"remembered": True},
    )
    assert crossed_review.status_code == 404
    assert crossed_review.json()["error"]["code"] == "REVIEW_CARD_NOT_FOUND"
    crossed_generate = client.post(
        f"/api/spaces/{other['id']}/flashcards/generate",
        json={"topic_ids": [t1]},
    )
    assert crossed_generate.status_code == 404
    assert crossed_generate.json()["error"]["code"] == "TOPIC_NOT_FOUND"
    empty = client.post(
        f"/api/spaces/{other['id']}/flashcards/generate", json={}
    )
    assert empty.status_code == 200
    assert empty.json() == {
        "created": 0,
        "total": 0,
        "warnings": ["该空间还没有考点：请先上传资料并分析考点。"],
    }


def test_practice_submit_resolves_open_error_and_rejects_non_practice_kinds(
    client: TestClient, tmp_path: Path
):
    space, topics = setup_topics(client, tmp_path)
    space_id = space["id"]
    t1 = topics["定积分的概念"]["id"]

    wrong_session = start_session(client, space_id)
    wrong = client.post(
        f"/api/spaces/{space_id}/practice/sessions/{wrong_session['id']}/submit",
        json={
            "items": [
                {
                    "prompt": "定积分的值只与被积函数有关吗？",
                    "user_answer": "只与被积函数有关",
                    "is_correct": False,
                    "grading": "self",
                    "error_type": "concept",
                    "topic_id": t1,
                }
            ]
        },
    )
    assert wrong.status_code == 200, wrong.text
    assert wrong.json()["created_errors"] == 1

    right_session = start_session(client, space_id)
    right = client.post(
        f"/api/spaces/{space_id}/practice/sessions/{right_session['id']}/submit",
        json={
            "items": [
                {
                    "prompt": "定积分的值只与被积函数有关吗？",
                    "user_answer": "与区间和被积函数都有关",
                    "is_correct": True,
                    "grading": "self",
                    "error_type": "concept",
                    "topic_id": t1,
                }
            ]
        },
    )
    assert right.status_code == 200, right.text
    body = right.json()
    assert body["resolved_errors"] == 1
    assert body["created_errors"] == 0
    assert body["items"][0]["error_type"] is None
    errors = client.get(f"/api/spaces/{space_id}/errors").json()
    assert errors["items"][0]["status"] == "resolved"
    mastery = client.get(f"/api/spaces/{space_id}/mastery").json()["items"][0]
    assert mastery["mastery_score"] == 50
    assert mastery["practice_count"] == 2

    explain_session = start_session(client, space_id, kind="explain", topic_id=t1)
    rejected = client.post(
        f"/api/spaces/{space_id}/practice/sessions/{explain_session['id']}/submit",
        json={
            "items": [
                {
                    "prompt": "绕过讲题结束接口",
                    "is_correct": True,
                    "grading": "self",
                    "topic_id": t1,
                }
            ]
        },
    )
    assert rejected.status_code == 422, rejected.text
    assert rejected.json()["error"]["code"] == "VALIDATION_ERROR"


def test_tutoring_finish_without_any_reply_does_not_create_mastery(
    client: TestClient, tmp_path: Path
):
    space, topics = setup_topics(client, tmp_path)
    space_id = space["id"]
    topic = topics["定积分的概念"]
    started = client.post(
        f"/api/spaces/{space_id}/tutoring/sessions",
        json={"topic_id": topic["id"]},
    )
    assert started.status_code == 200, started.text
    finished = client.post(
        f"/api/spaces/{space_id}/tutoring/sessions/{started.json()['session_id']}/finish"
    )
    assert finished.status_code == 200, finished.text
    body = finished.json()
    assert body["status"] == "finished"
    assert body["mastery"] is None
    assert body["finalized_item"]["is_correct"] is None
    assert client.get(f"/api/spaces/{space_id}/mastery").json()["total"] == 0
    assert client.get(f"/api/spaces/{space_id}/errors").json()["total"] == 0
