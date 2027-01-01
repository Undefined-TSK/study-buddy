"""契约测试：OpenAPI 快照、前端类型、前端路由三者必须与后端一致。

这一层专门抓「幻影接口」——前端调了后端不存在的路由、或契约改了前端没跟上。
"""

import json
import re
import subprocess
from pathlib import Path

from app.main import create_app

ROOT = Path(__file__).resolve().parents[2]
CONTRACT_PATH = ROOT / "contracts" / "openapi.json"
API_TS_PATH = ROOT / "frontend" / "src" / "api.ts"
GENERATED_TS_PATH = ROOT / "frontend" / "src" / "contract.generated.ts"
GENERATOR_PATH = ROOT / "frontend" / "scripts" / "generate-contract.mjs"


def live_openapi() -> dict:
    return json.loads(
        json.dumps(create_app().openapi(), ensure_ascii=False, sort_keys=True)
    )


def test_contract_snapshot_matches_running_app():
    snapshot = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    assert snapshot == live_openapi(), (
        "contracts/openapi.json 落后于 schemas.py，请运行 "
        "`python scripts/export_contract.py` 并重新生成前端类型。"
    )


def test_frontend_calls_only_existing_routes():
    contract_paths = set(live_openapi()["paths"])
    source = API_TS_PATH.read_text(encoding="utf-8")
    called = set(re.findall(r'buildPath\(\s*"([^"]+)"', source))
    assert called, "api.ts 未使用 buildPath，无法校验路由"
    missing = sorted(called - contract_paths)
    assert not missing, f"前端调用了契约中不存在的路由：{missing}"


def test_generated_types_are_up_to_date():
    result = subprocess.run(
        ["node", str(GENERATOR_PATH), "--check"],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr or result.stdout
