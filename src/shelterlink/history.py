"""Persist past scan summaries for the history chart."""

from __future__ import annotations

import json
from typing import Any

from .hosts_guard import assert_write_allowed
from .models import ScanReport
from .paths import history_path


def load_history() -> list[dict[str, Any]]:
    path = history_path()
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    return data if isinstance(data, list) else []


def append_history(report: ScanReport) -> list[dict[str, Any]]:
    history = load_history()
    history.append(
        {
            "finished_at": report.finished_at,
            "download_mbps": report.speed.download_mbps,
            "upload_mbps": report.speed.upload_mbps,
            "idle_latency_ms": report.speed.idle_latency_ms,
            "bufferbloat_grade": report.speed.bufferbloat_grade,
            "overall": report.overall.value,
            "bottleneck": report.bottleneck,
            "plan_down_mbps": report.plan_down_mbps,
        }
    )
    history = history[-50:]
    path = history_path()
    assert_write_allowed(path)
    path.write_text(json.dumps(history, indent=2), encoding="utf-8")
    return history
