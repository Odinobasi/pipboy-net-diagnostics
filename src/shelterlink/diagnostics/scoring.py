"""Pass/warn/fail scoring and bottleneck identification."""

from __future__ import annotations

from typing import Any

from ..models import CheckResult, Severity, SpeedSample, Status, worst_status
from ..parsers.netadapter import (
    HARMFUL_PROPERTIES,
    NetAdapter,
    active_up,
    find_property,
    looks_ethernet,
    looks_usb,
    looks_virtual,
    looks_wifi,
    parse_link_speed_bps,
)
from ..parsers.hosts import HostsSummary, domain_blocked_by_hosts
from ..parsers.ipconfig import IpConfig, active_ipv4_adapters, is_apipa
from ..parsers.netsh_tcp import TcpGlobal
from ..parsers.ping import PingResult
from ..parsers.route import RouteTable
from ..parsers.tracert import TraceHop, detect_double_nat, is_private_ip


def check(
    id: str,
    section: str,
    title: str,
    status: Status,
    summary: str,
    detail: str = "",
    advice: str = "",
    fix_id: str | None = None,
    severity: Severity = Severity.INFO,
    **metrics,
) -> CheckResult:
    return CheckResult(
        id=id,
        section=section,
        title=title,
        status=status,
        summary=summary,
        detail=detail,
        advice=advice,
        fix_id=fix_id,
        severity=severity,
        metrics=metrics,
    )


def score_link_speed(adapter: NetAdapter, plan_down: float) -> CheckResult:
    bps = adapter.link_speed_bps or parse_link_speed_bps(adapter.link_speed)
    mbps = (bps or 0) / 1_000_000
    if not bps:
        return check(
            "link_speed",
            "LINK",
            "Negotiated link speed",
            Status.WARN,
            "Link speed could not be read.",
            advice="Unplug and reseat the Ethernet cable, then re-test.",
            severity=Severity.MEDIUM,
        )
    if mbps <= 100:
        return check(
            "link_speed",
            "LINK",
            "Negotiated link speed",
            Status.FAIL,
            f"Link negotiated at {mbps:.0f} Mbps. Gigabit needs 1000 Mbps.",
            detail=f"Adapter {adapter.name} reports {adapter.link_speed or mbps}.",
            advice=(
                "A 100 Mbps link is almost always a bad cable, damaged jack, or a 10/100 port. "
                "Use Cat5e or better, try another router LAN port, and confirm the adapter is gigabit. "
                "A passive RJ45 'splitter' only carries 100 Mbps and should be replaced with a gigabit switch."
            ),
            severity=Severity.CRITICAL,
            mbps=mbps,
        )
    if mbps < 1000 and plan_down >= 900:
        return check(
            "link_speed",
            "LINK",
            "Negotiated link speed",
            Status.FAIL,
            f"Link is {mbps:.0f} Mbps, below the 1 Gbps your plan needs.",
            advice="Replace the cable and avoid USB 2.0 Ethernet adapters.",
            severity=Severity.HIGH,
            mbps=mbps,
        )
    duplex = adapter.full_duplex
    if duplex is False:
        return check(
            "link_speed",
            "LINK",
            "Negotiated link speed",
            Status.WARN,
            f"Link is {mbps:.0f} Mbps but half duplex.",
            advice="Set Speed & Duplex back to Auto Negotiation.",
            fix_id="set_autoneg",
            severity=Severity.HIGH,
            mbps=mbps,
        )
    return check(
        "link_speed",
        "LINK",
        "Negotiated link speed",
        Status.PASS,
        f"Link is {mbps:.0f} Mbps full duplex." if duplex else f"Link is {mbps:.0f} Mbps.",
        severity=Severity.INFO,
        mbps=mbps,
    )


