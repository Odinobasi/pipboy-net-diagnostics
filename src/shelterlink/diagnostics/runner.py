"""Run a full diagnostic pass and produce a ScanReport."""

from __future__ import annotations

import socket
from typing import Callable

from ..cmd import is_windows, run_command
from ..models import ScanReport, SpeedSample, Status, utc_now
from ..parsers.hosts import parse_hosts
from ..parsers.ipconfig import parse_ipconfig
from ..parsers.netadapter import (
    active_up,
    looks_ethernet,
    parse_advanced_json,
    parse_netadapter_json,
    parse_stats_json,
)
from ..parsers.netsh_tcp import parse_netsh_tcp_global
from ..parsers.ping import PingResult, parse_ping
from ..parsers.route import parse_route_print
from ..parsers.tracert import parse_tracert
from ..settings import Settings
from .collect import collect_snapshot, read_hosts_summary
from .demo import demo_snapshot
from .scoring import (
    check,
    dns_targets_for_test,
    identify_bottleneck,
    overall_status,
    score_advanced_properties,
    score_dns_timing,
    score_double_nat,
    score_errors,
    score_ipconfig,
    score_link_speed,
    score_ping,
    score_speed,
    score_tcp,
    score_usb,
    score_wifi_alongside,
)
from .speedtest import run_speed_test

Progress = Callable[[str], None]


def _ping_live(target: str, count: int = 4) -> PingResult:
    if not is_windows():
        return PingResult(target=target, sent=count, received=count, loss_pct=0, avg_ms=14, samples_ms=[13, 14, 15, 14])
    _, out, err = run_command(["ping", "-n", str(count), target], timeout=20)
    return parse_ping(out or err, target=target)


def _tracert_live(target: str = "1.1.1.1") -> str:
    if not is_windows():
        return demo_snapshot()["tracert"]
    _, out, err = run_command(["tracert", "-d", "-h", "8", "-w", "800", target], timeout=40)
    return out or err


