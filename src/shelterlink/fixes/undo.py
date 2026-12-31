"""Record prior values so every applied fix can be undone."""

from __future__ import annotations

import json
from typing import Any

from ..hosts_guard import assert_write_allowed
from ..paths import undo_path


def load_undo() -> list[dict[str, Any]]:
    path = undo_path()
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    return data if isinstance(data, list) else []


def save_undo(records: list[dict[str, Any]]) -> None:
    path = undo_path()
    assert_write_allowed(path)
    path.write_text(json.dumps(records, indent=2), encoding="utf-8")


def push_undo(record: dict[str, Any]) -> None:
    records = load_undo()
    records.append(record)
    save_undo(records[-40:])


def pop_undo() -> dict[str, Any] | None:
    records = load_undo()
    if not records:
        return None
    last = records.pop()
    save_undo(records)
    return last
