"""Shared result types for checks, fixes, and reports."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any


class Status(str, Enum):
    PASS = "pass"
    WARN = "warn"
    FAIL = "fail"
    INFO = "info"
    SKIP = "skip"


class Severity(int, Enum):
    INFO = 0
    LOW = 1
    MEDIUM = 2
    HIGH = 3
    CRITICAL = 4


@dataclass
class CheckResult:
    id: str
    section: str
    title: str
    status: Status
    summary: str
    detail: str = ""
    advice: str = ""
    fix_id: str | None = None
    severity: Severity = Severity.INFO
    metrics: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["status"] = self.status.value
        data["severity"] = int(self.severity)
        return data


@dataclass
class FixAction:
    id: str
    title: str
    description: str
    preview: str
    needs_admin: bool
    commands: list[str]
    undo_hint: str
    recommended: bool = True

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class SpeedSample:
    download_mbps: float | None = None
    upload_mbps: float | None = None
    idle_latency_ms: float | None = None
    download_latency_ms: float | None = None
    upload_latency_ms: float | None = None
    bufferbloat_grade: str | None = None
    server: str = "Cloudflare"
    cloudflare_down_mbps: float | None = None
    cloudflare_up_mbps: float | None = None
    ndt7_down_mbps: float | None = None
    ndt7_up_mbps: float | None = None
    ookla_down_mbps: float | None = None
    ookla_up_mbps: float | None = None
    ookla_latency_ms: float | None = None
    ookla_server: str = ""
    link_mbps: float | None = None
    note: str = ""
    https_errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ScanReport:
    started_at: str
    finished_at: str
    hostname: str
    demo: bool
    plan_name: str
    plan_down_mbps: float
    plan_up_mbps: float
    checks: list[CheckResult] = field(default_factory=list)
    speed: SpeedSample = field(default_factory=SpeedSample)
    bottleneck: str = ""
    overall: Status = Status.INFO
    hosts_summary: str = ""
    raw: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "hostname": self.hostname,
            "demo": self.demo,
            "plan_name": self.plan_name,
            "plan_down_mbps": self.plan_down_mbps,
            "plan_up_mbps": self.plan_up_mbps,
            "checks": [c.to_dict() for c in self.checks],
            "speed": self.speed.to_dict(),
            "bottleneck": self.bottleneck,
            "overall": self.overall.value,
            "hosts_summary": self.hosts_summary,
        }


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def worst_status(statuses: list[Status]) -> Status:
    order = [Status.FAIL, Status.WARN, Status.PASS, Status.INFO, Status.SKIP]
    for candidate in order:
        if candidate in statuses:
            return candidate
    return Status.INFO