def run_scan(
    settings: Settings,
    force_demo: bool = False,
    run_speed: bool = True,
    progress: Progress | None = None,
    speed_progress=None,
) -> ScanReport:
    started = utc_now()
    if progress:
        progress("Collecting adapter and Windows network data...")
    snap = collect_snapshot(force_demo=force_demo)
    demo = bool(snap.get("demo"))
    hosts = parse_hosts(snap.get("hosts") or "")
    adapters = parse_netadapter_json(snap.get("netadapter") or "[]")
    props = parse_advanced_json(snap.get("advanced") or "[]")
    stats = parse_stats_json(snap.get("stats") or "[]")
    ipcfg = parse_ipconfig(snap.get("ipconfig") or "")
    tcp = parse_netsh_tcp_global(snap.get("tcp") or "")
    routes = parse_route_print(snap.get("route") or "")
    checks = []

    up = active_up(adapters)
    ethernet = next((a for a in up if looks_ethernet(a)), None)
    primary = ethernet or (up[0] if up else None)

    if primary:
        checks.append(
            check(
                "adapter",
                "LINK",
                "Active adapter",
                Status.PASS if looks_ethernet(primary) else Status.WARN,
                f"{primary.name}: {primary.description}",
                detail=(
                    f"Driver {primary.driver_provider} {primary.driver_version} ({primary.driver_date}). "
                    f"MAC {primary.mac}."
                ),
            )
        )
        checks.append(score_link_speed(primary, settings.plan_down_mbps))
        usb = score_usb(primary, snap.get("usb_speed"))
        if usb:
            checks.append(usb)
        checks.extend(score_advanced_properties(primary.name, props))
        st = next((s for s in stats if s.name == primary.name), None)
        if st:
            checks.append(
                score_errors(
                    st.received_errors,
                    st.outbound_errors,
                    st.received_discards + st.outbound_discards,
                )
            )
    else:
        checks.append(check("adapter", "LINK", "Active adapter", Status.FAIL, "No adapter is Up."))

    checks.append(score_wifi_alongside(adapters, routes))
    checks.extend(score_ipconfig(ipcfg, routes))
    checks.extend(score_tcp(tcp))

    proxy = snap.get("proxy") or {}
    if proxy.get("enabled") and proxy.get("server"):
        checks.append(
            check(
                "proxy",
                "STATUS",
                "Proxy",
                Status.WARN,
                f"A proxy is enabled: {proxy.get('server')}",
                advice="Stale proxy settings can break browsing and speed tests.",
                fix_id="clear_proxy",
                severity=3,
            )
        )
    else:
        checks.append(check("proxy", "STATUS", "Proxy", Status.PASS, "No user proxy is enabled."))

    extra = snap.get("tcp_extra") or {}
    throttle = extra.get("NetworkThrottlingIndex")
    if throttle not in (None, 10, 0xFFFFFFFF, 4294967295):
        checks.append(
            check(
                "throttle",
                "STATUS",
                "Network throttling index",
                Status.WARN,
                f"NetworkThrottlingIndex is {throttle}.",
                advice="The Windows default is 10. Unusual values can cap multimedia throughput.",
            )
        )
    else:
        checks.append(check("throttle", "STATUS", "Network throttling index", Status.PASS, "Throttling index is at the Windows default."))

    qos = extra.get("QoSReserved")
    if qos not in (None, 0, "0"):
        checks.append(
            check(
                "qos",
                "STATUS",
                "QoS reserved bandwidth",
                Status.INFO,
                f"QoS packet scheduler reserves {qos}%.",
            )
        )

    services = snap.get("services") or {}
    needed = ["Dhcp", "Dnscache", "NlaSvc", "nsi"]
    missing = [name for name in needed if str(services.get(name, "Running")).lower() not in {"running", "4"}]
    if missing:
        checks.append(
            check(
                "services",
                "STATUS",
                "Networking services",
                Status.FAIL,
                "Not running: " + ", ".join(missing),
                advice="Start DHCP Client, DNS Client, and Network Location Awareness.",
            )
        )
    else:
        checks.append(check("services", "STATUS", "Networking services", Status.PASS, "DHCP, DNS, NLA, and NSI are running."))

    if snap.get("firewall"):
        checks.append(check("firewall", "STATUS", "Firewall profile", Status.INFO, str(snap.get("firewall"))[:180]))

    hogs = snap.get("hogs") or []
    if hogs:
        top = ", ".join(f"{h.get('name')} ({h.get('mbps', h.get('connections', '?'))})" for h in hogs[:5])
        checks.append(check("hogs", "STATUS", "Background network use", Status.INFO, top))

    mtu = snap.get("mtu")
    if mtu and mtu < 1500:
        checks.append(
            check(
                "mtu",
                "STATUS",
                "Path MTU",
                Status.WARN,
                f"Path MTU looks like {mtu}.",
                advice="If pages hang, the router or VPN may be clamping MTU.",
            )
        )
    else:
        checks.append(check("mtu", "STATUS", "Path MTU", Status.PASS, f"Path MTU {mtu or 1500}."))

    gateway = ""
    for adapter in ipcfg.adapters:
        if adapter.gateway:
            gateway = adapter.gateway[0]
            break
    gateway = gateway or "10.0.0.1"

    if progress:
        progress("Pinging the gateway and tracing the first hops...")
    if demo:
        gw_ping = parse_ping(snap.get("ping_gateway") or "", target=gateway)
        hops = parse_tracert(snap.get("tracert") or "")
    else:
        gw_ping = _ping_live(gateway, 8)
        hops = parse_tracert(_tracert_live())
    checks.append(score_ping(gw_ping, "ROUTER", "Gateway latency", warn_ms=5, fail_ms=20))
    model = snap.get("gateway_model") or "unknown"
    checks.append(
        check(
            "gateway_model",
            "ROUTER",
            "Gateway identity",
            Status.INFO,
            f"Gateway {gateway} looks like: {model}",
            advice=f"Admin page: http://{gateway}/  (ShelterLink never logs in or changes router settings.)",
        )
    )
    checks.append(
        check(
            "upnp",
            "ROUTER",
            "UPnP",
            Status.INFO,
            "UPnP/SSDP responded." if snap.get("upnp") else "No UPnP response (this is common and not always a fault).",
        )
    )
    checks.append(score_double_nat(hops, gateway))
    hop_text = ", ".join(h.address or "*" for h in hops[:4]) or "no hops"
    checks.append(check("hops", "ROUTER", "First traceroute hops", Status.INFO, hop_text))

    isp = snap.get("isp") or snap.get("org") or ""
    public_ip = snap.get("public_ip") or ""
    xfinity = any(token in isp.lower() for token in ("comcast", "xfinity"))
    checks.append(
        check(
            "public_ip",
            "INTERNET",
            "Public IP / ISP",
            Status.PASS if public_ip else Status.WARN,
            f"{public_ip or 'unknown'} — {isp or 'ISP unknown'}",
            detail="Comcast/Xfinity confirmed." if xfinity else "ISP name did not clearly say Comcast/Xfinity.",
        )
    )

    internet_pings = snap.get("internet_pings") or {}
    if demo and internet_pings:
        for target, row in internet_pings.items():
            fake = PingResult(
                target=target,
                sent=4,
                received=4,
                loss_pct=float(row.get("loss") or 0),
                avg_ms=float(row.get("avg") or 0),
                samples_ms=[float(row.get("avg") or 0)] * 4,
            )
            # jitter from provided value
            fake.samples_ms = [fake.avg_ms or 0, (fake.avg_ms or 0) + float(row.get("jitter") or 0)]
            checks.append(score_ping(fake, "INTERNET", f"Internet {target}", warn_ms=40, fail_ms=80))
    elif not demo:
        for target in ("1.1.1.1", "8.8.8.8", "9.9.9.9"):
            checks.append(score_ping(_ping_live(target, 4), "INTERNET", f"Internet {target}", warn_ms=40, fail_ms=80))

    timings = snap.get("dns_timings") or {}
    names = dns_targets_for_test(list(timings.keys()) or ["example.com"], hosts)
    # Also record Adobe names as informational skips.
    for blocked in hosts.blocked_names[:8]:
        checks.append(score_dns_timing(blocked, None, None, blocked=True))
    for name in names:
        row = timings.get(name) or {}
        current = row.get("current")
        alts = [row.get(k) for k in ("cloudflare", "google", "quad9") if row.get(k) is not None]
        best = min(alts) if alts else None
        checks.append(score_dns_timing(name, current, best, blocked=False))

    speed = SpeedSample()
    demo_speed = snap.get("speed") or {}
    if run_speed and not demo:
        if progress:
            progress("Running multi-stream download, upload, and bufferbloat tests...")
        try:
            speed = run_speed_test(progress=speed_progress)
        except Exception as exc:
            checks.append(check("speed_error", "SPEED", "Speed test", Status.WARN, f"Speed test failed: {exc}"))
    elif demo_speed:
        from .scoring import bufferbloat_grade

        idle = demo_speed.get("idle_latency_ms")
        loaded = max(demo_speed.get("download_latency_ms") or 0, demo_speed.get("upload_latency_ms") or 0)
        speed = SpeedSample(
            download_mbps=demo_speed.get("download_mbps"),
            upload_mbps=demo_speed.get("upload_mbps"),
            idle_latency_ms=idle,
            download_latency_ms=demo_speed.get("download_latency_ms"),
            upload_latency_ms=demo_speed.get("upload_latency_ms"),
            bufferbloat_grade=bufferbloat_grade(idle, loaded),
        )
    checks.extend(score_speed(speed, settings.plan_down_mbps, settings.plan_up_mbps))

    hosts_summary = hosts.informational_text()
    checks.append(
        check(
            "hosts",
            "STATUS",
            "Hosts file",
            Status.INFO,
            hosts_summary,
            detail="Custom hosts entries are user-managed. ShelterLink never edits this file.",
        )
    )

    report = ScanReport(
        started_at=started,
        finished_at=utc_now(),
        hostname=snap.get("hostname") or socket.gethostname(),
        demo=demo,
        plan_name=settings.plan_name,
        plan_down_mbps=settings.plan_down_mbps,
        plan_up_mbps=settings.plan_up_mbps,
        checks=checks,
        speed=speed,
        bottleneck=identify_bottleneck(checks, speed, settings.plan_down_mbps),
        overall=overall_status(checks),
        hosts_summary=hosts_summary,
        raw={"gateway": gateway, "gateway_model": model, "public_ip": public_ip, "isp": isp},
    )
    if progress:
        progress("Scan complete.")
    return report
