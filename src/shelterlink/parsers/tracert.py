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


def is_cgnat_ip(ip: str) -> bool:
    parts = ip.split(".")
    if len(parts) != 4:
        return False
    try:
        a, b = int(parts[0]), int(parts[1])
    except ValueError:
        return False
    return a == 100 and 64 <= b <= 127


def is_home_router_hop(ip: str) -> bool:
    """Typical customer-router LAN addresses, not ISP gear."""
    parts = ip.split(".")
    if len(parts) != 4:
        return False
    try:
        a, b, c, d = (int(p) for p in parts)
    except ValueError:
        return False
    if d != 1:
        return False
    if a == 192 and b == 168:
        return True
    if a == 10 and b == 0 and c == 0:
        return True
    if a == 172 and 16 <= b <= 31:
        return True
    return False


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


def hop_chain(hops: list[TraceHop], gateway: str) -> str:
    parts = []
    if gateway:
        kind = "private" if is_private_ip(gateway) else "public"
        parts.append(f"gateway {gateway} ({kind})")
    for hop in hops:
        if not hop.address:
            parts.append(f"hop {hop.hop} *")
            continue
        kind = "private" if is_private_ip(hop.address) else "public"
        parts.append(f"hop {hop.hop} {hop.address} ({kind})")
    return "; ".join(parts) if parts else "no hops recorded"


def _hop_latency_ms(hop: TraceHop) -> float | None:
    if not hop.rtts_ms:
        return None
    return min(hop.rtts_ms)


def classify_nat(hops: list[TraceHop], gateway: str, wan_ip: str = "") -> dict:
    """Distinguish a second home router from normal ISP private/CGNAT hops."""
    chain_private = []
    cgnat = []
    second = None
    for hop in hops:
        if not hop.address or hop.address == gateway:
            continue
        if second is None:
            second = hop
        if is_cgnat_ip(hop.address):
            cgnat.append(hop.address)
        elif is_private_ip(hop.address):
            chain_private.append(hop.address)

    if wan_ip and is_private_ip(wan_ip) and not is_cgnat_ip(wan_ip):
        return {
            "kind": "double_nat",
            "detail": f"The router reports a private WAN address ({wan_ip}).",
        }

    if second and second.address:
        latency = _hop_latency_ms(second)
        lan_like = latency is not None and latency <= 3.0
        if is_home_router_hop(second.address) and lan_like and second.address != gateway:
            return {
                "kind": "double_nat",
                "detail": (
                    f"Hop after the gateway is {second.address} at {latency:.1f} ms, "
                    "which looks like a second home router."
                ),
            }

    if cgnat:
        return {
            "kind": "cgnat",
            "detail": "ISP network uses CGNAT addressing (" + ", ".join(cgnat) + "), normal.",
        }
    if chain_private:
        return {
            "kind": "isp_private",
            "detail": "ISP network uses private addressing (" + ", ".join(chain_private) + "), normal.",
        }
    return {"kind": "none", "detail": ""}


def detect_double_nat(hops: list[TraceHop], gateway: str) -> tuple[bool, str]:
    result = classify_nat(hops, gateway)
    return result["kind"] == "double_nat", result["detail"]