def score_usb(adapter: NetAdapter, usb_speed: str | None) -> CheckResult | None:
    if not looks_usb(adapter):
        return None
    speed = (usb_speed or "").lower()
    if "2.0" in speed or "high-speed" in speed or speed in {"usb2", "480"}:
        return check(
            "usb_bus",
            "LINK",
            "USB Ethernet bus speed",
            Status.FAIL,
            "This Ethernet adapter is on USB 2.0, which caps near 300 Mbps.",
            detail=f"Reported USB speed: {usb_speed}",
            advice="Move the adapter to a USB 3.x (blue or teal) port, or use a native Ethernet jack.",
            severity=Severity.CRITICAL,
            usb_speed=usb_speed,
        )
    if not usb_speed:
        return check(
            "usb_bus",
            "LINK",
            "USB Ethernet bus speed",
            Status.WARN,
            "USB Ethernet adapter detected; bus speed could not be confirmed.",
            advice="Plug it into a USB 3 port. USB 2.0 cannot carry a gigabit plan.",
            severity=Severity.MEDIUM,
        )
    return check(
        "usb_bus",
        "LINK",
        "USB Ethernet bus speed",
        Status.PASS,
        f"USB Ethernet adapter is on {usb_speed}.",
        usb_speed=usb_speed,
    )


def score_wifi_alongside(adapters: list[NetAdapter], routes: RouteTable) -> CheckResult:
    up = active_up(adapters)
    wifi = [a for a in up if looks_wifi(a)]
    eth = [a for a in up if looks_ethernet(a)]
    defaults = routes.default_routes
    if wifi and eth:
        wifi_preferred = False
        if len(defaults) >= 2:
            best = min(defaults, key=lambda r: r.metric)
            wifi_preferred = any(best.interface and True for _ in [0]) and best.metric <= min(
                (r.metric for r in defaults), default=best.metric
            )
            # Prefer Ethernet: if a Wi-Fi default route has a lower metric, warn.
            # Interface field in route print is an IP, so we just flag dual defaults.
            wifi_preferred = True
        return check(
            "wifi_alongside",
            "LINK",
            "Wi-Fi active while wired",
            Status.WARN,
            "Wi-Fi is connected at the same time as Ethernet.",
            detail="Windows may send some traffic over Wi-Fi if its metric is lower.",
            advice="Disable Wi-Fi while you are wired, or raise the Wi-Fi interface metric.",
            fix_id="prefer_ethernet",
            severity=Severity.MEDIUM,
            wifi_preferred=wifi_preferred,
        )
    if eth:
        return check(
            "wifi_alongside",
            "LINK",
            "Wi-Fi active while wired",
            Status.PASS,
            "Ethernet is up and Wi-Fi is not competing.",
        )
    if wifi:
        return check(
            "wifi_alongside",
            "LINK",
            "Primary link",
            Status.WARN,
            "The active path is Wi-Fi, not Ethernet.",
            advice="Plug in the Ethernet adapter for a gigabit plan.",
            severity=Severity.HIGH,
        )
    return check(
        "wifi_alongside",
        "LINK",
        "Primary link",
        Status.FAIL,
        "No active Ethernet or Wi-Fi adapter was found.",
        severity=Severity.CRITICAL,
    )


