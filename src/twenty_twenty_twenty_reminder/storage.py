from __future__ import annotations

import hashlib
import json
import os
import shutil
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any


def backup_file_once(path: Path, *, label: str) -> Path | None:
    """Keep one content-addressed backup without repeatedly copying bad data."""

    try:
        content = path.read_bytes()
    except OSError:
        return None
    digest = hashlib.sha256(content).hexdigest()[:12]
    backup_path = path.with_name(f"{path.name}.{label}-{digest}.bak")
    if backup_path.exists():
        return backup_path
    try:
        shutil.copy2(path, backup_path)
    except OSError:
        return None
    return backup_path


def load_json_object(path: Path, *, backup_invalid: bool = True) -> dict[str, Any] | None:
    if not path.exists():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        if backup_invalid:
            backup_file_once(path, label="corrupt")
        return None
    except OSError:
        return None
    if not isinstance(payload, dict):
        if backup_invalid:
            backup_file_once(path, label="invalid")
        return None
    return payload


def atomic_write_json(path: Path, data: dict[str, Any]) -> None:
    """Atomically replace JSON and clean up temporary files after failures."""

    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(data, ensure_ascii=False, indent=2)
    temp_path: Path | None = None
    try:
        with NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as temp_file:
            temp_file.write(payload)
            temp_file.write("\n")
            temp_file.flush()
            os.fsync(temp_file.fileno())
            temp_path = Path(temp_file.name)
        temp_path.replace(path)
    finally:
        if temp_path is not None and temp_path.exists():
            try:
                temp_path.unlink()
            except OSError:
                pass
