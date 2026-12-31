"""Parse `netsh int tcp show global`."""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass
class TcpGlobal:
    rss: str = ""
    autotune: str = ""
    congestion: str = ""
    ecn: str = ""
    timestamps: str = ""
    rsc: str = ""
    raw: str = ""


_LINE = re.compile(r"^(?P<key>.+?)\s*:\s*(?P<value>.+?)\s*$")


def parse_netsh_tcp_global(text: str) -> TcpGlobal:
    result = TcpGlobal(raw=text)
    for line in text.splitlines():
        match = _LINE.match(line.strip())
        if not match:
            continue
        key = match.group("key").strip().lower()
        value = match.group("value").strip()
        if "receive-side scaling" in key or key == "rss":
            result.rss = value
        elif "auto-tuning" in key or "autotuning" in key:
            result.autotune = value
        elif "congestion control" in key:
            result.congestion = value
        elif "ecn capability" in key:
            result.ecn = value
        elif "timestamps" in key:
            result.timestamps = value
        elif "receive segment coalescing" in key:
            result.rsc = value
    return result
