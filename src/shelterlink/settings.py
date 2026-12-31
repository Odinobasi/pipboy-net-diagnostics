"""Persisted user settings, including the Xfinity plan comparison."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import Any

from .hosts_guard import assert_write_allowed
from .paths import settings_path

# Current Xfinity residential tiers. Upload depends on the node at the address:
# older sub-split areas are commonly ~35 Mbps up; mid-split areas are often
# ~100 Mbps up on 1 Gig / 1.2 Gig and ~250 Mbps on 2 Gig; DOCSIS 4.0 / FDX
# and fiber markets can be symmetrical.
# Sources:
# - Xfinity support, gigabit upload "up to 35 Mbps":
#   https://www.xfinity.com/support/articles/get-most-from-xfinity-gigabit-internet-service
# - FCC broadband labels for Xfinity (examples of 35, 100, 250, and symmetrical upload):
#   https://www.xfinity.com/.well-known/broadband-labels/
# - cabletv.com Xfinity plan table, verified Dec 2026 (1 Gig 1000/100 in upgraded marketing).
XFINITY_PLANS = [
    {"name": "Xfinity 300 Mbps (typical upload 35)", "down": 300, "up": 35, "up_floor": 20},
    {"name": "Xfinity 300 Mbps (mid-split upload 100)", "down": 300, "up": 100, "up_floor": 40},
    {"name": "Xfinity 500 Mbps (typical upload 35)", "down": 500, "up": 35, "up_floor": 20},
    {"name": "Xfinity 500 Mbps (mid-split upload 100)", "down": 500, "up": 100, "up_floor": 40},
    {"name": "Xfinity 1 Gig (typical upload 35)", "down": 1000, "up": 35, "up_floor": 20},
    {"name": "Xfinity 1 Gig (mid-split upload 100)", "down": 1000, "up": 100, "up_floor": 40},
    {"name": "Xfinity 1 Gig (symmetrical / FDX)", "down": 1000, "up": 1000, "up_floor": 400},
    {"name": "Xfinity 1.2 Gig (typical upload 35)", "down": 1200, "up": 35, "up_floor": 20},
    {"name": "Xfinity 1.2 Gig (mid-split upload 100)", "down": 1200, "up": 100, "up_floor": 40},
    {"name": "Xfinity 2 Gig (upload 250)", "down": 2200, "up": 250, "up_floor": 80},
    {"name": "Xfinity 2 Gig (symmetrical / FDX)", "down": 2200, "up": 2200, "up_floor": 800},
]

# Conservative default: many gigabit addresses are still provisioned near 35 Mbps up.
DEFAULT_PLAN = XFINITY_PLANS[4]
SETTINGS_SCHEMA = 2


@dataclass
class Settings:
    plan_name: str = DEFAULT_PLAN["name"]
    plan_down_mbps: float = float(DEFAULT_PLAN["down"])
    plan_up_mbps: float = float(DEFAULT_PLAN["up"])
    plan_up_floor_mbps: float = float(DEFAULT_PLAN["up_floor"])
    mute: bool = False
    window_width: int = 1280
    window_height: int = 800
    window_x: int | None = None
    window_y: int | None = None
    preferred_dns: str = "1.1.1.1"
    last_adapter: str = ""
    modem_model: str = ""
    ookla_license_accepted: bool = False
    ookla_server_id: str = ""
    schema: int = SETTINGS_SCHEMA
    extra: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _migrate(data: dict[str, Any]) -> dict[str, Any]:
    if int(data.get("schema") or 1) >= SETTINGS_SCHEMA:
        return data
    # v1.0.0 defaulted every gigabit plan to 100 Mbps up, which is wrong for
    # many addresses. Move that old default to the conservative 35 Mbps tier.
    if data.get("plan_name") in {"Xfinity 1 Gig", "Xfinity Gigabit"} and float(data.get("plan_up_mbps") or 0) == 100:
        data["plan_name"] = DEFAULT_PLAN["name"]
        data["plan_down_mbps"] = DEFAULT_PLAN["down"]
        data["plan_up_mbps"] = DEFAULT_PLAN["up"]
        data["plan_up_floor_mbps"] = DEFAULT_PLAN["up_floor"]
    data["schema"] = SETTINGS_SCHEMA
    return data


def load_settings() -> Settings:
    path = settings_path()
    if not path.exists():
        return Settings()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return Settings()
    data = _migrate(data)
    known = {k: data[k] for k in Settings.__dataclass_fields__ if k in data}
    return Settings(**known)


def save_settings(settings: Settings) -> None:
    settings.schema = SETTINGS_SCHEMA
    path = settings_path()
    assert_write_allowed(path)
    path.write_text(json.dumps(settings.to_dict(), indent=2), encoding="utf-8")


def plan_up_floor(plan_name: str, plan_up: float) -> float:
    for plan in XFINITY_PLANS:
        if plan["name"] == plan_name:
            return float(plan["up_floor"])
    return max(10.0, plan_up * 0.4)
