"""Collect live Windows networking data, or a fixture snapshot off Windows."""

from __future__ import annotations

import json
import os
import socket
from typing import Any

from ..cmd import is_windows, run_command, run_powershell
from ..hosts_guard import default_hosts_path, read_hosts_text
from ..parsers.hosts import HostsSummary, parse_hosts
from .demo import demo_snapshot
from .probes import (
    DNS_NAMES,
    dns_timings,
    friendly_from_location,
    http_title,
    path_mtu,
    public_identity,
    ssdp_discover,
)


PS_ADAPTERS = (
    "Get-NetAdapter | Select-Object Name,InterfaceDescription,Status,MacAddress,LinkSpeed,"
    "FullDuplex,MediaType,DriverVersion,DriverDate,DriverProvider,ifIndex,ConnectorPresent | ConvertTo-Json -Depth 4"
)
PS_ADVANCED = (
    "Get-NetAdapterAdvancedProperty | Select-Object Name,DisplayName,DisplayValue,RegistryKeyword,RegistryValue | ConvertTo-Json -Depth 4"
)
PS_STATS = (
    "Get-NetAdapterStatistics | Select-Object Name,ReceivedBytes,SentBytes,ReceivedPacketErrors,"
    "OutboundPacketErrors,ReceivedDiscardedPackets,OutboundDiscardedPackets | ConvertTo-Json -Depth 4"
)
PS_USB = (
    "Get-PnpDevice -Class Net -Status OK | Select-Object FriendlyName,InstanceId,Status | ConvertTo-Json -Depth 3"
)
PS_SERVICES = (
    "Get-Service Dhcp,Dnscache,NlaSvc,nsi,WlanSvc -ErrorAction SilentlyContinue | "
    "Select-Object Name,Status,StartType | ConvertTo-Json"
)
PS_CONNECTIVITY = (
    "Get-NetConnectionProfile | Select-Object Name,InterfaceAlias,IPv4Connectivity,IPv6Connectivity | ConvertTo-Json"
)
PS_PROXY = (
    "Get-ItemProperty 'HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Internet Settings' | "
    "Select-Object ProxyEnable,ProxyServer,AutoConfigURL | ConvertTo-Json"
)
PS_TCP_EXTRA = (
    "$t = Get-ItemProperty 'HKLM:\\SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\Multimedia\\SystemProfile' -ErrorAction SilentlyContinue; "
    "$q = Get-ItemProperty 'HKLM:\\SOFTWARE\\Policies\\Microsoft\\Windows\\Psched' -ErrorAction SilentlyContinue; "
    "[pscustomobject]@{ NetworkThrottlingIndex = $t.NetworkThrottlingIndex; QoSReserved = $q.NonBestEffortLimit } | ConvertTo-Json"
)
PS_HOGS = (
    "Get-NetTCPConnection -State Established -ErrorAction SilentlyContinue | "
    "Group-Object OwningProcess | Sort-Object Count -Descending | Select-Object -First 8 Count,Name | ConvertTo-Json"
)


def _json_or_empty(text: str) -> str:
    text = (text or "").strip()
    return text if text else "[]"


def read_hosts_summary() -> HostsSummary:
    try:
        text = read_hosts_text()
        return parse_hosts(text)
    except OSError as exc:
        summary = HostsSummary(readable=False, error=str(exc))
        return summary


def collect_windows(include_speed_deps: bool = True) -> dict[str, Any]:
    snap: dict[str, Any] = {"demo": False, "hostname": socket.gethostname()}
    code, out, err = run_command(["ipconfig", "/all"], timeout=20)
    snap["ipconfig"] = out or err
    _, snap["netadapter"], _ = run_powershell(PS_ADAPTERS)
    snap["netadapter"] = _json_or_empty(snap["netadapter"])
    _, snap["advanced"], _ = run_powershell(PS_ADVANCED)
    snap["advanced"] = _json_or_empty(snap["advanced"])
    _, snap["stats"], _ = run_powershell(PS_STATS)
    snap["stats"] = _json_or_empty(snap["stats"])
    _, tcp, _ = run_command(["netsh", "int", "tcp", "show", "global"], timeout=15)
    snap["tcp"] = tcp
    _, route, _ = run_command(["route", "print", "-4"], timeout=15)
    snap["route"] = route
    _, usb, _ = run_powershell(PS_USB)
    snap["usb_devices"] = usb
    snap["usb_speed"] = _infer_usb_speed(usb)
    try:
        snap["hosts"] = read_hosts_text()
    except OSError:
        snap["hosts"] = ""
    _, proxy, _ = run_powershell(PS_PROXY)
    snap["proxy_raw"] = proxy
    snap["proxy"] = _parse_proxy(proxy)
    _, extra, _ = run_powershell(PS_TCP_EXTRA)
    snap["tcp_extra"] = _parse_json_obj(extra)
    _, services, _ = run_powershell(PS_SERVICES)
    snap["services"], snap["service_start"] = _parse_services(services)
    _, conn, _ = run_powershell(PS_CONNECTIVITY)
    snap["connectivity"] = _parse_connectivity(conn)
    _, fw, _ = run_command(["netsh", "advfirewall", "show", "currentprofile"], timeout=15)
    snap["firewall"] = fw.strip().splitlines()[0] if fw.strip() else ""
    snap["hogs"] = _hogs()
    identity = public_identity()
    snap.update(identity)
    snap["dns_timings"] = dns_timings(DNS_NAMES)
    devices = ssdp_discover()
    snap["ssdp"] = devices
    gateway_model = ""
    upnp = bool(devices)
    for device in devices:
        name = friendly_from_location(device.get("location", "")) or device.get("server", "")
        if name:
            gateway_model = name
            break
    gateway_ip = _gateway_from_ipconfig(snap.get("ipconfig") or "")
    if not gateway_model and gateway_ip:
        gateway_model = http_title(f"http://{gateway_ip}")
    snap["gateway_model"] = gateway_model
    snap["gateway_ip"] = gateway_ip
    snap["upnp"] = upnp
    snap["wan_ip"] = _upnp_wan_ip(devices)
    try:
        from .modem import read_modem_status

        snap["modem"] = read_modem_status()
    except Exception:
        snap["modem"] = {"reachable": False}
    try:
        snap["mtu"] = path_mtu()
    except Exception:
        snap["mtu"] = None
    return snap


