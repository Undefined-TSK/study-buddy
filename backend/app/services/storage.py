"""本地存储路径的唯一拼接入口，禁止在别处手工拼路径。"""

from pathlib import Path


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
