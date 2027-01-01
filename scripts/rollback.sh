#!/usr/bin/env bash
# 一键回滚（单色滚动重启口径）：从 releases.log 取上一版，停当前 → 起上一版 → 健康门 → 切 nginx 上游 → 写记录
# 每一步都打印耗时，便于事后核对停机窗口。
# 失败：停上一版 → 把当前版起回来 → nginx 上游回到当前版（没切过则不动）→ 记 failed → 退出 1
# 用法：bash scripts/rollback.sh
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

COMPOSE_FILE="deploy/compose.prod.yml"
TEMPLATE="deploy/nginx.conf"
ACTIVE_CONF="deploy/active.conf"
STATE="backend/storage/runtime/releases.log"
GATEWAY_URL="http://127.0.0.1:8080/api/health"
# 健康门按墙钟限时，不用固定次数：容器崩溃重启时 docker 代理会接受连接却不回包，
# curl 不设超时就会单次无限挂住，固定次数的循环根本走不完
HEALTH_TIMEOUT=180
HEALTH_INTERVAL=1

command -v docker >/dev/null 2>&1 || { echo "缺少 docker，无法回滚" >&2; exit 1; }
command -v curl >/dev/null 2>&1 || { echo "缺少 curl" >&2; exit 1; }
[ -f "$STATE" ] || { echo "没有发布记录：$STATE" >&2; exit 1; }

started_at=$(date +%s)
step() { printf '[+%3ss] %s\n' "$(( $(date +%s) - started_at ))" "$*"; }

color_of() { echo "${1#app-}"; }
port_of() { if [ "$1" = "app-blue" ]; then echo 8081; else echo 8082; fi; }
compose_for() { # $1=color，其余参数原样转给 docker compose（少了 "$@" 会把子命令吞掉，命令静默不执行）
  local color="$1"
  shift
  docker compose -f "$COMPOSE_FILE" --profile "$(color_of "$color")" "$@"
}

health_body() { curl -fsS --connect-timeout 2 --max-time 5 "http://127.0.0.1:$1/api/health" 2>/dev/null || true; }
is_ok() { printf '%s' "$1" | grep -Eq '"status"[[:space:]]*:[[:space:]]*"ok"'; }
wait_ok() {
  local deadline body
  deadline=$(( $(date +%s) + HEALTH_TIMEOUT ))
  while [ "$(date +%s)" -lt "$deadline" ]; do
    body="$(health_body "$1")"
    if is_ok "$body"; then printf '%s' "$body"; return 0; fi
    sleep "$HEALTH_INTERVAL"
  done
  return 1
}

# cat 原地覆盖，保住 bind mount 的 inode（sed -i 换 inode，容器里看不到新上游）
render_active() {
  local tmp
  tmp="$(mktemp)"
  sed "s/__UPSTREAM__/$1/" "$TEMPLATE" > "$tmp"
  cat "$tmp" > "$ACTIVE_CONF"
  rm -f "$tmp"
}

# 只取「真正在服务过」的版本（failed 是失败尝试，跳过）
mapfile -t history < <(awk 'NF>=3 && ($4==""||$4=="released"||$4=="rollback") {print}' "$STATE")
[ "${#history[@]}" -ge 2 ] || { echo "成功发布记录不足 2 条，没有可回滚的上一版（$STATE）" >&2; exit 1; }

cur_line="${history[-1]}"
prev_line="${history[-2]}"
cur_tag="$(printf '%s' "$cur_line" | awk '{print $2}')"
cur_color="$(printf '%s' "$cur_line" | awk '{print $3}')"
prev_tag="$(printf '%s' "$prev_line" | awk '{print $2}')"
prev_color="$(printf '%s' "$prev_line" | awk '{print $3}')"
[ -n "$cur_tag" ] && [ -n "$prev_tag" ] && [ -n "$prev_color" ] || {
  echo "发布记录格式异常，请人工检查 $STATE" >&2; exit 1; }

