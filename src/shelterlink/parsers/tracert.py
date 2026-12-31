"""Parse Windows `tracert` output."""

from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass
class TraceHop:
    hop: int
    address: str
    rtts_ms: list[float] = field(default_factory=list)
    timeout: bool = False
    hostname: str = ""


_HOP = re.compile(
    r"^\s*(?P<hop>\d+)\s+(?P<rest>.+)$"
)
_RTT = re.compile(r"(?P<ms><1|\d+)\s*ms")
_IP = re.compile(r"(?P<ip>\d+\.\d+\.\d+\.\d+)")
_HOST_IP = re.compile(r"(?P<host>[^\s\[]+)\s+\[(?P<ip>\d+\.\d+\.\d+\.\d+)\]")


def parse_tracert(text: str) -> list[TraceHop]:
    hops: list[TraceHop] = []
    for line in text.splitlines():
        match = _HOP.match(line)
        if not match:
            continue
        rest = match.group("rest")
        hop_no = int(match.group("hop"))
        timeout = rest.count("*") >= 3 and "ms" not in rest
        rtts: list[float] = []
        for rtt in _RTT.finditer(rest):
            token = rtt.group("ms")
            rtts.append(0.5 if token == "<1" else float(token))
        address = ""
        hostname = ""
        host_ip = _HOST_IP.search(rest)
        if host_ip:
            hostname = host_ip.group("host")
            address = host_ip.group("ip")
        else:
            ip_match = _IP.search(rest)
            if ip_match:
                address = ip_match.group("ip")
        hops.append(
            TraceHop(hop=hop_no, address=address, rtts_ms=rtts, timeout=timeout, hostname=hostname)
        )
    return hops


def is_private_ip(ip: str) -> bool:
    if not ip:
        return False
    parts = ip.split(".")
    if len(parts) != 4:
        return False
    try:
        a, b = int(parts[0]), int(parts[1])
    except ValueError:
        return False
    if a == 10 or a == 127:
        return True
    if a == 192 and b == 168:
        return True
    if a == 172 and 16 <= b <= 31:
        return True
    if a == 169 and b == 254:
        return True
    if a == 100 and 64 <= b <= 127:  # CGNAT
        return True
    return False


def detect_double_nat(hops: list[TraceHop], gateway: str) -> tuple[bool, str]:
    """If hop 2 is still a private/CGNAT address, another router is likely in front."""
    public_seen = False
    private_after_gw = 0
    notes = []
    for hop in hops:
        if not hop.address:
            continue
        if hop.address == gateway:
            continue
        if is_private_ip(hop.address):
            private_after_gw += 1
            notes.append(hop.address)
        else:
            public_seen = True
            break
    if private_after_gw >= 1 and (public_seen or private_after_gw >= 1):
        # Hop immediately after the LAN gateway is private => extra NAT.
        first_after = next((h for h in hops if h.address and h.address != gateway), None)
        if first_after and is_private_ip(first_after.address):
            return True, f"Hop after the gateway is still private ({first_after.address})."
    return False, ""
