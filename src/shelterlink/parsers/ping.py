"""Parse Windows ping output."""

from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass
class PingResult:
    target: str = ""
    sent: int = 0
    received: int = 0
    lost: int = 0
    loss_pct: float = 0.0
    min_ms: float | None = None
    max_ms: float | None = None
    avg_ms: float | None = None
    samples_ms: list[float] = field(default_factory=list)
    sub_ms: bool = False
    error: str = ""

    @property
    def jitter_ms(self) -> float | None:
        if len(self.samples_ms) < 2:
            return None
        diffs = [abs(self.samples_ms[i] - self.samples_ms[i - 1]) for i in range(1, len(self.samples_ms))]
        return sum(diffs) / len(diffs)

    def format_avg(self) -> str:
        if self.sub_ms or (self.avg_ms is not None and self.avg_ms < 1 and self.received):
            return "<1 ms"
        if self.avg_ms is None:
            return "n/a"
        return f"{self.avg_ms:.1f} ms"


_REPLY = re.compile(r"time(?P<op>[=<])(?P<ms>\d+(?:\.\d+)?)\s*ms", re.IGNORECASE)
_PACKETS = re.compile(
    r"Sent = (?P<sent>\d+), Received = (?P<recv>\d+), Lost = (?P<lost>\d+) \((?P<pct>\d+)% loss\)",
    re.IGNORECASE,
)
_RTT = re.compile(
    r"Minimum = (?P<min>\d+)ms, Maximum = (?P<max>\d+)ms, Average = (?P<avg>\d+)ms",
    re.IGNORECASE,
)


def parse_ping(text: str, target: str = "") -> PingResult:
    result = PingResult(target=target)
    saw_sub_ms = False
    for match in _REPLY.finditer(text):
        value = float(match.group("ms"))
        if match.group("op") == "<" or value < 1:
            saw_sub_ms = True
            result.samples_ms.append(0.5)
        else:
            result.samples_ms.append(value)
    packets = _PACKETS.search(text)
    if packets:
        result.sent = int(packets.group("sent"))
        result.received = int(packets.group("recv"))
        result.lost = int(packets.group("lost"))
        result.loss_pct = float(packets.group("pct"))
    rtt = _RTT.search(text)
    if rtt:
        result.min_ms = float(rtt.group("min"))
        result.max_ms = float(rtt.group("max"))
        result.avg_ms = float(rtt.group("avg"))
    elif result.samples_ms:
        result.min_ms = min(result.samples_ms)
        result.max_ms = max(result.samples_ms)
        result.avg_ms = sum(result.samples_ms) / len(result.samples_ms)
        result.received = result.received or len(result.samples_ms)
    # Windows prints Average = 0ms when every reply was time<1ms.
    if result.received and (saw_sub_ms or (result.avg_ms == 0 and result.samples_ms)):
        result.sub_ms = True
        if result.avg_ms is None or result.avg_ms < 1:
            result.avg_ms = 0.5
    if not text.strip():
        result.error = "no ping output"
    return result
