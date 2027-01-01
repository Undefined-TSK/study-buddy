"""轻量安全扫描：只用标准库，检查仓库里能静态确认的硬伤。

退出码 0 = 通过；1 = 存在阻断项。任何一条命中都会阻断质量门。
"""

from __future__ import annotations

import re
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
SCAN_TARGETS = [
    "backend/app",
    "frontend/src",
    "scripts",
    "deploy",
    "docker-compose.dev.yml",
    "docker-compose.staging.yml",
    "docker-compose.prod.yml",
    "Dockerfile",
]
SKIP_DIRS = {".git", "node_modules", "vendor", "dist", "storage", "__pycache__"}
SUFFIXES = {".py", ".ts", ".tsx", ".sh", ".yml", ".yaml", ".conf", ".js", ".mjs"}
MAX_BYTES = 400_000


class Rule:
    def __init__(self, code: str, message: str, pattern: re.Pattern[str]) -> None:
        self.code = code
        self.message = message
        self.pattern = pattern


RULES = [
    Rule(
        "SEC001",
        "疑似硬编码密钥，配置必须来自环境变量",
        re.compile(
            r"(?i)\b(api[_-]?key|apikey|secret|token|password|passwd)\b\s*[=:]\s*"
            r"[\"'][^\"'{}$\s]{12,}[\"']"
        ),
    ),
    Rule(
        "SEC002",
        "疑似真实模型厂商密钥字面量",
        re.compile(r"\bsk-[A-Za-z0-9_\-]{16,}"),
    ),
    Rule(
        "SEC003",
        "except 后直接 pass，异常被静默吞掉",
        re.compile(r"except[^\n]*:\s*\n\s*pass\b"),
    ),
    Rule(
        "SEC004",
        "生产代码不得开 debug 开关",
        re.compile(r"\bdebug\s*=\s*True\b"),
    ),
    Rule(
        "SEC005",
        "SQL 用 f-string 拼接，存在注入风险",
        re.compile(r"(?i)execute\(\s*f[\"']"),
    ),
    Rule(
        "SEC006",
        "日志可能输出密钥类字段",
        re.compile(r"(?i)(logger?\.(?:info|debug|warning|error)\([^\n]*)(api_key|password|secret)\b"),
    ),
]


def iter_files() -> list[Path]:
    files: list[Path] = []
    for target in SCAN_TARGETS:
        path = ROOT / target
        if path.is_file():
            files.append(path)
        elif path.is_dir():
            for item in sorted(path.rglob("*")):
                if not item.is_file() or item.suffix not in SUFFIXES:
                    continue
                if any(part in SKIP_DIRS for part in item.relative_to(ROOT).parts):
                    continue
                if item.stat().st_size > MAX_BYTES:
                    continue
                files.append(item)
    return files


def check_leaked_env_files() -> list[str]:
    problems: list[str] = []
    for item in sorted(ROOT.rglob(".env*")):
        if not item.is_file():
            continue
        name = item.name
        if ".example" in name or ".sample" in name:
            continue
        if any(part in {"node_modules", "vendor", "dist"} for part in item.relative_to(ROOT).parts):
            continue
        problems.append(f"{item.relative_to(ROOT)}:SEC007 真实 .env 文件不得留在仓库内")
    return problems


def check_dockerignore() -> list[str]:
    dockerignore = ROOT / ".dockerignore"
    if not dockerignore.is_file():
        return [".dockerignore:SEC008 缺少 .dockerignore，镜像可能带入 .env 与 storage"]
    content = dockerignore.read_text(encoding="utf-8")
    missing = [item for item in (".env", "storage", "node_modules", "vendor") if item not in content]
    if missing:
        return [f".dockerignore:SEC008 未排除：{', '.join(missing)}"]
    return []


def main() -> int:
    findings: list[str] = []
    scanned = iter_files()
    for path in scanned:
        text = path.read_text(encoding="utf-8", errors="replace")
        rel = path.relative_to(ROOT)
        for rule in RULES:
            for match in rule.pattern.finditer(text):
                line = text.count("\n", 0, match.start()) + 1
                findings.append(f"{rel}:{line}:{rule.code} {rule.message}")

    findings.extend(check_leaked_env_files())
    findings.extend(check_dockerignore())

    for item in findings:
        print(item)
    print(f"\n扫描 {len(scanned)} 个文件，命中 {len(findings)} 项")
    if findings:
        print("安全扫描未通过，阻断合并")
        return 1
    print("安全扫描通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
