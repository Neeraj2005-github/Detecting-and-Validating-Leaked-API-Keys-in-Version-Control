"""Versioned, write-once paths for local experimental evidence."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from tempfile import mkdtemp
from typing import Any

DEFAULT_ROOT = Path(__file__).resolve().parents[2] / "runtime" / "experiments"


def new_run_directory(kind: str) -> Path:
    root = Path(os.environ.get("SHD_EXPERIMENT_ROOT", DEFAULT_ROOT)).resolve() / "v1"
    root.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    return Path(mkdtemp(prefix=f"{kind}-{stamp}-", dir=root))


def write_json_once(path: Path, payload: Any) -> None:
    write_text_once(path, json.dumps(payload, indent=2, sort_keys=True, default=str) + "\n")


def write_text_once(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as output:
        output.write(content)
