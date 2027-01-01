#!/usr/bin/env bash
# 质量门：lint → 类型检查 → 单元与集成测试 → 构建 → 安全扫描 → 产物校验
# 任一步失败立即退出非 0，阻断合并。CI 与本地跑的是同一份逻辑。
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

step() { printf '\n▶ %s\n' "$1"; }
ok() { printf '✔ %s\n' "$1"; }
die() { printf '✘ %s\n' "$1" >&2; exit 1; }

step "1/6 lint（ruff，规则基线见 backend/pyproject.toml）"
command -v ruff >/dev/null 2>&1 || die "缺少 ruff，先安装：pip install -e \"backend[dev]\""
(cd backend && ruff check app tests)
ok "lint 通过"

step "2/6 类型检查（tsc --noEmit，类型只从契约推导）"
(cd frontend && npx tsc --noEmit)
ok "类型检查通过"

step "3/6 单元与集成测试（含契约漂移、迁移、空间隔离）"
(cd backend && PYTHONPATH=vendor python3 -m pytest -q)
ok "测试通过"

step "4/6 构建（vite build，含 tsc 二次校验）"
(cd frontend && npm run build)
ok "构建通过"

step "5/6 安全扫描（硬编码密钥、静默异常、.env 泄漏、镜像体积）"
python3 scripts/security_scan.py
ok "安全扫描通过"

step "6/6 产物与契约校验"
[ -s frontend/dist/index.html ] || die "构建产物缺失：frontend/dist/index.html"
assets=$(find frontend/dist/assets -type f | wc -l | tr -d ' ')
[ "$assets" -ge 2 ] || die "构建产物不完整：frontend/dist/assets 只有 $assets 个文件"
PYTHONPATH=backend/vendor python3 - <<'PY'
import json
import sys
from pathlib import Path

root = Path.cwd()
sys.path.insert(0, str(root / "backend"))
from app.main import create_app  # noqa: E402

actual = create_app().openapi()
snapshot = json.loads((root / "contracts" / "openapi.json").read_text(encoding="utf-8"))
if actual != snapshot:
    print("契约漂移：contracts/openapi.json 与后端 schema 不一致")
    print("修复顺序：schemas.py → export_contract.py → npm run contract")
    raise SystemExit(1)
print("契约无漂移")
PY
ok "产物校验通过（$assets 个 assets 文件）"

printf '\n质量门全部通过\n'
