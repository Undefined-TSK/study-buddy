"""质量门：lint → 类型 → 后端测试 → 前端单测 → 构建 → 安全扫描 → 产物与契约校验。

Playwright E2E 不进质量门：它要起真实后端并跑真实 PDF 解析，本地用
`cd frontend && npm run test:e2e` 单独跑（命令见 README）。

跨平台（Windows / Linux 同源），CI 与本地跑的是同一份逻辑，避免两套标准。
任一步失败立即非 0 退出，阻断提交。

用法：python scripts/quality_gate.py
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend"
CONTRACT = ROOT / "contracts" / "openapi.json"
DIST_INDEX = FRONTEND / "dist" / "index.html"
DIST_ASSETS = FRONTEND / "dist" / "assets"


def _node_tool(name: str) -> list[str]:
    """Windows 上的 npm/npx 是 .cmd，必须经 cmd 启动；POSIX 直接执行。"""
    executable = shutil.which(name) or name
    if sys.platform == "win32" and executable.lower().endswith((".cmd", ".bat")):
        return ["cmd", "/c", executable]
    return [executable]


def step(label: str, args: list[str], cwd: Path) -> None:
    print(f"\n▶ {label}", flush=True)
    result = subprocess.run(args, cwd=cwd)
    if result.returncode != 0:
        raise SystemExit(f"✘ {label} 失败（退出码 {result.returncode}）")
    print(f"✔ {label} 通过", flush=True)


def check_artifacts_and_contract() -> None:
    label = "7/7 产物与契约校验"
    print(f"\n▶ {label}", flush=True)
    if not DIST_INDEX.is_file() or DIST_INDEX.stat().st_size == 0:
        raise SystemExit(f"✘ 构建产物缺失：{DIST_INDEX}")
    assets = [item for item in DIST_ASSETS.rglob("*") if item.is_file()] if DIST_ASSETS.is_dir() else []
    if len(assets) < 2:
        raise SystemExit(f"✘ 构建产物不完整：{DIST_ASSETS} 只有 {len(assets)} 个文件")

    sys.path.insert(0, str(BACKEND))
    from app.main import create_app  # noqa: E402

    actual = create_app().openapi()
    snapshot = json.loads(CONTRACT.read_text(encoding="utf-8"))
    if actual != snapshot:
        raise SystemExit(
            "✘ 契约漂移：contracts/openapi.json 与后端 schema 不一致。\n"
            "  修复顺序：schemas.py → python scripts/export_contract.py → npm run contract"
        )
    print(f"✔ {label} 通过（{len(assets)} 个 assets 文件，契约无漂移）")


def main() -> int:
    step(
        "1/7 lint（ruff，规则基线见 backend/pyproject.toml）",
        [sys.executable, "-m", "ruff", "check", "app", "tests"],
        BACKEND,
    )
    step(
        "2/7 类型检查（tsc --noEmit，类型只从契约推导）",
        [*_node_tool("node"), str(FRONTEND / "node_modules" / "typescript" / "bin" / "tsc"), "--noEmit"],
        FRONTEND,
    )
    step("3/7 后端单元与集成测试（含契约漂移、迁移、空间隔离）", [sys.executable, "-m", "pytest", "-q"], BACKEND)
    step("4/7 前端组件测试（vitest + jsdom）", [*_node_tool("npm"), "run", "test"], FRONTEND)
    step("5/7 构建（vite build，含 tsc 二次校验）", [*_node_tool("npm"), "run", "build"], FRONTEND)
    step("6/7 安全扫描（硬编码密钥、静默异常、.env 泄漏、镜像体积）", [sys.executable, str(ROOT / "scripts" / "security_scan.py")], ROOT)
    check_artifacts_and_contract()
    print("\n质量门全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
