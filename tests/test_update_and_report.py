from __future__ import annotations

from shelterlink.diagnostics.runner import run_scan
from shelterlink.report import render_html, render_text
from shelterlink.settings import Settings
from shelterlink.update.github import _parse_version, pick_exe_asset


def test_version_compare():
    assert _parse_version("v1.0.1") > _parse_version("1.0.0")
    assert _parse_version("v1.0.0") == _parse_version("1.0.0")


def test_pick_exe_asset():
    release = {
        "assets": [
            {"name": "notes.txt", "browser_download_url": "http://x/notes"},
            {"name": "ShelterLink-portable.exe", "browser_download_url": "http://x/exe"},
        ]
    }
    asset = pick_exe_asset(release)
    assert asset["name"].endswith(".exe")


def test_report_mentions_hosts_guarantee():
    report = run_scan(Settings(), force_demo=True, run_speed=False)
    text = render_text(report)
    html = render_html(report)
    assert "never writes" in html.lower() or "never" in html.lower()
    assert "left untouched" in text or "user-managed" in text
