"""本地存储路径与清理的唯一入口，禁止在别处手工拼路径。"""

import logging
import shutil
from pathlib import Path

logger = logging.getLogger("app.storage")


def spaces_root(storage_dir: Path) -> Path:
    return storage_dir / "spaces"


def space_dir(storage_dir: Path, space_id: str) -> Path:
    return spaces_root(storage_dir) / space_id


def document_file(storage_dir: Path, space_id: str, document_id: str) -> Path:
    return space_dir(storage_dir, space_id) / f"{document_id}.pdf"


def parsed_root(storage_dir: Path) -> Path:
    return storage_dir / "parsed"


def parsed_dir(storage_dir: Path, document_id: str) -> Path:
    return parsed_root(storage_dir) / document_id


def manifest_path(storage_dir: Path, document_id: str) -> Path:
    return parsed_dir(storage_dir, document_id) / "manifest.json"


def remove_file(path: Path) -> bool:
    try:
        path.unlink(missing_ok=True)
    except OSError:
        logger.warning("删除文件失败，保留待补偿清理 path=%s", path, exc_info=True)
        return False
    return True


def remove_tree(path: Path) -> bool:
    if not path.exists():
        return True
    try:
        shutil.rmtree(path)
    except FileNotFoundError:
        return True
    except OSError:
        logger.warning("删除目录失败，保留待补偿清理 path=%s", path, exc_info=True)
        return False
    return True
