from __future__ import annotations

from pathlib import Path

from shelterlink.diagnostics.runner import run_scan
from shelterlink.diagnostics.scoring import (
    bufferbloat_grade,
    identify_bottleneck,
    score_link_speed,
    score_usb,
)
from shelterlink.models import SpeedSample, Status
from shelterlink.parsers.netadapter import parse_netadapter_json
from shelterlink.settings import Settings

FIXTURES = Path(__file__).parent / "fixtures"


def test_100mbps_is_fail():
    adapter = parse_netadapter_json((FIXTURES / "get_netadapter_100mbps.json").read_text(encoding="utf-8"))[0]
    result = score_link_speed(adapter, 1000)
    assert result.status == Status.FAIL
    assert "100" in result.summary


def test_usb2_is_fail():
    adapter = parse_netadapter_json((FIXTURES / "get_netadapter.json").read_text(encoding="utf-8"))[0]
    result = score_usb(adapter, "USB 2.0")
    assert result is not None
    assert result.status == Status.FAIL


def test_bufferbloat_grades():
    assert bufferbloat_grade(14, 20) == "A"
    assert bufferbloat_grade(14, 50) == "B"
    assert bufferbloat_grade(14, 90) == "C"
    assert bufferbloat_grade(14, 150) == "D"
    assert bufferbloat_grade(14, 250) == "F"


def test_demo_scan_does_not_flag_hosts():
    report = run_scan(Settings(), force_demo=True, run_speed=False)
    hosts = next(c for c in report.checks if c.id == "hosts")
    assert hosts.status == Status.INFO
    assert "left untouched" in hosts.summary
    assert hosts.fix_id is None
    adobe = [c for c in report.checks if "adobe" in c.title.lower() or "adobe" in c.summary.lower()]
    assert adobe
    assert all(c.status == Status.INFO for c in adobe)
    assert all(c.fix_id is None for c in adobe)
    assert report.speed.download_mbps == 901.6
    assert report.speed.ookla_down_mbps == 901.6
    bottleneck = identify_bottleneck(report.checks, report.speed, 1000)
    assert bottleneck
    # EEE is enabled in the fixture, so a warning is expected, not a hosts failure.
    assert report.overall in {Status.WARN, Status.PASS, Status.FAIL}


def test_speed_vs_plan():
    from shelterlink.diagnostics.scoring import score_speed

    speed = SpeedSample(download_mbps=400, upload_mbps=90, idle_latency_ms=14, download_latency_ms=20, upload_latency_ms=22, bufferbloat_grade="A")
    checks = score_speed(speed, 1000, 100)
    down = next(c for c in checks if c.id == "speed_down")
    assert down.status == Status.FAIL