def score_advanced_properties(adapter_name: str, props) -> list[CheckResult]:
    results: list[CheckResult] = []
    speed = find_property(props, adapter_name, "speed & duplex", "speed and duplex")
    if speed and speed.display_value and "auto" not in speed.display_value.lower():
        results.append(
            check(
                "speed_duplex",
                "LINK",
                "Speed & Duplex",
                Status.FAIL,
                f"Speed & Duplex is forced to {speed.display_value}.",
                advice="Set it back to Auto Negotiation so the link can reach 1 Gbps.",
                fix_id="set_autoneg",
                severity=Severity.HIGH,
            )
        )
    elif speed:
        results.append(
            check(
                "speed_duplex",
                "LINK",
                "Speed & Duplex",
                Status.PASS,
                f"Speed & Duplex is {speed.display_value or 'Auto Negotiation'}.",
            )
        )

    eee = find_property(
        props, adapter_name, "energy efficient ethernet", "energy-efficient ethernet", "green ethernet", "*eee"
    )
    if eee and eee.display_value.lower() in {"enabled", "on", "yes"}:
        results.append(
            check(
                "eee",
                "LINK",
                "Energy Efficient Ethernet",
                Status.WARN,
                f"{eee.display_name} is {eee.display_value}.",
                advice="Disable Energy Efficient / Green Ethernet. It can drop a gigabit link or add latency.",
                fix_id="disable_eee",
                severity=Severity.MEDIUM,
            )
        )
    elif eee:
        results.append(
            check("eee", "LINK", "Energy Efficient Ethernet", Status.PASS, f"{eee.display_name} is {eee.display_value}.")
        )

    power = find_property(props, adapter_name, "selective suspend", "power saving mode", "advanced eee")
    if power and power.display_value.lower() in {"enabled", "on", "yes"}:
        results.append(
            check(
                "nic_power",
                "LINK",
                "Adapter power saving",
                Status.WARN,
                f"{power.display_name} is {power.display_value}.",
                advice="Disable adapter power-saving so the NIC stays fully awake.",
                fix_id="disable_nic_powersave",
                severity=Severity.MEDIUM,
            )
        )

    jumbo = find_property(props, adapter_name, "jumbo")
    if jumbo and jumbo.display_value and jumbo.display_value.lower() not in {"disabled", "off", "1514", "1500"}:
        if "disable" not in jumbo.display_value.lower():
            results.append(
                check(
                    "jumbo",
                    "LINK",
                    "Jumbo frames",
                    Status.WARN,
                    f"Jumbo frames are set to {jumbo.display_value}.",
                    advice="Home internet paths use 1500-byte frames. Leave jumbo frames disabled unless every hop supports them.",
                    severity=Severity.LOW,
                )
            )

    offload = find_property(props, adapter_name, "large send offload", "lso", "checksum offload")
    if offload and offload.display_value.lower() in {"disabled", "off"}:
        results.append(
            check(
                "offload",
                "LINK",
                "Hardware offloads",
                Status.WARN,
                f"{offload.display_name} is disabled.",
                advice="Leave checksum and large-send offloads enabled for gigabit throughput.",
                severity=Severity.LOW,
            )
        )
    return results


def score_errors(received_errors: int, outbound_errors: int, discards: int) -> CheckResult:
    total = received_errors + outbound_errors
    if total > 100 or discards > 1000:
        return check(
            "nic_errors",
            "LINK",
            "Packet errors and discards",
            Status.FAIL,
            f"Adapter counters show {total} errors and {discards} discards.",
            advice="Errors usually mean a bad cable, dirty jack, or failing USB adapter.",
            severity=Severity.HIGH,
            errors=total,
            discards=discards,
        )
    if total > 0 or discards > 50:
        return check(
            "nic_errors",
            "LINK",
            "Packet errors and discards",
            Status.WARN,
            f"Adapter counters show {total} errors and {discards} discards.",
            advice="Watch whether the counters climb during a speed test. If they do, replace the cable.",
            severity=Severity.MEDIUM,
            errors=total,
            discards=discards,
        )
    return check(
        "nic_errors",
        "LINK",
        "Packet errors and discards",
        Status.PASS,
        "No meaningful packet errors or discards.",
        errors=total,
        discards=discards,
    )


