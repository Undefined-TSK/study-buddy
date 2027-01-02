"""唯一配置入口：只读环境变量，启动时校验。

缺值或非法值直接抛 `ConfigError`，让服务启动失败，而不是运行到一半才报错。
"""

import os
from dataclasses import dataclass, field
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
DEFAULT_STORAGE_DIR = BACKEND_DIR / "storage"
DEFAULT_MODELS_DIR = DEFAULT_STORAGE_DIR / "models"
APP_VERSION = "0.6.0"
VALID_ENVS = ("dev", "staging", "prod")


class ConfigError(RuntimeError):
    pass


def _env_path(name: str, default: Path) -> Path:
    return Path(os.getenv(name, str(default))).resolve()


def _env_int(name: str, default: int, *, minimum: int = 1) -> int:
    raw = os.getenv(name)
    if raw is None or raw == "":
        return default
    try:
        value = int(raw)
    except ValueError as error:
        raise ConfigError(f"{name} 必须是整数，当前值：{raw!r}") from error
    if value < minimum:
        raise ConfigError(f"{name} 必须 >= {minimum}，当前值：{value}")
    return value


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or raw == "":
        return default
    normalized = raw.strip().lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    raise ConfigError(f"{name} 必须是布尔值（1/0/true/false），当前值：{raw!r}")


def _env_origins(default: tuple[str, ...]) -> tuple[str, ...]:
    raw = os.getenv("CORS_ORIGINS")
    if raw is None or raw.strip() == "":
        return default
    origins = tuple(item.strip() for item in raw.split(",") if item.strip())
    for origin in origins:
        if not origin.startswith(("http://", "https://")):
            raise ConfigError(f"CORS_ORIGINS 含非法来源：{origin!r}")
    return origins


@dataclass(slots=True)
class Settings:
    env: str = field(default_factory=lambda: os.getenv("APP_ENV", "dev"))
    database_url: str = field(
        default_factory=lambda: os.getenv(
            "DATABASE_URL", f"sqlite:///{DEFAULT_STORAGE_DIR / 'app.db'}"
        )
    )
    storage_dir: Path = field(
        default_factory=lambda: _env_path("STORAGE_DIR", DEFAULT_STORAGE_DIR)
    )
    qdrant_path: Path = field(
        default_factory=lambda: _env_path(
            "QDRANT_PATH",
            Path(os.getenv("STORAGE_DIR", str(DEFAULT_STORAGE_DIR))) / "qdrant",
        )
    )
    vector_dimensions: int = field(
        default_factory=lambda: _env_int("VECTOR_DIMENSIONS", 512)
    )
    models_dir: Path = field(
        default_factory=lambda: _env_path("MODELS_DIR", DEFAULT_MODELS_DIR)
    )
    max_document_size_bytes: int = field(
        default_factory=lambda: _env_int("MAX_DOCUMENT_SIZE_BYTES", 25 * 1024 * 1024)
    )
    auto_ingest: bool = field(default_factory=lambda: _env_bool("AUTO_INGEST", True))
    log_level: str = field(default_factory=lambda: os.getenv("LOG_LEVEL", "INFO").upper())
    frontend_dist: Path = BACKEND_DIR.parent / "frontend" / "dist"
    cors_origins: tuple[str, ...] = field(
        default_factory=lambda: _env_origins(
            ("http://localhost:5173", "http://127.0.0.1:5173")
        )
    )
    llm_base_url: str | None = field(default_factory=lambda: os.getenv("LLM_BASE_URL"))
    llm_api_key: str | None = field(default_factory=lambda: os.getenv("LLM_API_KEY"))
    llm_model: str = field(
        default_factory=lambda: os.getenv("LLM_MODEL", "qwen3.5:9b")
    )
    llm_reasoning_effort: str | None = field(
        default_factory=lambda: os.getenv("LLM_REASONING_EFFORT") or None
    )
    llm_vision_model: str = field(
        default_factory=lambda: os.getenv("LLM_VISION_MODEL", "qwen3-vl:8b-instruct")
    )
    llm_vision_reasoning_effort: str | None = field(
        default_factory=lambda: os.getenv("LLM_VISION_REASONING_EFFORT") or None
    )
    llm_timeout_seconds: int = field(
        default_factory=lambda: _env_int("LLM_TIMEOUT_SECONDS", 300)
    )

    def __post_init__(self) -> None:
        self.validate()

    def validate(self) -> None:
        if self.env not in VALID_ENVS:
            raise ConfigError(
                f"APP_ENV 必须是 {VALID_ENVS} 之一，当前值：{self.env!r}"
            )
        if self.vector_dimensions <= 0:
            raise ConfigError("VECTOR_DIMENSIONS 必须是正整数")
        if self.max_document_size_bytes <= 0:
            raise ConfigError("MAX_DOCUMENT_SIZE_BYTES 必须是正整数")

    def ensure_storage(self) -> None:
        try:
            self.storage_dir.mkdir(parents=True, exist_ok=True)
            probe = self.storage_dir / ".write-probe"
            probe.write_text("ok", encoding="utf-8")
            probe.unlink()
        except OSError as error:
            raise ConfigError(
                f"STORAGE_DIR 不可写：{self.storage_dir}（{error}）"
            ) from error

    @property
    def is_production(self) -> bool:
        return self.env == "prod"
