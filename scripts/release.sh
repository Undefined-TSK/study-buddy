#!/usr/bin/env bash
# 单色滚动重启发布：同一时刻只跑一色，旧色停掉之后再起新色。
#
# 为什么不能蓝绿并行（已实测证伪，别退回并行方案）：
#   Qdrant 本地模式用 portalocker 锁住 storage 目录，第二进程直接 RuntimeError
#   "Storage folder /data/qdrant is already accessed by another instance"；
#   SQLite 也是单写者。两色共用一份 prod-data 卷，必然有一色起不来。
#
# 流程：校验镜像 → 记旧版本 → 停旧色（开始停机）→ 起新色 → 健康门（HTTP 200 且响应体 status=="ok"）
#       → 切 nginx 上游并 reload → 写 releases.log（含停机秒数）
# 失败：停新色 → 按上一条成功记录的 tag 把旧色起回来 → nginx 上游回到旧色（没切过则不动）→ 记 failed → 退出 1
#
# 约束：迁移在启动时执行，本脚本只用于「代码变更」发布；带表结构变更的发布按 expand-contract 拆成多次（AGENTS.md 第 5 节）。
# 用法：bash scripts/release.sh <image_tag>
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
TAG="${1:-}"

[ -n "$TAG" ] || { echo "用法：bash scripts/release.sh <image_tag>" >&2; exit 2; }
command -v docker >/dev/null 2>&1 || { echo "缺少 docker，无法发布" >&2; exit 1; }
command -v curl >/dev/null 2>&1 || { echo "缺少 curl" >&2; exit 1; }

mkdir -p "$(dirname "$STATE")"

started_at=$(date +%s)
step() { printf '[+%3ss] %s\n' "$(( $(date +%s) - started_at ))" "$*"; }

color_of() { echo "${1#app-}"; }
port_of() { if [ "$1" = "app-blue" ]; then echo 8081; else echo 8082; fi; }

compose_for() { # $1=color，其余参数原样转给 docker compose（少了 "$@" 会把子命令吞掉，命令静默不执行）
  local color="$1"
  shift
  docker compose -f "$COMPOSE_FILE" --profile "$(color_of "$color")" "$@"
}

# 健康门的唯一判据：HTTP 200 且响应体里 status 为 ok（degraded 也算失败，它表示向量库没就绪）
health_body() { curl -fsS --connect-timeout 2 --max-time 5 "http://127.0.0.1:$1/api/health" 2>/dev/null || true; }
is_ok() { printf '%s' "$1" | grep -Eq '"status"[[:space:]]*:[[:space:]]*"ok"'; }
wait_ok() { # $1=port；成功时打印响应体
  local deadline body
  deadline=$(( $(date +%s) + HEALTH_TIMEOUT ))
  while [ "$(date +%s)" -lt "$deadline" ]; do
    body="$(health_body "$1")"
    if is_ok "$body"; then printf '%s' "$body"; return 0; fi
    sleep "$HEALTH_INTERVAL"
  done
  return 1
}

# 从模板重生成 active.conf：用 cat 原地覆盖，保住 bind mount 的 inode（sed -i 会换 inode，容器里读到的还是旧文件）
render_active() { # $1=app-blue|app-green
  local tmp
  tmp="$(mktemp)"
  sed "s/__UPSTREAM__/$1/" "$TEMPLATE" > "$tmp"
  cat "$tmp" > "$ACTIVE_CONF"
  rm -f "$tmp"
}

# releases.log 一行：<utc> <tag> <color> <released|rollback|failed> [downtime=Ns]
# 只有 released / rollback 算「在服务过」的版本；failed 是失败尝试，不参与回滚选版
last_release() {
  [ -f "$STATE" ] || return 0
  awk 'NF>=3 && ($4==""||$4=="released"||$4=="rollback") {line=$0} END{if(line!="")print line}' "$STATE"
}

current="$(grep -oE 'server app-(blue|green):8000' "$ACTIVE_CONF" | head -1 | cut -d' ' -f2 | cut -d: -f1)"
current="${current:-app-blue}"
target="app-blue"
[ "$current" = "app-blue" ] && target="app-green"
switched=0

