"""Fixture-backed snapshot used for GUI preview and non-Windows runs."""

from __future__ import annotations

from pathlib import Path

from ..paths import bundle_root


def fixtures_dir() -> Path:
    bundled = bundle_root() / "tests" / "fixtures"
    if bundled.exists():
        return bundled
    return Path(__file__).resolve().parents[3] / "tests" / "fixtures"


def read_fixture(name: str) -> str:
    return (fixtures_dir() / name).read_text(encoding="utf-8")


def demo_snapshot() -> dict:
    return {
        "demo": True,
        "hostname": "SHELTER-PC",
        "ipconfig": read_fixture("ipconfig_all.txt"),
        "netadapter": read_fixture("get_netadapter.json"),
        "advanced": read_fixture("get_netadapter_advanced.json"),
        "stats": read_fixture("get_netadapter_stats.json"),
        "tcp": read_fixture("netsh_int_tcp_show_global.txt"),
        "route": read_fixture("route_print.txt"),
        "tracert": read_fixture("tracert.txt"),
        "ping_gateway": read_fixture("ping_gateway.txt"),
        "hosts": read_fixture("hosts_adobe.txt"),
        "usb_speed": "USB 3.0 SuperSpeed",
        "proxy": {"enabled": False, "server": ""},
        "public_ip": "73.162.10.20",
        "isp": "Comcast Cable Communications, LLC",
        "org": "Xfinity",
        "gateway_model": "Xfinity XB7 Gateway",
        "modem": {"reachable": False},
        "upnp": True,
        "mtu": 1500,
        "dns_timings": {
            "example.com": {"current": 28.0, "cloudflare": 18.0, "google": 22.0, "quad9": 24.0},
            "cloudflare.com": {"current": 31.0, "cloudflare": 16.0, "google": 20.0, "quad9": 21.0},
        },
        "internet_pings": {
            "1.1.1.1": {"avg": 14.0, "jitter": 1.2, "loss": 0.0},
            "8.8.8.8": {"avg": 16.0, "jitter": 1.5, "loss": 0.0},
            "9.9.9.9": {"avg": 18.0, "jitter": 2.0, "loss": 0.0},
        },
        "speed": {
            "download_mbps": 901.6,
            "upload_mbps": 41.9,
            "ookla_down_mbps": 901.6,
            "ookla_up_mbps": 41.9,
            "ookla_server": "Comcast Richmond, VA",
            "idle_latency_ms": 14.0,
            "download_latency_ms": 28.0,
            "upload_latency_ms": 36.0,
            "ndt7_down_mbps": 726.8,
            "ndt7_up_mbps": 40.8,
        },
        "tcp_extra": {
            "network_throttling_index": 10,
            "qos_reserved_percent": 0,
            "delivery_opt_mbps": None,
        },
        "services": {
            "Dhcp": "Running",
            "Dnscache": "Running",
            "NlaSvc": "Stopped",
            "nsi": "Running",
            "WlanSvc": "Running",
        },
        "service_start": {
            "Dhcp": "Automatic",
            "Dnscache": "Automatic",
            "NlaSvc": "Manual",
            "nsi": "Automatic",
            "WlanSvc": "Manual",
        },
        "connectivity": "Internet",
        "firewall": "Private: On",
        "hogs": [
            {"name": "chrome.exe", "mbps": 1.2},
            {"name": "steam.exe", "mbps": 0.4},
        ],
        "driver_date": "2024-06-12",
    }
