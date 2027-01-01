"""导出 OpenAPI 契约快照到 contracts/openapi.json。

前端类型由这份快照生成，因此导出必须在「改完 schemas 之后、改前端之前」执行。
用法：python scripts/export_contract.py
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT / "backend"
CONTRACT_PATH = ROOT / "contracts" / "openapi.json"

sys.path.insert(0, str(BACKEND_DIR))


def main() -> None:
    from app.main import create_app

    app = create_app()
    schema = app.openapi()
    CONTRACT_PATH.parent.mkdir(parents=True, exist_ok=True)
    CONTRACT_PATH.write_text(
        json.dumps(schema, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(f"写入 {CONTRACT_PATH}（{len(schema.get('paths', {}))} 条路径）")


if __name__ == "__main__":
    main()
