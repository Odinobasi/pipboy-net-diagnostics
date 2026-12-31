"""Save HTML and text reports. Never writes under drivers\\etc."""

from __future__ import annotations

from html import escape
from pathlib import Path

from .hosts_guard import assert_write_allowed
from .models import ScanReport, Status
from .paths import reports_dir


def render_text(report: ScanReport) -> str:
    lines = [
        "ShelterLink Network Terminal — connection report",
        f"Finished: {report.finished_at}",
        f"Host: {report.hostname}",
        f"Plan: {report.plan_name} ({report.plan_down_mbps:.0f} down / {report.plan_up_mbps:.0f} up)",
        f"Overall: {report.overall.value.upper()}",
        f"Bottleneck: {report.bottleneck}",
        f"Hosts: {report.hosts_summary}",
        "",
        f"Download: {report.speed.download_mbps}",
        f"Upload: {report.speed.upload_mbps}",
        f"Idle latency: {report.speed.idle_latency_ms}",
        f"Bufferbloat: {report.speed.bufferbloat_grade}",
        "",
    ]
    for check in report.checks:
        lines.append(f"[{check.status.value.upper():4}] {check.section:8} {check.title}: {check.summary}")
        if check.advice:
            lines.append(f"         Advice: {check.advice}")
    lines.append("")
    lines.append("Hosts file entries are user-managed and were not changed.")
    return "\n".join(lines) + "\n"


def render_html(report: ScanReport) -> str:
    rows = []
    colors = {
        Status.PASS: "#7CFF6B",
        Status.WARN: "#E6C35C",
        Status.FAIL: "#FF6B4A",
        Status.INFO: "#9AD0FF",
        Status.SKIP: "#888",
    }
    for check in report.checks:
        color = colors.get(check.status, "#7CFF6B")
        rows.append(
            "<tr>"
            f"<td style='color:{color}'>{escape(check.status.value.upper())}</td>"
            f"<td>{escape(check.section)}</td>"
            f"<td>{escape(check.title)}</td>"
            f"<td>{escape(check.summary)}</td>"
            f"<td>{escape(check.advice)}</td>"
            "</tr>"
        )
    return f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>ShelterLink report</title>
<style>
body {{ background:#071107; color:#7CFF6B; font-family: Consolas, monospace; padding: 24px; }}
h1,h2 {{ color:#B6FF9A; }}
table {{ border-collapse: collapse; width: 100%; }}
td,th {{ border: 1px solid #1f4d1f; padding: 6px 8px; text-align: left; }}
.note {{ color:#E6C35C; }}
</style></head><body>
<h1>ShelterLink Network Terminal</h1>
<p>Finished {escape(report.finished_at)} on {escape(report.hostname)}</p>
<p>Plan: {escape(report.plan_name)} — {report.plan_down_mbps:.0f} / {report.plan_up_mbps:.0f} Mbps</p>
<p>Overall: {escape(report.overall.value.upper())} — {escape(report.bottleneck)}</p>
<p>Download {report.speed.download_mbps} Mbps · Upload {report.speed.upload_mbps} Mbps ·
Idle {report.speed.idle_latency_ms} ms · Bufferbloat {escape(str(report.speed.bufferbloat_grade))}</p>
<p class="note">{escape(report.hosts_summary)}</p>
<table><thead><tr><th>Status</th><th>Section</th><th>Check</th><th>Summary</th><th>Advice</th></tr></thead>
<tbody>
{''.join(rows)}
</tbody></table>
<p class="note">The Windows hosts file is user-managed. ShelterLink never writes, resets, or repairs it.</p>
</body></html>
"""


def save_report(report: ScanReport) -> tuple[Path, Path]:
    stamp = report.finished_at.replace(":", "").replace("+00:00", "Z")
    folder = reports_dir()
    text_path = folder / f"shelterlink-{stamp}.txt"
    html_path = folder / f"shelterlink-{stamp}.html"
    assert_write_allowed(text_path)
    assert_write_allowed(html_path)
    text_path.write_text(render_text(report), encoding="utf-8")
    html_path.write_text(render_html(report), encoding="utf-8")
    return html_path, text_path
