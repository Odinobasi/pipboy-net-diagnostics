"""Check GitHub Releases for a newer portable exe, swap in place, relaunch."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

from .. import GITHUB_OWNER, GITHUB_REPO, __version__
from ..hosts_guard import assert_write_allowed
from ..https import urlopen
from ..paths import executable_path, frozen

API = f"https://api.github.com/repos/{GITHUB_OWNER}/{GITHUB_REPO}/releases/latest"
RELEASES_PAGE = f"https://github.com/{GITHUB_OWNER}/{GITHUB_REPO}/releases/latest"


def _parse_version(tag: str) -> tuple[int, ...]:
    text = tag.strip().lstrip("vV")
    parts = []
    for piece in text.split("."):
        digits = "".join(ch for ch in piece if ch.isdigit())
        parts.append(int(digits or 0))
    return tuple(parts or [0])


def fetch_latest_release() -> dict:
    req = urllib.request.Request(
        API,
        headers={"User-Agent": "ShelterLink-Updater", "Accept": "application/vnd.github+json"},
    )
    with urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


def pick_exe_asset(release: dict) -> dict | None:
    assets = release.get("assets") or []
    exes = [a for a in assets if str(a.get("name", "")).lower().endswith(".exe")]
    if not exes:
        return None
    for asset in exes:
        name = str(asset.get("name", "")).lower()
        if "portable" in name or "shelterlink" in name:
            return asset
    return exes[0]


def check_for_update() -> dict:
    try:
        release = fetch_latest_release()
    except Exception as exc:
        message = str(exc)
        if "404" in message:
            message = "No GitHub Release published yet."
        return {
            "ok": False,
            "error": message,
            "update": False,
            "release_page": RELEASES_PAGE,
        }
    tag = str(release.get("tag_name") or "")
    newer = _parse_version(tag) > _parse_version(__version__)
    asset = pick_exe_asset(release) if newer else None
    return {
        "ok": True,
        "update": bool(newer and asset),
        "tag": tag,
        "current": __version__,
        "asset_name": None if not asset else asset.get("name"),
        "url": None if not asset else asset.get("browser_download_url"),
        "notes": release.get("body") or "",
    }


def download_asset(url: str, dest: Path) -> Path:
    assert_write_allowed(dest)
    req = urllib.request.Request(url, headers={"User-Agent": "ShelterLink-Updater"})
    with urlopen(req, timeout=120) as resp, dest.open("wb") as handle:
        while True:
            chunk = resp.read(64 * 1024)
            if not chunk:
                break
            handle.write(chunk)
    return dest


def apply_update_and_relaunch(download_url: str) -> str:
    if not frozen() and os.name != "nt":
        return "Auto-update swap runs on the packaged Windows exe."
    current = executable_path()
    tmp_dir = Path(tempfile.mkdtemp(prefix="shelterlink-update-"))
    new_exe = tmp_dir / "ShelterLink-portable.exe"
    download_asset(download_url, new_exe)
    if os.name != "nt":
        return f"Downloaded update to {new_exe}"
    bat = tmp_dir / "swap.bat"
    # Wait for this process to exit, replace the portable exe, then relaunch.
    # The v1.0.1 exe embeds requireAdministrator, so Windows elevates on start.
    # Start-Process -Verb RunAs is a fallback if the manifest prompt is skipped.
    bat.write_text(
        "\r\n".join(
            [
                "@echo off",
                "ping 127.0.0.1 -n 4 > nul",
                f'copy /Y "{new_exe}" "{current}"',
                f'powershell -NoProfile -Command "Start-Process -FilePath \'{current}\' -Verb RunAs"',
                "del \"%~f0\"",
            ]
        ),
        encoding="utf-8",
    )
    subprocess.Popen(["cmd", "/c", str(bat)], close_fds=True)
    sys.exit(0)