def score_ipconfig(cfg: IpConfig, routes: RouteTable) -> list[CheckResult]:
    results: list[CheckResult] = []
    active = active_ipv4_adapters(cfg)
    if not active:
        results.append(
            check(
                "ipv4",
                "STATUS",
                "IPv4 configuration",
                Status.FAIL,
                "No adapter has an IPv4 address.",
                advice="Renew the DHCP lease or check the cable.",
                fix_id="renew_dhcp",
                severity=Severity.CRITICAL,
            )
        )
        return results
    primary = active[0]
    ip = primary.ipv4[0]
    if is_apipa(ip):
        results.append(
            check(
                "apipa",
                "STATUS",
                "DHCP lease",
                Status.FAIL,
                f"Adapter has an APIPA address ({ip}). DHCP failed.",
                advice="Renew DHCP. If it fails again, reboot the router.",
                fix_id="renew_dhcp",
                severity=Severity.CRITICAL,
            )
        )
    else:
        dhcp = "DHCP" if primary.dhcp_enabled else "static"
        results.append(
            check(
                "ipv4",
                "STATUS",
                "IPv4 configuration",
                Status.PASS,
                f"{primary.description or primary.header} is {ip} via {dhcp}.",
                detail=f"Gateway {', '.join(primary.gateway) or 'none'}; DNS {', '.join(primary.dns_servers) or 'none'}.",
            )
        )
    if not primary.gateway:
        results.append(
            check(
                "gateway_cfg",
                "STATUS",
                "Default gateway",
                Status.FAIL,
                "No default gateway is configured.",
                fix_id="renew_dhcp",
                severity=Severity.CRITICAL,
            )
        )
    if len(routes.default_routes) > 1:
        results.append(
            check(
                "dup_default",
                "STATUS",
                "Default routes",
                Status.WARN,
                f"{len(routes.default_routes)} default routes are present.",
                advice="A VPN or Wi-Fi adapter may be competing with Ethernet.",
                fix_id="prefer_ethernet",
                severity=Severity.MEDIUM,
            )
        )
    ipv6 = any(a.ipv6 for a in active)
    results.append(
        check(
            "ipv6",
            "STATUS",
            "IPv6",
            Status.INFO,
            "IPv6 addresses are present." if ipv6 else "No IPv6 address on the active adapter.",
        )
    )
    virtuals = [a for a in cfg.adapters if any(h in (a.description + a.header).lower() for h in ("vpn", "tap", "wireguard", "wintun", "hyper-v"))]
    if virtuals:
        results.append(
            check(
                "vpn",
                "STATUS",
                "VPN / virtual adapters",
                Status.WARN,
                "Virtual or VPN adapters are installed: " + ", ".join(v.header for v in virtuals[:4]),
                advice="Disconnect the VPN while measuring the raw Xfinity speed.",
                severity=Severity.MEDIUM,
            )
        )
    return results


def score_ping(result: PingResult, section: str, title: str, warn_ms: float, fail_ms: float) -> CheckResult:
    if result.received == 0 and result.avg_ms is None:
        return check(
            f"ping_{title}",
            section,
            title,
            Status.FAIL,
            f"No replies from {result.target or title}.",
            severity=Severity.HIGH,
        )
    avg = result.avg_ms or 0
    loss = result.loss_pct
    jitter = result.jitter_ms or 0
    if loss >= 20 or avg >= fail_ms:
        status = Status.FAIL
        sev = Severity.HIGH
    elif loss > 0 or avg >= warn_ms or jitter > 15:
        status = Status.WARN
        sev = Severity.MEDIUM
    else:
        status = Status.PASS
        sev = Severity.INFO
    return check(
        f"ping_{result.target or title}",
        section,
        title,
        status,
        f"{result.target}: avg {result.format_avg()}, jitter {jitter:.1f} ms, loss {loss:.0f}%.",
        severity=sev,
        avg_ms=avg,
        jitter_ms=jitter,
        loss_pct=loss,
    )


def score_double_nat(hops: list[TraceHop], gateway: str, wan_ip: str = "") -> CheckResult:
    from ..parsers.tracert import classify_nat, hop_chain

    result = classify_nat(hops, gateway, wan_ip=wan_ip)
    chain = hop_chain(hops, gateway)
    kind = result["kind"]
    if kind == "double_nat":
        return check(
            "double_nat",
            "ROUTER",
            "Double NAT",
            Status.WARN,
            "A second home router appears to be in front of this PC.",
            detail=f"{result['detail']} Gateway chain: {chain}",
            advice=(
                "If you have your own router behind an ISP gateway, put the ISP gateway "
                "in bridge mode, or set your router to access-point mode. ShelterLink will not change router settings."
            ),
            severity=Severity.MEDIUM,
        )
    if kind in {"isp_private", "cgnat"}:
        return check(
            "double_nat",
            "ROUTER",
            "Double NAT",
            Status.INFO,
            result["detail"],
            detail=f"Gateway chain: {chain}",
        )
    return check(
        "double_nat",
        "ROUTER",
        "Double NAT",
        Status.PASS,
        "No second home router detected.",
        detail=f"Gateway chain: {chain}",
    )


