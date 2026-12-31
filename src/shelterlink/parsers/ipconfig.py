"""Parse `ipconfig /all` output."""

from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass
class IpAdapter:
    header: str
    description: str = ""
    mac: str = ""
    dhcp_enabled: bool | None = None
    ipv4: list[str] = field(default_factory=list)
    ipv6: list[str] = field(default_factory=list)
    subnet: str = ""
    gateway: list[str] = field(default_factory=list)
    dhcp_server: str = ""
    dns_servers: list[str] = field(default_factory=list)
    lease_obtained: str = ""
    lease_expires: str = ""
    media_disconnected: bool = False
    dns_suffix: str = ""


@dataclass
class IpConfig:
    host_name: str = ""
    adapters: list[IpAdapter] = field(default_factory=list)


_HEADER = re.compile(r"^(?P<header>.+ adapter .+):?\s*$", re.IGNORECASE)
_FIELD = re.compile(r"^\s+(?P<key>[^:]+?)\s*[.:]+\s*:\s*(?P<value>.*)$")
_CONT = re.compile(r"^\s{20,}(?P<value>\S.*)$")


def _clean_ip(value: str) -> str:
    return value.replace("(Preferred)", "").replace("(Duplicate)", "").strip()


def parse_ipconfig(text: str) -> IpConfig:
    cfg = IpConfig()
    current: IpAdapter | None = None
    last_key = ""
    for raw in text.splitlines():
        line = raw.rstrip()
        if not line.strip():
            continue
        header_match = _HEADER.match(line.strip()) if not line.startswith(" ") else None
        if header_match:
            current = IpAdapter(header=header_match.group("header").strip())
            cfg.adapters.append(current)
            last_key = ""
            continue
        field_match = _FIELD.match(line)
        if field_match:
            key = re.sub(r"\s+", " ", field_match.group("key")).strip().lower()
            value = field_match.group("value").strip()
            last_key = key
            if current is None:
                if key.startswith("host name"):
                    cfg.host_name = value
                continue
            _apply_field(current, key, value)
            continue
        cont = _CONT.match(line)
        if cont and current is not None:
            value = cont.group("value").strip()
            if last_key.startswith("dns servers"):
                current.dns_servers.append(_clean_ip(value))
            elif last_key.startswith("default gateway"):
                current.gateway.append(_clean_ip(value))
            elif "ipv6" in last_key:
                current.ipv6.append(_clean_ip(value))
    return cfg


def _apply_field(adapter: IpAdapter, key: str, value: str) -> None:
    if key.startswith("description"):
        adapter.description = value
    elif key.startswith("physical address"):
        adapter.mac = value
    elif key.startswith("dhcp enabled"):
        adapter.dhcp_enabled = value.lower().startswith("y")
    elif key.startswith("ipv4 address") or key.startswith("ip address"):
        adapter.ipv4.append(_clean_ip(value))
    elif "ipv6 address" in key or key.startswith("temporary ipv6") or key.startswith("link-local ipv6"):
        adapter.ipv6.append(_clean_ip(value))
    elif key.startswith("subnet mask"):
        adapter.subnet = value
    elif key.startswith("default gateway"):
        if value:
            adapter.gateway.append(_clean_ip(value))
    elif key.startswith("dhcp server"):
        adapter.dhcp_server = value
    elif key.startswith("dns servers"):
        if value:
            adapter.dns_servers.append(_clean_ip(value))
    elif key.startswith("lease obtained"):
        adapter.lease_obtained = value
    elif key.startswith("lease expires"):
        adapter.lease_expires = value
    elif key.startswith("media state"):
        adapter.media_disconnected = "disconnect" in value.lower()
    elif key.startswith("connection-specific dns suffix"):
        adapter.dns_suffix = value


def is_apipa(ip: str) -> bool:
    return ip.startswith("169.254.")


def active_ipv4_adapters(cfg: IpConfig) -> list[IpAdapter]:
    result = []
    for adapter in cfg.adapters:
        if adapter.media_disconnected:
            continue
        if adapter.ipv4:
            result.append(adapter)
    return result
