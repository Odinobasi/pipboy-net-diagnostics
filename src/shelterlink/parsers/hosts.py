"""Read-only hosts-file summary. Custom entries are never treated as faults."""

from __future__ import annotations

from dataclasses import dataclass, field


BLOCK_TARGETS = {"0.0.0.0", "127.0.0.1", "::1", "::"}


@dataclass
class HostsEntry:
    ip: str
    names: list[str]
    comment: str = ""


@dataclass
class HostsSummary:
    custom_entries: int = 0
    blocked_domains: int = 0
    blocked_names: list[str] = field(default_factory=list)
    entries: list[HostsEntry] = field(default_factory=list)
    readable: bool = True
    error: str = ""

    def informational_text(self) -> str:
        if not self.readable:
            return "Hosts file could not be read (informational only; left untouched)."
        return (
            f"{self.custom_entries} custom entries, blocking {self.blocked_domains} domains, "
            "user-managed, left untouched"
        )


def parse_hosts(text: str) -> HostsSummary:
    summary = HostsSummary()
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        comment = ""
        if "#" in line:
            line, comment = line.split("#", 1)
            line = line.strip()
            comment = comment.strip()
        parts = line.split()
        if len(parts) < 2:
            continue
        ip = parts[0]
        names = [n.lower().rstrip(".") for n in parts[1:]]
        # Skip the conventional localhost mappings that ship with Windows.
        conventional = {
            ("127.0.0.1", "localhost"),
            ("::1", "localhost"),
            ("127.0.0.1", "localhost.localdomain"),
        }
        if len(names) == 1 and (ip, names[0]) in conventional:
            continue
        entry = HostsEntry(ip=ip, names=names, comment=comment)
        summary.entries.append(entry)
        summary.custom_entries += 1
        if ip in BLOCK_TARGETS:
            for name in names:
                summary.blocked_names.append(name)
                summary.blocked_domains += 1
    return summary


def domain_blocked_by_hosts(domain: str, summary: HostsSummary) -> bool:
    needle = domain.lower().rstrip(".")
    for blocked in summary.blocked_names:
        if needle == blocked or needle.endswith("." + blocked):
            return True
    return False
