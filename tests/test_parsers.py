from __future__ import annotations

from pathlib import Path

from shelterlink.parsers.ipconfig import active_ipv4_adapters, parse_ipconfig
from shelterlink.parsers.netadapter import (
    looks_usb,
    parse_advanced_json,
    parse_link_speed_bps,
    parse_netadapter_json,
    parse_stats_json,
)
from shelterlink.parsers.netsh_tcp import parse_netsh_tcp_global
from shelterlink.parsers.ping import parse_ping
from shelterlink.parsers.route import parse_route_print
from shelterlink.parsers.tracert import detect_double_nat, parse_tracert

FIXTURES = Path(__file__).parent / "fixtures"


def read(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def test_ipconfig_parser():
    cfg = parse_ipconfig(read("ipconfig_all.txt"))
    assert cfg.host_name == "SHELTER-PC"
    active = active_ipv4_adapters(cfg)
    assert active
    eth = active[0]
    assert eth.ipv4[0] == "10.0.0.42"
    assert eth.gateway == ["10.0.0.1"]
    assert eth.dns_servers == ["75.75.75.75", "75.75.76.76"]
    assert eth.dhcp_enabled is True
    wifi = next(a for a in cfg.adapters if "Wi-Fi" in a.header)
    assert wifi.media_disconnected is True


def test_netadapter_and_usb():
    adapters = parse_netadapter_json(read("get_netadapter.json"))
    eth = next(a for a in adapters if a.name == "Ethernet")
    assert eth.link_speed_bps == 1_000_000_000
    assert looks_usb(eth)
    assert parse_link_speed_bps("100 Mbps") == 100_000_000
    slow = parse_netadapter_json(read("get_netadapter_100mbps.json"))[0]
    assert slow.link_speed_bps == 100_000_000


def test_advanced_and_stats():
    props = parse_advanced_json(read("get_netadapter_advanced.json"))
    names = {p.display_name for p in props}
    assert "Energy-Efficient Ethernet" in names
    assert "Speed & Duplex" in names
    stats = parse_stats_json(read("get_netadapter_stats.json"))
    assert stats[0].received_discards == 2


def test_tcp_route_tracert_ping():
    tcp = parse_netsh_tcp_global(read("netsh_int_tcp_show_global.txt"))
    assert tcp.rss.lower() == "enabled"
    assert tcp.autotune.lower() == "normal"
    restricted = parse_netsh_tcp_global(read("netsh_int_tcp_restricted.txt"))
    assert restricted.autotune.lower() == "restricted"
    routes = parse_route_print(read("route_print.txt"))
    assert len(routes.default_routes) == 1
    assert routes.default_routes[0].gateway == "10.0.0.1"
    hops = parse_tracert(read("tracert.txt"))
    assert hops[0].address == "10.0.0.1"
    flagged, _ = detect_double_nat(hops, "10.0.0.1")
    assert flagged is False
    hops2 = parse_tracert(read("tracert_double_nat.txt"))
    flagged2, note = detect_double_nat(hops2, "192.168.1.1")
    assert flagged2 is True
    assert "10.0.0.1" in note
    ping = parse_ping(read("ping_gateway.txt"), target="10.0.0.1")
    assert ping.received == 4
    assert ping.loss_pct == 0
    assert ping.avg_ms == 1
