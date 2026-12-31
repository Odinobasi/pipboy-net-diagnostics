"""Parse `route print` IPv4 tables."""

from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass
class Route:
    destination: str
    netmask: str
    gateway: str
    interface: str
    metric: int


@dataclass
class RouteTable:
    ipv4: list[Route] = field(default_factory=list)

    @property
    def default_routes(self) -> list[Route]:
        return [r for r in self.ipv4 if r.destination == "0.0.0.0" and r.netmask == "0.0.0.0"]


_ROW = re.compile(
    r"^\s*(?P<dest>\d+\.\d+\.\d+\.\d+)\s+"
    r"(?P<mask>\d+\.\d+\.\d+\.\d+)\s+"
    r"(?P<gw>\S+)\s+"
    r"(?P<iface>\d+\.\d+\.\d+\.\d+)\s+"
    r"(?P<metric>\d+)\s*$"
)


def parse_route_print(text: str) -> RouteTable:
    table = RouteTable()
    in_v4 = False
    for line in text.splitlines():
        if "IPv4 Route Table" in line:
            in_v4 = True
            continue
        if "IPv6 Route Table" in line:
            in_v4 = False
            continue
        if not in_v4:
            continue
        match = _ROW.match(line)
        if not match:
            continue
        table.ipv4.append(
            Route(
                destination=match.group("dest"),
                netmask=match.group("mask"),
                gateway=match.group("gw"),
                interface=match.group("iface"),
                metric=int(match.group("metric")),
            )
        )
    return table