prev_line="$(last_release)"
prev_tag="$(printf '%s' "$prev_line" | awk '{print $2}')"

# 失败收口：停新色 → 起回旧色 → nginx 上游回到旧色（切过流才需要）→ 记 failed → 退出 1
# 两个失败点（直连健康门、网关侧健康）都走这里，保证「失败后对外仍是发布前的样子」
abort_release() { # $1=失败原因
  step "发布失败：$1"
  step "停新色 $target"
  compose_for "$target" stop "$target" >/dev/null 2>&1 || true
  if [ "$old_running" -eq 1 ] && [ -n "$prev_tag" ]; then
    step "把旧色 $current（$prev_tag）起回来"
    IMAGE_TAG="$prev_tag" compose_for "$current" up -d --no-deps "$current" >/dev/null
    if restored="$(wait_ok "$(port_of "$current")")"; then
      step "旧色已恢复：$restored"
    else
      step "旧色恢复后仍不健康，需人工介入"
    fi
  else
    step "没有可恢复的旧版本（无在跑容器或无发布记录）"
  fi
  if [ "$switched" -eq 1 ]; then
    step "nginx 上游切回 $current 并 reload"
    render_active "$current"
    docker compose -f "$COMPOSE_FILE" exec -T gateway nginx -s reload >/dev/null \
      || step "nginx reload 失败，需人工检查网关"
  else
    step "nginx 上游保持 $current 不动"
  fi
  printf '%s %s %s failed\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$TAG" "$target" >> "$STATE"
  exit 1
}

echo "发布 tag $TAG：旧色 $current${prev_tag:+（$prev_tag）} → 新色 $target"

# 1. 镜像先确认存在，绝不先停旧色再发现镜像不在
step "校验镜像 study-buddy:$TAG"
if ! docker image inspect "study-buddy:$TAG" >/dev/null 2>&1; then
  echo "镜像 study-buddy:$TAG 不存在，旧色 $current 未动" >&2
  exit 1
fi

# 2. 网关常驻
step "确保网关容器在跑"
docker compose -f "$COMPOSE_FILE" up -d --no-deps gateway >/dev/null

# 3. 停旧色：这一步开始停机
old_running=0
if compose_for "$current" ps -q "$current" | grep -q .; then
  old_running=1
  stop_at=$(date +%s)
  step "停旧色 $current，从这里开始计停机"
  compose_for "$current" stop "$current" >/dev/null
else
  stop_at=0
  step "旧色 $current 未在运行，无停机"
fi

# 4. 起新色
step "起新色 $target（tag $TAG）"
IMAGE_TAG="$TAG" compose_for "$target" up -d --no-deps "$target" >/dev/null

# 5. 健康门
step "健康门：轮询 127.0.0.1:$(port_of "$target")/api/health，要求 200 且 status=ok"
if body="$(wait_ok "$(port_of "$target")")"; then
  step "健康门通过：$body"
else
  abort_release "健康门未通过（$(port_of "$target") 连续 ${HEALTH_TIMEOUT}s 未返回 status=ok）"
fi

# 6. 切 nginx 上游
step "切 nginx 上游 → $target 并 reload"
render_active "$target"
switched=1
docker compose -f "$COMPOSE_FILE" exec -T gateway nginx -s reload >/dev/null
upstream_line="$(docker compose -f "$COMPOSE_FILE" exec -T gateway nginx -T 2>/dev/null | grep -m1 'server app-')"
step "网关当前上游：${upstream_line:-（读取失败）}"

# 7. 经网关再确认一次，证明切流后对外可用
gw_body="$(curl -fsS --connect-timeout 2 --max-time 10 "$GATEWAY_URL" 2>/dev/null || true)"
served_at=$(date +%s)
if [ "$stop_at" -gt 0 ]; then downtime=$(( served_at - stop_at )); else downtime=0; fi

if ! is_ok "$gw_body"; then
  abort_release "切流后网关侧健康不是 ok（$gw_body）"
fi

printf '%s %s %s released downtime=%ss\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$TAG" "$target" "$downtime" >> "$STATE"
step "发布完成：$target（tag $TAG）在服务，停机 ${downtime}s，旧色 $current 已停"
