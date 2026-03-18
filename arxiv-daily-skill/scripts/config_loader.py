from __future__ import annotations

import os
from pathlib import Path


SKILL_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_ENV_PATHS = [
    SKILL_ROOT / ".env.local",
    SKILL_ROOT / ".env",
    Path.home() / ".zotero_env",
]
_LOADED = False
_LOADED_PATHS: list[Path] = []


def load_runtime_env(paths: list[Path] | None = None) -> list[Path]:
    global _LOADED
    global _LOADED_PATHS

    if _LOADED:
        return list(_LOADED_PATHS)

    loaded_paths: list[Path] = []
    for path in paths or DEFAULT_ENV_PATHS:
        if not path.exists():
            continue
        for raw_line in path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("export "):
                line = line[len("export ") :]
            if "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            if not key:
                continue
            os.environ.setdefault(key, value)
        loaded_paths.append(path)

    _LOADED_PATHS = loaded_paths
    _LOADED = True
    return list(_LOADED_PATHS)


def parse_csv_setting(value: str | None) -> list[str]:
    if not value:
        return []
    return [item.strip() for item in value.split(",") if item.strip()]