# Manufacturer DOCSIS channel counts. 16x4 DOCSIS 3.0 modems commonly top out
# around 600-680 Mbps; 8x4 models are lower. Sources: Arris/CommScope SB6183
# and SB6141 datasheets; Motorola MB7420 product page.
MODEM_CAPS = {
    "sb6141": {"channels": "8x4", "docsis": "3.0", "cap_mbps": 343},
    "sb6183": {"channels": "16x4", "docsis": "3.0", "cap_mbps": 686},
    "mb7420": {"channels": "16x4", "docsis": "3.0", "cap_mbps": 686},
    "cm600": {"channels": "24x8", "docsis": "3.0", "cap_mbps": 960},
    "sb8200": {"channels": "32x8", "docsis": "3.1", "cap_mbps": 2000},
    "coda56": {"channels": "2x2 OFDM", "docsis": "3.1", "cap_mbps": 2500},
}


def score_modem(download_mbps: float | None, plan_down: float, modem_model: str, modem_info: dict | None) -> CheckResult:
    info = modem_info or {}
    model = (modem_model or info.get("model") or "").strip()
    key = model.lower().replace(" ", "")
    known = None
    for name, spec in MODEM_CAPS.items():
        if name in key:
            known = spec
            break
    detail_parts = []
    if info.get("reachable"):
        detail_parts.append(
            f"Modem page: model {info.get('model') or 'unknown'}, DOCSIS {info.get('docsis') or 'unknown'}, "
            f"downstream channels {info.get('ds_channels') or '?'}, upstream channels {info.get('us_channels') or '?'}."
        )
        if info.get("power") or info.get("snr"):
            detail_parts.append(f"Power {info.get('power') or 'n/a'}; SNR {info.get('snr') or 'n/a'}.")
    if known:
        detail_parts.append(
            f"{model} is listed as DOCSIS {known['docsis']} {known['channels']}, about {known['cap_mbps']} Mbps max."
        )
    well_under = (
        download_mbps is not None and plan_down >= 900 and download_mbps < 0.75 * plan_down
    )
    advice = (
        "An older DOCSIS 3.0 modem can cap downloads below gigabit. "
        "16x4 channel models often top out around 600-680 Mbps. "
        "A DOCSIS 3.1 modem is the usual fix for a gigabit plan."
    )
    if known and download_mbps and download_mbps <= known["cap_mbps"] * 1.05 and known["cap_mbps"] < plan_down:
        return check(
            "modem",
            "INTERNET",
            "Cable modem",
            Status.WARN,
            f"Download is near the known cap of {model or 'this modem'}.",
            detail=" ".join(detail_parts),
            advice=advice,
            severity=Severity.MEDIUM,
        )
    if well_under:
        return check(
            "modem",
            "INTERNET",
            "Cable modem",
            Status.WARN,
            "Download is well under the gigabit plan. An older modem is one possible cause.",
            detail=" ".join(detail_parts) or "Modem status page was not reachable.",
            advice=advice,
            severity=Severity.LOW,
        )
    return check(
        "modem",
        "INTERNET",
        "Cable modem",
        Status.INFO,
        f"Modem: {model or 'not specified'}.",
        detail=" ".join(detail_parts) or "No modem status page was reachable at 192.168.100.1.",
        advice=advice if well_under else "",
    )


_SERVICE_STATUS = {
    "1": "stopped",
    "4": "running",
    "stopped": "stopped",
    "running": "running",
    "startpending": "startpending",
    "stoppending": "stoppending",
}
_START_TYPE = {
    "2": "automatic",
    "3": "manual",
    "4": "disabled",
    "automatic": "automatic",
    "manual": "manual",
    "disabled": "disabled",
}


def _norm_service_status(value: Any) -> str:
    if isinstance(value, dict):
        value = value.get("Status") or value.get("value") or value
    return _SERVICE_STATUS.get(str(value).strip().lower(), str(value).strip().lower())


def _norm_start_type(value: Any) -> str:
    return _START_TYPE.get(str(value).strip().lower(), str(value).strip().lower())


