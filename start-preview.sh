#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND="$ROOT/backend"
STORAGE="$BACKEND/storage"
PORT=5173

if curl -fsS "http://127.0.0.1:${PORT}/api/health" >/dev/null 2>&1; then
  echo "Preview is already running at http://localhost:${PORT}"
  exit 0
fi

mkdir -p "$STORAGE/logs" "$STORAGE/runtime"
cd "$BACKEND"
# setsid 让进程脱离当前终端的进程组，PPID 变为 1，避免随命令结束被回收
setsid nohup env PYTHONPATH="$BACKEND/vendor" HF_ENDPOINT="${HF_ENDPOINT:-https://hf-mirror.com}" \
  python3 -m uvicorn app.main:app --host 0.0.0.0 --port "$PORT" \
  > "$STORAGE/logs/preview.log" 2>&1 < /dev/null &
echo $! > "$STORAGE/runtime/preview.pid"
disown 2>/dev/null || true

for _ in $(seq 1 40); do
  if curl -fsS "http://127.0.0.1:${PORT}/api/health" >/dev/null 2>&1; then
    echo "Preview started at http://localhost:${PORT}"
    exit 0
  fi
  sleep 1
done

echo "Preview failed to start. See $STORAGE/logs/preview.log" >&2
exit 1
