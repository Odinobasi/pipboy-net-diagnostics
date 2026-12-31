"""Parse Get-NetAdapter / advanced property / statistics JSON or tables."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any


@dataclass
class NetAdapter:
    name: str
    description: str = ""
    status: str = ""
    mac: str = ""
    link_speed: str = ""
    link_speed_bps: int | None = None
    full_duplex: bool | None = None
    media_type: str = ""
    driver_version: str = ""
    driver_date: str = ""
    driver_provider: str = ""
    if_index: int | None = None
    connector_present: bool | None = None


@dataclass
class AdvancedProperty:
    adapter: str
    display_name: str
    display_value: str
    registry_keyword: str = ""
    registry_value: str = ""


@dataclass
class AdapterStats:
    name: str
    received_errors: int = 0
    outbound_errors: int = 0
    received_discards: int = 0
    outbound_discards: int = 0
    received_bytes: int = 0
    sent_bytes: int = 0


USB_HINTS = (
    "usb",
    "realtek usb",
    "asix",
    "aqc",
    "cdc",
    "rndis",
)

WIFI_HINTS = ("wi-fi", "wifi", "wireless", "wlan", "802.11")

VIRTUAL_HINTS = (
    "virtual",
    "hyper-v",
    "vmware",
    "virtualbox",
    "vpn",
    "tap-",
    "tun",
    "wintun",
    "wireguard",
    "pseudo",
    "loopback",
    "bluetooth",
    "wan miniport",
    "microsoft wi-fi direct",
    "hosted network",
)


def parse_link_speed_bps(text: str | int | float | None) -> int | None:
    if text is None:
        return None
    if isinstance(text, (int, float)):
        value = int(text)
        return value if value > 0 else None
    raw = str(text).strip().lower().replace(",", "")
    if not raw:
        return None
    match = re.match(r"([0-9]*\.?[0-9]+)\s*([gmкk]?bps|[gmкk]?b/s|gbps|mbps|kbps)?", raw)
    if not match:
        digits = re.sub(r"[^0-9]", "", raw)
        return int(digits) if digits else None
    number = float(match.group(1))
    unit = (match.group(2) or "").lower()
    if unit.startswith("g"):
        return int(number * 1_000_000_000)
    if unit.startswith("m"):
        return int(number * 1_000_000)
    if unit.startswith("k"):
        return int(number * 1_000)
    if number > 10_000:
        return int(number)
    # Bare numbers from Get-NetAdapter are bits per second when large; otherwise Mbps.
    if number >= 1000 and "bps" not in raw:
        return int(number)
    return int(number * 1_000_000) if number < 10000 else int(number)


def _as_list(payload: Any) -> list[dict[str, Any]]:
    if payload is None:
        return []
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    if isinstance(payload, dict):
        return [payload]
    return []


def load_jsonish(text: str) -> Any:
    text = text.strip()
    if not text:
        return []
    return json.loads(text)


def parse_netadapter_json(text: str) -> list[NetAdapter]:
    adapters: list[NetAdapter] = []
    for item in _as_list(load_jsonish(text)):
        speed = item.get("LinkSpeed") or item.get("ReceiveLinkSpeed") or item.get("Speed")
        duplex = item.get("FullDuplex")
        if isinstance(duplex, str):
            duplex = duplex.lower() in {"true", "fullduplex", "full", "yes"}
        adapters.append(
            NetAdapter(
                name=str(item.get("Name") or item.get("InterfaceAlias") or ""),
                description=str(item.get("InterfaceDescription") or item.get("DriverDescription") or ""),
                status=str(item.get("Status") or item.get("MediaConnectionState") or ""),
                mac=str(item.get("MacAddress") or ""),
                link_speed=str(speed or ""),
                link_speed_bps=parse_link_speed_bps(speed if not isinstance(speed, str) else speed)
                or parse_link_speed_bps(item.get("ReceiveLinkSpeed")),
                full_duplex=duplex if isinstance(duplex, bool) else None,
                media_type=str(item.get("MediaType") or item.get("PhysicalMediaType") or ""),
                driver_version=str(item.get("DriverVersion") or item.get("DriverVersionString") or ""),
                driver_date=str(item.get("DriverDate") or item.get("DriverDateString") or ""),
                driver_provider=str(item.get("DriverProvider") or item.get("DriverProviderName") or ""),
                if_index=_maybe_int(item.get("ifIndex") or item.get("InterfaceIndex")),
                connector_present=item.get("ConnectorPresent")
                if isinstance(item.get("ConnectorPresent"), bool)
                else None,
            )
        )
    return adapters


def parse_advanced_json(text: str) -> list[AdvancedProperty]:
    props: list[AdvancedProperty] = []
    for item in _as_list(load_jsonish(text)):
        props.append(
            AdvancedProperty(
                adapter=str(item.get("Name") or item.get("InterfaceAlias") or ""),
                display_name=str(item.get("DisplayName") or ""),
                display_value=str(item.get("DisplayValue") or ""),
                registry_keyword=str(item.get("RegistryKeyword") or ""),
                registry_value=str(item.get("RegistryValue") or ""),
            )
        )
    return props


def parse_stats_json(text: str) -> list[AdapterStats]:
    stats: list[AdapterStats] = []
    for item in _as_list(load_jsonish(text)):
        stats.append(
            AdapterStats(
                name=str(item.get("Name") or ""),
                received_errors=int(item.get("ReceivedPacketErrors") or item.get("ReceivedDiscardedPackets") or 0)
                if item.get("ReceivedPacketErrors") is not None
                else int(item.get("ReceivedErrors") or 0),
                outbound_errors=int(item.get("OutboundPacketErrors") or item.get("OutboundErrors") or 0),
                received_discards=int(item.get("ReceivedDiscardedPackets") or item.get("ReceivedDiscards") or 0),
                outbound_discards=int(item.get("OutboundDiscardedPackets") or item.get("OutboundDiscards") or 0),
                received_bytes=int(item.get("ReceivedBytes") or 0),
                sent_bytes=int(item.get("SentBytes") or 0),
            )
        )
    # Fix received_errors if ReceivedPacketErrors was present as 0 vs fallback.
    for item, stat in zip(_as_list(load_jsonish(text)), stats):
        if "ReceivedPacketErrors" in item:
            stat.received_errors = int(item.get("ReceivedPacketErrors") or 0)
    return stats


def _maybe_int(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def looks_usb(adapter: NetAdapter) -> bool:
    blob = f"{adapter.name} {adapter.description} {adapter.media_type}".lower()
    return any(hint in blob for hint in USB_HINTS)


def looks_wifi(adapter: NetAdapter) -> bool:
    blob = f"{adapter.name} {adapter.description} {adapter.media_type}".lower()
    return any(hint in blob for hint in WIFI_HINTS)


def looks_virtual(adapter: NetAdapter) -> bool:
    blob = f"{adapter.name} {adapter.description}".lower()
    return any(hint in blob for hint in VIRTUAL_HINTS)


def looks_ethernet(adapter: NetAdapter) -> bool:
    if looks_wifi(adapter) or looks_virtual(adapter):
        return False
    blob = f"{adapter.name} {adapter.description} {adapter.media_type}".lower()
    return "ethernet" in blob or "802.3" in blob or "gbe" in blob or "gigabit" in blob or looks_usb(adapter)


def active_up(adapters: list[NetAdapter]) -> list[NetAdapter]:
    return [a for a in adapters if a.status.lower() in {"up", "connected"}]


def find_property(props: list[AdvancedProperty], adapter: str, *needles: str) -> AdvancedProperty | None:
    lowered = [n.lower() for n in needles]
    for prop in props:
        if adapter and prop.adapter and prop.adapter.lower() != adapter.lower():
            continue
        name = prop.display_name.lower()
        keyword = prop.registry_keyword.lower()
        if any(n in name or n in keyword for n in lowered):
            return prop
    return None


HARMFUL_PROPERTIES = [
    {
        "needles": ("energy efficient ethernet", "energy-efficient ethernet", "eee", "*eee"),
        "bad_values": ("enabled", "on", "yes"),
        "fix_id": "disable_eee",
        "title": "Energy Efficient Ethernet",
    },
    {
        "needles": ("green ethernet", "greenethernet"),
        "bad_values": ("enabled", "on", "yes"),
        "fix_id": "disable_eee",
        "title": "Green Ethernet",
    },
    {
        "needles": ("selective suspend", "power saving", "auto disable gigabit", "advanced eee"),
        "bad_values": ("enabled", "on", "yes"),
        "fix_id": "disable_nic_powersave",
        "title": "Adapter power saving",
    },
    {
        "needles": ("speed & duplex", "speed and duplex"),
        "bad_values": (),  # anything other than auto is flagged separately
        "fix_id": "set_autoneg",
        "title": "Speed & Duplex",
    },
]
