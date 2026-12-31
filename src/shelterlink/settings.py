"""Persisted user settings, including the Xfinity plan comparison."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import Any

from .hosts_guard import assert_write_allowed
from .paths import settings_path

# Xfinity 2026 advertised tiers (availability varies by market).
XFINITY_PLANS = [
    {"name": "Xfinity 300 Mbps", "down": 300, "up": 100},
    {"name": "Xfinity 500 Mbps", "down": 500, "up": 100},
    {"name": "Xfinity 1 Gig", "down": 1000, "up": 100},
    {"name": "Xfinity 1.2 Gig", "down": 1200, "up": 100},
    {"name": "Xfinity 2 Gig", "down": 2200, "up": 250},
]


@dataclass
class Settings:
    plan_name: str = "Xfinity 1 Gig"
    plan_down_mbps: float = 1000.0
    plan_up_mbps: float = 100.0
    mute: bool = False
    window_width: int = 1280
    window_height: int = 800
    window_x: int | None = None
    window_y: int | None = None
    preferred_dns: str = "1.1.1.1"
    last_adapter: str = ""
    extra: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def load_settings() -> Settings:
    path = settings_path()
    if not path.exists():
        return Settings()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return Settings()
    known = {k: data[k] for k in Settings.__dataclass_fields__ if k in data}
    return Settings(**known)


def save_settings(settings: Settings) -> None:
    path = settings_path()
    assert_write_allowed(path)
    path.write_text(json.dumps(settings.to_dict(), indent=2), encoding="utf-8")
