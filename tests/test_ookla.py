from __future__ import annotations

from pathlib import Path

from shelterlink.diagnostics.ookla import OOKLA_ZIP_URL, parse_ookla_json
from shelterlink.diagnostics.scoring import score_speed
from shelterlink.models import SpeedSample, Status

FIXTURES = Path(__file__).parent / "fixtures"


def test_official_ookla_url_is_not_bundled_path():
    assert OOKLA_ZIP_URL.startswith("https://install.speedtest.net/app/cli/")
    assert OOKLA_ZIP_URL.endswith("win64.zip")


def test_parse_ookla_json_bandwidth_bytes():
    parsed = parse_ookla_json((FIXTURES / "ookla_result.json").read_text(encoding="utf-8"))
    assert parsed["download_mbps"] == 901.58
    assert parsed["upload_mbps"] == 41.88
    assert parsed["latency_ms"] == 12.0
    assert "Richmond" in parsed["server"]


def test_900_mbps_on_gigabit_link_passes():
    speed = SpeedSample(
        download_mbps=901.58,
        upload_mbps=41.88,
        idle_latency_ms=12,
        download_latency_ms=18,
        upload_latency_ms=20,
        bufferbloat_grade="A",
        ookla_down_mbps=901.58,
        ookla_up_mbps=41.88,
        link_mbps=1000,
    )
    checks = score_speed(speed, 1000, 35, up_floor=20)
    down = next(c for c in checks if c.id == "speed_down")
    up = next(c for c in checks if c.id == "speed_up")
    assert down.status == Status.PASS
    assert up.status == Status.PASS