def score_services(
    services: dict[str, Any],
    start_types: dict[str, Any] | None = None,
    ipv4_connectivity: str = "",
) -> CheckResult:
    """Score Windows networking services without treating trigger-start NLA as a failure.

    On current Windows 11 builds NlaSvc may be absent, Manual/trigger-start, or
    stopped while Get-NetConnectionProfile still reports Internet. Only FAIL when
    a required service exists, is Disabled, AND connectivity is not Internet.
    """
    start_types = start_types or {}
    connectivity = (ipv4_connectivity or "").strip().lower()
    internet_ok = connectivity in {"internet", "4", ""}
    notes = []
    disabled_and_broken = []
    critical_stopped = []

    specs = [
        ("Dhcp", True),
        ("Dnscache", True),
        ("nsi", True),
        ("NlaSvc", False),
        ("WlanSvc", False),
    ]
    for name, critical in specs:
        if name not in services and name not in start_types:
            notes.append(f"{name} is not present on this Windows build")
            continue
        status = _norm_service_status(services.get(name, ""))
        start = _norm_start_type(start_types.get(name, ""))
        if status == "running":
            notes.append(f"{name} running")
            continue
        if start == "disabled" and not internet_ok:
            disabled_and_broken.append(name)
            notes.append(f"{name} is Disabled and connectivity is {ipv4_connectivity or 'unknown'}")
            continue
        if critical and status in {"stopped", "1"} and start == "automatic" and not internet_ok:
            critical_stopped.append(name)
            notes.append(f"{name} is stopped and connectivity is {ipv4_connectivity or 'unknown'}")
            continue
        notes.append(
            f"{name} is {status or 'unknown'} (start {start or 'unknown'}); "
            "not treated as a failure while the network is otherwise up"
        )

    detail = "; ".join(notes)
    if disabled_and_broken or critical_stopped:
        names = ", ".join(disabled_and_broken + critical_stopped)
        return check(
            "services",
            "STATUS",
            "Networking services",
            Status.FAIL,
            f"Required service problem: {names}",
            detail=detail,
            advice="Start DHCP Client and DNS Client if they are Disabled and the PC has no internet.",
            severity=Severity.HIGH,
        )
    return check(
        "services",
        "STATUS",
        "Networking services",
        Status.PASS,
        "Networking services look usable. NLA is not required to be Running.",
        detail=detail,
    )


def score_tcp(tcp: TcpGlobal) -> list[CheckResult]:
    results = []
    auto = tcp.autotune.lower()
    if auto and auto not in {"normal", "enabled"}:
        results.append(
            check(
                "tcp_autotune",
                "STATUS",
                "TCP auto-tuning",
                Status.WARN,
                f"Receive Window Auto-Tuning is {tcp.autotune}.",
                advice="Set auto-tuning back to normal for gigabit downloads.",
                fix_id="tcp_autotune_normal",
                severity=Severity.HIGH,
            )
        )
    else:
        results.append(
            check(
                "tcp_autotune",
                "STATUS",
                "TCP auto-tuning",
                Status.PASS,
                f"Receive Window Auto-Tuning is {tcp.autotune or 'normal'}.",
            )
        )
    rss = tcp.rss.lower()
    if rss and rss not in {"enabled", "on"}:
        results.append(
            check(
                "rss",
                "STATUS",
                "Receive Side Scaling",
                Status.WARN,
                f"RSS is {tcp.rss}.",
                advice="Re-enable RSS so gigabit traffic can use more than one CPU core.",
                fix_id="enable_rss",
                severity=Severity.MEDIUM,
            )
        )
    else:
        results.append(check("rss", "STATUS", "Receive Side Scaling", Status.PASS, f"RSS is {tcp.rss or 'enabled'}."))
    return results


def score_dns_timing(name: str, current_ms: float | None, best_alt_ms: float | None, blocked: bool) -> CheckResult:
    if blocked:
        return check(
            f"dns_{name}",
            "INTERNET",
            f"DNS {name}",
            Status.INFO,
            f"{name} is blocked by your hosts file and was left out of DNS scoring.",
        )
    if current_ms is None:
        return check(
            f"dns_{name}",
            "INTERNET",
            f"DNS {name}",
            Status.FAIL,
            f"Current DNS failed to resolve {name}.",
            advice="Try Cloudflare (1.1.1.1) or Quad9 (9.9.9.9).",
            fix_id="set_fast_dns",
            severity=Severity.HIGH,
        )
    if best_alt_ms is not None and current_ms > max(80.0, best_alt_ms * 2.5):
        return check(
            f"dns_{name}",
            "INTERNET",
            f"DNS {name}",
            Status.WARN,
            f"Current DNS took {current_ms:.0f} ms for {name}; a public resolver took {best_alt_ms:.0f} ms.",
            fix_id="set_fast_dns",
            severity=Severity.LOW,
            current_ms=current_ms,
            best_alt_ms=best_alt_ms,
        )
    return check(
        f"dns_{name}",
        "INTERNET",
        f"DNS {name}",
        Status.PASS,
        f"{name} resolved in {current_ms:.0f} ms.",
        current_ms=current_ms,
    )