def _gateway_from_ipconfig(text: str) -> str:
    from ..parsers.ipconfig import parse_ipconfig

    cfg = parse_ipconfig(text)
    for adapter in cfg.adapters:
        if adapter.gateway:
            return adapter.gateway[0]
    return ""


def _upnp_wan_ip(devices: list[dict]) -> str:
    """Best-effort read of the IGD external address. Empty if unavailable."""
    for device in devices:
        location = device.get("location") or ""
        if not location:
            continue
        try:
            from .probes import fetch_text

            xml = fetch_text(location, timeout=3.0)
        except Exception:
            continue
        if "WANIPConnection" not in xml and "WANPPPConnection" not in xml:
            continue
        # A full SOAP query is optional; skip if the description does not already include an address.
        match = __import__("re").search(r"<NewExternalIPAddress>([^<]+)</NewExternalIPAddress>", xml)
        if match:
            return match.group(1).strip()
    return ""


def _infer_usb_speed(usb_json: str) -> str:
    text = (usb_json or "").lower()
    if "usb" not in text:
        return ""
    # Windows does not always expose negotiated USB speed here; look for common strings.
    if "usb 2" in text or "usb2" in text:
        return "USB 2.0"
    if "usb 3" in text or "usb3" in text or "superspeed" in text:
        return "USB 3.x"
    return "USB (speed unconfirmed)"


def _parse_json_obj(text: str) -> dict[str, Any]:
    try:
        data = json.loads(text) if text.strip() else {}
        return data if isinstance(data, dict) else {}
    except json.JSONDecodeError:
        return {}


def _parse_proxy(text: str) -> dict[str, Any]:
    data = _parse_json_obj(text)
    enabled = bool(data.get("ProxyEnable"))
    return {"enabled": enabled, "server": str(data.get("ProxyServer") or ""), "pac": str(data.get("AutoConfigURL") or "")}


def _parse_services(text: str) -> tuple[dict[str, str], dict[str, str]]:
    try:
        data = json.loads(text) if text.strip() else []
    except json.JSONDecodeError:
        return {}, {}
    if isinstance(data, dict):
        data = [data]
    status_map: dict[str, str] = {}
    start_map: dict[str, str] = {}
    for item in data:
        name = str(item.get("Name") or "")
        status_map[name] = str(item.get("Status"))
        if item.get("StartType") is not None:
            start_map[name] = str(item.get("StartType"))
    return status_map, start_map


def _parse_connectivity(text: str) -> str:
    try:
        data = json.loads(text) if text.strip() else []
    except json.JSONDecodeError:
        return ""
    if isinstance(data, dict):
        data = [data]
    values = [str(item.get("IPv4Connectivity") or "") for item in data]
    for value in values:
        if value.lower() in {"internet", "4"}:
            return "Internet"
    return values[0] if values else ""


def _hogs() -> list[dict[str, Any]]:
    try:
        import psutil  # type: ignore
    except Exception:
        _, out, _ = run_powershell(PS_HOGS)
        try:
            data = json.loads(out) if out.strip() else []
        except json.JSONDecodeError:
            return []
        if isinstance(data, dict):
            data = [data]
        hogs = []
        for item in data:
            pid = item.get("Name")
            try:
                name = ""
                if pid:
                    _, nout, _ = run_powershell(f"(Get-Process -Id {int(pid)} -ErrorAction SilentlyContinue).ProcessName")
                    name = nout.strip()
            except Exception:
                name = str(pid)
            hogs.append({"name": name or str(pid), "connections": item.get("Count")})
        return hogs
    rows = []
    for proc in psutil.process_iter(["name"]):
        try:
            io = proc.io_counters()
        except Exception:
            continue
        rows.append((proc.info.get("name") or "?", getattr(io, "read_bytes", 0) + getattr(io, "write_bytes", 0)))
    return []


def collect_snapshot(force_demo: bool = False) -> dict[str, Any]:
    if force_demo or not is_windows():
        snap = demo_snapshot()
        snap["hosts_path"] = default_hosts_path()
        return snap
    return collect_windows()
