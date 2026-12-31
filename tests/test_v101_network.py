from __future__ import annotations

from pathlib import Path

from shelterlink.cmd import run_command
from shelterlink.diagnostics.scoring import score_double_nat, score_link_speed, score_modem, score_services
from shelterlink.models import Status
from shelterlink.parsers.netadapter import parse_netadapter_json
from shelterlink.parsers.ping import parse_ping
from shelterlink.parsers.tracert import classify_nat, detect_double_nat, parse_tracert
from shelterlink.settings import Settings

FIXTURES = Path(__file__).parent / "fixtures"


def read(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def test_ping_submillisecond_displays_less_than_one():
    result = parse_ping(read("ping_subms.txt"), target="192.168.86.1")
    assert result.received == 4
    assert result.sub_ms is True
    assert result.format_avg() == "<1 ms"


def test_command_timeout_does_not_raise():
    code, _out, err = run_command(["python3", "-c", "import time; time.sleep(2)"], timeout=0.2)
    assert code == 124
    assert "timed out" in err


def test_google_wifi_hops_are_not_double_nat():
    hops = parse_tracert(read("tracert_google_wifi.txt"))
    result = classify_nat(hops, "192.168.86.1")
    assert result["kind"] == "isp_private"
    flagged, _note = detect_double_nat(hops, "192.168.86.1")
    assert flagged is False
    check = score_double_nat(hops, "192.168.86.1")
    assert check.status == Status.INFO
    assert "ISP network uses private addressing" in check.summary


def test_second_home_router_still_warns():
    hops = parse_tracert(read("tracert_double_nat.txt"))
    check = score_double_nat(hops, "192.168.1.1")
    assert check.status == Status.WARN


def test_nlasvc_stopped_is_not_a_failure():
    result = score_services(
        {"Dhcp": "Running", "Dnscache": "Running", "NlaSvc": "Stopped", "nsi": "Running"},
        {"Dhcp": "Automatic", "Dnscache": "Automatic", "NlaSvc": "Manual", "nsi": "Automatic"},
        "Internet",
    )
    assert result.status == Status.PASS


def test_100mbps_mentions_splitter():
    adapter = parse_netadapter_json(read("get_netadapter_100mbps.json"))[0]
    result = score_link_speed(adapter, 1000)
    assert "splitter" in result.advice.lower()
    assert "gigabit switch" in result.advice.lower()


def test_modem_advice_when_download_well_under_plan():
    result = score_modem(597, 1000, "SB6183", {"reachable": False})
    assert result.status == Status.WARN
    assert "600-680" in result.advice


def test_default_plan_upload_is_conservative():
    settings = Settings()
    assert settings.plan_down_mbps == 1000
    assert settings.plan_up_mbps == 35