def dns_targets_for_test(candidates: list[str], hosts: HostsSummary) -> list[str]:
    """Drop hosts-blocked names so Adobe sinkholes never count as DNS failures."""
    kept = []
    for name in candidates:
        if domain_blocked_by_hosts(name, hosts):
            continue
        kept.append(name)
    return kept


def bufferbloat_grade(idle_ms: float | None, loaded_ms: float | None) -> str:
    if idle_ms is None or loaded_ms is None:
        return "?"
    delta = max(0.0, loaded_ms - idle_ms)
    if delta < 30:
        return "A"
    if delta < 60:
        return "B"
    if delta < 100:
        return "C"
    if delta < 200:
        return "D"
    return "F"


def score_speed(
    speed: SpeedSample,
    plan_down: float,
    plan_up: float,
    up_floor: float | None = None,
) -> list[CheckResult]:
    results = []
    link = speed.link_mbps
    if speed.download_mbps is None:
        results.append(
            check("speed_down", "SPEED", "Download", Status.WARN, "Download speed test did not finish.")
        )
    else:
        pct = 100.0 * speed.download_mbps / plan_down if plan_down else 0
        # Gigabit Ethernet tops out near 940 Mbps after protocol overhead.
        typical_gigabit = plan_down >= 900 and 600 <= speed.download_mbps <= 980
        wired_gigabit_ok = plan_down >= 900 and speed.download_mbps >= 900 and (link is None or link >= 900)
        if pct >= 80 or typical_gigabit or wired_gigabit_ok:
            status, sev = Status.PASS, Severity.INFO
        elif pct >= 50 or (plan_down >= 900 and speed.download_mbps >= 500):
            status, sev = Status.WARN, Severity.MEDIUM
        else:
            status, sev = Status.FAIL, Severity.HIGH
        link_txt = f" Adapter link {link:.0f} Mbps." if link else ""
        providers = []
        if speed.ookla_down_mbps is not None:
            providers.append(f"Ookla {speed.ookla_down_mbps:.0f}")
        if speed.cloudflare_down_mbps is not None:
            providers.append(f"Cloudflare {speed.cloudflare_down_mbps:.0f}")
        if speed.ndt7_down_mbps is not None:
            providers.append(f"M-Lab ndt7 {speed.ndt7_down_mbps:.0f}")
        provider_txt = (" Compared: " + ", ".join(providers) + " Mbps.") if providers else ""
        note = ""
        if plan_down >= 900:
            note = (
                " On a 1 Gbps Ethernet link, 600-940 Mbps is typical real-world throughput after "
                "TCP/IP overhead. Gigabit Ethernet tops out around 940 Mbps. A result in that band "
                "is usually overhead, not a bad cable."
            )
        results.append(
            check(
                "speed_down",
                "SPEED",
                "Download vs plan",
                status,
                f"{speed.download_mbps:.0f} Mbps down ({pct:.0f}% of {plan_down:.0f} Mbps plan).{link_txt}{provider_txt}",
                detail=(speed.note or "") + note,
                severity=sev,
                mbps=speed.download_mbps,
                pct=pct,
            )
        )
    if speed.upload_mbps is None:
        results.append(check("speed_up", "SPEED", "Upload", Status.WARN, "Upload speed test did not finish."))
    else:
        pct = 100.0 * speed.upload_mbps / plan_up if plan_up else 0
        floor = up_floor if up_floor is not None else max(10.0, plan_up * 0.4)
        # Upload varies by Xfinity area. Stay at WARN, not FAIL, inside the plausible floor.
        if pct >= 70:
            status, sev = Status.PASS, Severity.INFO
        elif speed.upload_mbps >= floor or pct >= 40:
            status, sev = Status.WARN, Severity.MEDIUM
        else:
            status, sev = Status.FAIL, Severity.HIGH
        up_providers = []
        if speed.ookla_up_mbps is not None:
            up_providers.append(f"Ookla {speed.ookla_up_mbps:.0f}")
        if speed.cloudflare_up_mbps is not None:
            up_providers.append(f"Cloudflare {speed.cloudflare_up_mbps:.0f}")
        if speed.ndt7_up_mbps is not None:
            up_providers.append(f"M-Lab ndt7 {speed.ndt7_up_mbps:.0f}")
        up_txt = (" Compared: " + ", ".join(up_providers) + " Mbps.") if up_providers else ""
        results.append(
            check(
                "speed_up",
                "SPEED",
                "Upload vs plan",
                status,
                f"{speed.upload_mbps:.0f} Mbps up ({pct:.0f}% of {plan_up:.0f} Mbps plan).{up_txt}",
                detail=(
                    "Xfinity upload depends on the node at your address: about 20-40 Mbps on many "
                    "older gigabit areas, about 100 Mbps on mid-split, higher on DOCSIS 4.0. "
                    "Set your exact plan on the DATA tab."
                ),
                severity=sev,
                mbps=speed.upload_mbps,
                pct=pct,
            )
        )
    grade = speed.bufferbloat_grade or "?"
    if grade in {"A", "B"}:
        status = Status.PASS
    elif grade in {"C", "D"}:
        status = Status.WARN
    elif grade == "F":
        status = Status.FAIL
    else:
        status = Status.INFO
    results.append(
        check(
            "bufferbloat",
            "SPEED",
            "Bufferbloat",
            status,
            f"Loaded-latency grade {grade}.",
            detail=(
                f"Idle {speed.idle_latency_ms or 0:.0f} ms, "
                f"during download {speed.download_latency_ms or 0:.0f} ms, "
                f"during upload {speed.upload_latency_ms or 0:.0f} ms."
            ),
            advice="If the grade is D or F, enable SQM/QoS on the router or reduce background uploads.",
            severity=Severity.MEDIUM if status != Status.PASS else Severity.INFO,
            grade=grade,
        )
    )
    return results


