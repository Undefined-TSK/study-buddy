#!/usr/bin/env bash
# 一键回滚：读取发布记录，切回上一次的镜像 tag 与颜色
# 用法：bash scripts/rollback.sh
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

COMPOSE_FILE="deploy/compose.prod.yml"
ACTIVE_CONF="deploy/active.conf"
STATE="backend/storage/runtime/releases.log"

command -v docker >/dev/null 2>&1 || { echo "缺少 docker，无法回滚" >&2; exit 1; }

[ -f "$STATE" ] || { echo "没有发布记录：$STATE" >&2; exit 1; }
lines="$(wc -l < "$STATE" | tr -d ' ')"
[ "$lines" -ge 2 ] || { echo "只有 1 条发布记录，没有可回滚的上一版" >&2; exit 1; }

prev_tag="$(tail -2 "$STATE" | head -1 | awk '{print $2}')"
prev_color="$(tail -2 "$STATE" | head -1 | awk '{print $3}')"
[ -n "$prev_tag" ] && [ -n "$prev_color" ] || { echo "发布记录格式异常，请人工检查 $STATE" >&2; exit 1; }

color_of() { echo "${1#app-}"; }
port_of() { if [ "$1" = "app-blue" ]; then echo 8081; else echo 8082; fi; }
current="$(grep -oE 'server app-(blue|green):8000' "$ACTIVE_CONF" | head -1 | cut -d' ' -f2 | cut -d: -f1)"
current="${current:-app-blue}"

if [ "$prev_color" = "$current" ]; then
  echo "上一版就是当前在服务的 $current，无需回滚" >&2
  exit 1
fi

echo "回滚：$current → $prev_color（tag $prev_tag）"
IMAGE_TAG="$prev_tag" docker compose -f "$COMPOSE_FILE" --profile "$(color_of "$prev_color")" \
  up -d --no-deps "$prev_color"

healthy=0
for _ in $(seq 1 60); do
  if curl -fsS "http://127.0.0.1:$(port_of "$prev_color")/api/health" >/dev/null 2>&1; then
    healthy=1
    break
  fi
  sleep 2
done
[ "$healthy" -eq 1 ] || { echo "上一版启动失败，保持 $current 继续服务" >&2; exit 1; }

sed -i -E "s#^    server app-(blue|green):8000#    server ${prev_color}:8000#" "$ACTIVE_CONF"
docker compose -f "$COMPOSE_FILE" exec -T gateway nginx -s reload
docker compose -f "$COMPOSE_FILE" --profile "$(color_of "$current")" stop "$current" >/dev/null

printf '%s %s %s rollback\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$prev_tag" "$prev_color" >> "$STATE"
echo "回滚完成：$prev_color 在服务（tag $prev_tag）"
