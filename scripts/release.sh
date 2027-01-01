#!/usr/bin/env bash
# 蓝绿发布：起目标色 → 健康门 → 切 nginx 上游 → 停旧色 → 记录
# 用法：bash scripts/release.sh <image_tag>
#
# 约束：SQLite 单写者，且迁移在启动时执行。因此本脚本只用于「代码变更」发布；
# 带表结构变更的发布必须按 expand-contract 拆成多次语义兼容发布（见 AGENTS.md 第 5 节）。
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

COMPOSE_FILE="deploy/compose.prod.yml"
TEMPLATE="deploy/nginx.conf"
ACTIVE_CONF="deploy/active.conf"
STATE_DIR="backend/storage/runtime"
STATE="$STATE_DIR/releases.log"
TAG="${1:-}"

[ -n "$TAG" ] || { echo "用法：bash scripts/release.sh <image_tag>" >&2; exit 2; }
command -v docker >/dev/null 2>&1 || { echo "缺少 docker，无法发布" >&2; exit 1; }
command -v curl >/dev/null 2>&1 || { echo "缺少 curl" >&2; exit 1; }

mkdir -p "$STATE_DIR"
[ -f "$ACTIVE_CONF" ] || sed 's/__UPSTREAM__/app-blue/' "$TEMPLATE" > "$ACTIVE_CONF"

color_of() { echo "${1#app-}"; }
port_of() { if [ "$1" = "app-blue" ]; then echo 8081; else echo 8082; fi; }

current="$(grep -oE 'server app-(blue|green):8000' "$ACTIVE_CONF" | head -1 | cut -d' ' -f2 | cut -d: -f1)"
current="${current:-app-blue}"
if [ "$current" = "app-blue" ]; then target="app-green"; else target="app-blue"; fi
target_port="$(port_of "$target")"

echo "当前 $current → 目标 $target（tag $TAG）"
docker compose -f "$COMPOSE_FILE" up -d --no-deps gateway
IMAGE_TAG="$TAG" docker compose -f "$COMPOSE_FILE" --profile "$(color_of "$target")" \
  up -d --no-deps "$target"

healthy=0
for _ in $(seq 1 60); do
  if curl -fsS "http://127.0.0.1:${target_port}/api/health" >/dev/null 2>&1; then
    healthy=1
    break
  fi
  sleep 2
done

if [ "$healthy" -ne 1 ]; then
  echo "健康检查未通过：$current 继续服务，清理 $target" >&2
  docker compose -f "$COMPOSE_FILE" --profile "$(color_of "$target")" stop "$target" >/dev/null 2>&1 || true
  exit 1
fi

sed -i -E "s#^    server app-(blue|green):8000#    server ${target}:8000#" "$ACTIVE_CONF"
docker compose -f "$COMPOSE_FILE" exec -T gateway nginx -s reload
docker compose -f "$COMPOSE_FILE" --profile "$(color_of "$current")" stop "$current" >/dev/null

printf '%s %s %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$TAG" "$target" >> "$STATE"
echo "发布完成：$target 在服务（tag $TAG），$current 已停止"