def identify_bottleneck(checks: list[CheckResult], speed: SpeedSample, plan_down: float) -> str:
    by_id = {c.id: c for c in checks}
    link = by_id.get("link_speed")
    if link and link.status == Status.FAIL:
        mbps = link.metrics.get("mbps") or 0
        if mbps <= 100:
            return "Cable, jack, or 10/100 port (link is 100 Mbps)"
        return "Local link speed is below gigabit"
    usb = by_id.get("usb_bus")
    if usb and usb.status == Status.FAIL:
        return "USB 2.0 Ethernet adapter or USB 2.0 port"
    wifi = by_id.get("wifi_alongside")
    if wifi and wifi.status in {Status.WARN, Status.FAIL} and "Wi-Fi" in wifi.summary:
        if "Primary" in wifi.title or "Wi-Fi, not Ethernet" in wifi.summary:
            return "Wi-Fi path instead of Ethernet"
    gw = next((c for c in checks if c.section == "ROUTER" and c.status == Status.FAIL), None)
    if gw:
        return "Router / gateway"
    if speed.download_mbps is not None and plan_down and speed.download_mbps < 0.5 * plan_down:
        nic_ok = link and link.status == Status.PASS
        if nic_ok:
            return "ISP, router WAN, or congestion beyond the PC"
        return "PC or local network settings"
    fails = [c for c in checks if c.status == Status.FAIL and c.id != "services"]
    if fails:
        return fails[0].title
    service = next((c for c in checks if c.id == "services" and c.status == Status.FAIL), None)
    if service:
        return service.title
    warns = [c for c in checks if c.status == Status.WARN]
    if warns:
        return warns[0].title
    return "No bottleneck found — connection looks healthy"


def overall_status(checks: list[CheckResult]) -> Status:
    scored = [c.status for c in checks if c.status in {Status.PASS, Status.WARN, Status.FAIL}]
    return worst_status(scored) if scored else Status.INFO
