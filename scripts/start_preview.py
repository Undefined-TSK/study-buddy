"""本地预览：后台拉起 uvicorn，同源托管 frontend/dist，并等待 /api/health 就绪。

跨平台（Windows / Linux 同源）。默认只监听 127.0.0.1；
需要局域网访问时设 PREVIEW_HOST=0.0.0.0。

用法：python scripts/start_preview.py
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / "backend"
STORAGE = BACKEND / "storage"
DIST_INDEX = ROOT / "frontend" / "dist" / "index.html"
HOST = os.getenv("PREVIEW_HOST", "127.0.0.1")
PORT = os.getenv("PREVIEW_PORT", "5173")
BASE_URL = f"http://127.0.0.1:{PORT}"


def is_healthy() -> bool:
    try:
        with urllib.request.urlopen(f"{BASE_URL}/api/health", timeout=2) as response:
            return response.status == 200
    except (urllib.error.URLError, TimeoutError, ConnectionError):
        return False


def main() -> int:
    if is_healthy():
        print(f"Preview is already running at {BASE_URL}")
        return 0

    if not DIST_INDEX.is_file():
        print("缺少前端构建产物 frontend/dist，请先在 frontend/ 下执行 npm run build", file=sys.stderr)
        return 1

    (STORAGE / "logs").mkdir(parents=True, exist_ok=True)
    (STORAGE / "runtime").mkdir(parents=True, exist_ok=True)

    env = os.environ.copy()
    env.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
    if not env.get("LLM_BASE_URL"):
        env.setdefault("LLM_BASE_URL", "http://127.0.0.1:11434/v1")
        env.setdefault("LLM_API_KEY", "ollama")
        env.setdefault("LLM_MODEL", "qwen3.5:9b")
        env.setdefault("LLM_VISION_MODEL", "qwen3-vl:8b-instruct")
        env.setdefault("LLM_VISION_REASONING_EFFORT", "none")
    log_path = STORAGE / "logs" / "preview.log"
    options: dict = {
        "cwd": BACKEND,
        "env": env,
        "stdin": subprocess.DEVNULL,
        "stdout": log_path.open("ab"),
        "stderr": subprocess.STDOUT,
    }
    if sys.platform == "win32":
        options["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS
    else:
        options["start_new_session"] = True

    process = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", HOST, "--port", str(PORT)],
        **options,
    )
    (STORAGE / "runtime" / "preview.pid").write_text(str(process.pid), encoding="utf-8")

    for _ in range(40):
        if is_healthy():
            print(f"Preview started at {BASE_URL}")
            return 0
        if process.poll() is not None:
            break
        time.sleep(1)

    print(f"Preview failed to start. See {log_path}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