nginx_color="$(grep -oE 'server app-(blue|green):8000' "$ACTIVE_CONF" | head -1 | cut -d' ' -f2 | cut -d: -f1)"
nginx_color="${nginx_color:-app-blue}"
step "记录里的当前版 $cur_color（$cur_tag），nginx 指向 $nginx_color"
if [ "$nginx_color" != "$cur_color" ]; then
  echo "nginx 上游（$nginx_color）与发布记录（$cur_color）不一致，先人工核对，不自动回滚" >&2
  exit 1
fi
if [ "$prev_color" = "$cur_color" ] && [ "$prev_tag" = "$cur_tag" ]; then
  echo "上一版与当前版相同（$cur_color $cur_tag），无需回滚" >&2
  exit 1
fi

step "回滚目标：$prev_color（tag $prev_tag）"
if ! docker image inspect "study-buddy:$prev_tag" >/dev/null 2>&1; then
  echo "镜像 study-buddy:$prev_tag 不存在，当前版 $cur_color 未动" >&2
  exit 1
fi
step "上一版镜像存在，开始停当前版"

switched=0

# 失败收口：停上一版 → 起回当前版 → nginx 上游回到当前版（切过流才需要）→ 记 failed → 退出 1
# 不做这步的话 nginx 指向前一版而记录还停在当前版，下次回滚会被一致性校验挡住，只能人工改文件
abort_rollback() { # $1=失败原因
  step "回滚失败：$1"
  step "停上一版 $prev_color"
  compose_for "$prev_color" stop "$prev_color" >/dev/null 2>&1 || true
  step "把当前版 $cur_color（$cur_tag）起回来"
  IMAGE_TAG="$cur_tag" compose_for "$cur_color" up -d --no-deps "$cur_color" >/dev/null
  if restored="$(wait_ok "$(port_of "$cur_color")")"; then
    step "当前版已恢复：$restored"
  else
    step "当前版恢复后仍不健康，需人工介入"
  fi
  if [ "$switched" -eq 1 ]; then
    step "nginx 上游切回 $cur_color 并 reload"
    render_active "$cur_color"
    docker compose -f "$COMPOSE_FILE" exec -T gateway nginx -s reload >/dev/null \
      || step "nginx reload 失败，需人工检查网关"
  else
    step "nginx 上游保持 $nginx_color 不动"
  fi
  printf '%s %s %s failed\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$prev_tag" "$prev_color" >> "$STATE"
  exit 1
}

stop_at=$(date +%s)
step "停当前版 $cur_color（$cur_tag），从这里开始计停机"
compose_for "$cur_color" stop "$cur_color" >/dev/null 2>&1 || true

step "起上一版 $prev_color（tag $prev_tag）"
IMAGE_TAG="$prev_tag" compose_for "$prev_color" up -d --no-deps "$prev_color" >/dev/null

step "健康门：轮询 127.0.0.1:$(port_of "$prev_color")/api/health，要求 200 且 status=ok"
if body="$(wait_ok "$(port_of "$prev_color")")"; then
  step "健康门通过：$body"
else
  abort_rollback "上一版健康门未通过（$(port_of "$prev_color") 连续 ${HEALTH_TIMEOUT}s 未返回 status=ok）"
fi

step "切 nginx 上游 → $prev_color 并 reload"
render_active "$prev_color"
switched=1
docker compose -f "$COMPOSE_FILE" exec -T gateway nginx -s reload >/dev/null
upstream_line="$(docker compose -f "$COMPOSE_FILE" exec -T gateway nginx -T 2>/dev/null | grep -m1 'server app-')"
step "网关当前上游：${upstream_line:-（读取失败）}"

gw_body="$(curl -fsS --connect-timeout 2 --max-time 10 "$GATEWAY_URL" 2>/dev/null || true)"
downtime=$(( $(date +%s) - stop_at ))
if ! is_ok "$gw_body"; then
  abort_rollback "切流后网关侧健康不是 ok（$gw_body）"
fi

printf '%s %s %s rollback downtime=%ss\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$prev_tag" "$prev_color" "$downtime" >> "$STATE"
step "回滚完成：$prev_color（tag $prev_tag）在服务，停机 ${downtime}s，原 $cur_color 已停"
