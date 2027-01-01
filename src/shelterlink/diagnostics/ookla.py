"""On-demand official Ookla Speedtest CLI. Not bundled in the portable exe.

License: Ookla EULA grants personal, non-commercial use of the CLI on a
personal computer. Redistribution is not allowed, so ShelterLink downloads
the official Windows zip only after the user accepts the license and GDPR
notice in the UI.

Official download page: https://www.speedtest.net/apps/cli
Windows x64 zip: https://install.speedtest.net/app/cli/ookla-speedtest-1.3.0-win64.zip
EULA: https://www.speedtest.net/about/eula
Terms: https://www.speedtest.net/about/terms
Privacy: https://www.speedtest.net/about/privacy
"""

from __future__ import annotations

import json
import os
import zipfile
from pathlib import Path
from typing import Any
from urllib.request import Request

from ..https import urlopen

from ..cmd import run_command
from ..hosts_guard import assert_write_allowed
from ..paths import data_dir

OOKLA_ZIP_URL = "https://install.speedtest.net/app/cli/ookla-speedtest-1.3.0-win64.zip"
OOKLA_EULA = "https://www.speedtest.net/about/eula"
OOKLA_TERMS = "https://www.speedtest.net/about/terms"
OOKLA_PRIVACY = "https://www.speedtest.net/about/privacy"

LICENSE_TEXT = (
    "Speedtest CLI is licensed by Ookla for personal, non-commercial use on a "
    "personal computer. ShelterLink does not bundle it. If you agree, ShelterLink "
    "will download the official Windows CLI from Ookla and run it with "
    "--accept-license --accept-gdpr.\n\n"
    f"EULA: {OOKLA_EULA}\n"
    f"Terms: {OOKLA_TERMS}\n"
    f"Privacy: {OOKLA_PRIVACY}\n\n"
    "Ookla may collect data such as IP address and approximate location. "
    "See the Privacy Policy for how that data may be shared."
)


def ookla_dir() -> Path:
    path = data_dir() / "ookla"
    path.mkdir(parents=True, exist_ok=True)
    return path


def cli_path() -> Path:
    name = "speedtest.exe" if os.name == "nt" else "speedtest"
    return ookla_dir() / name


def ensure_cli() -> Path:
    dest = cli_path()
    if dest.exists():
        return dest
    zip_path = ookla_dir() / "ookla-speedtest-win64.zip"
    assert_write_allowed(zip_path)
    req = Request(OOKLA_ZIP_URL, headers={"User-Agent": "ShelterLink/1.0.2"})
    with urlopen(req, timeout=60) as resp, zip_path.open("wb") as handle:
        handle.write(resp.read())
    with zipfile.ZipFile(zip_path) as archive:
        archive.extractall(ookla_dir())
    if not dest.exists():
        # Some zips nest the binary.
        matches = list(ookla_dir().rglob("speedtest.exe"))
        if matches:
            return matches[0]
        raise FileNotFoundError("Ookla zip did not contain speedtest.exe")
    return dest


def _run_cli(args: list[str], timeout: float = 90.0) -> tuple[int, str, str]:
    exe = ensure_cli()
    return run_command([str(exe), *args], timeout=timeout)


def list_servers(accepted: bool) -> list[dict[str, Any]]:
    if not accepted:
        return []
    code, out, _err = _run_cli(
        ["-L", "-f", "json", "--accept-license", "--accept-gdpr"],
        timeout=40,
    )
    if code != 0 or not out.strip():
        return []
    try:
        data = json.loads(out)
    except json.JSONDecodeError:
        return []
    servers = data.get("servers") if isinstance(data, dict) else data
    if not isinstance(servers, list):
        return []
    return servers


def parse_ookla_json(text: str) -> dict[str, Any]:
    data = json.loads(text)
    download = data.get("download") or {}
    upload = data.get("upload") or {}
    ping = data.get("ping") or {}
    server = data.get("server") or {}

    def mbps(section: dict) -> float | None:
        bandwidth = section.get("bandwidth")
        if bandwidth is None:
            return None
        # Ookla JSON bandwidth is bytes per second.
        return round(float(bandwidth) * 8 / 1_000_000, 2)

    location = ", ".join(part for part in (server.get("name"), server.get("location")) if part)
    return {
        "download_mbps": mbps(download),
        "upload_mbps": mbps(upload),
        "latency_ms": ping.get("latency"),
        "jitter_ms": ping.get("jitter"),
        "server": location or str(server.get("id") or ""),
        "server_id": server.get("id"),
        "isp": data.get("isp") or "",
        "raw": data,
    }


def run_ookla(accepted: bool, server_id: str = "") -> dict[str, Any]:
    if not accepted:
        return {"ok": False, "error": "Ookla license was not accepted."}
    if os.name != "nt" and not cli_path().exists():
        return {"ok": False, "error": "Ookla Speedtest CLI is downloaded on Windows only."}
    args = ["-f", "json", "--accept-license", "--accept-gdpr"]
    if server_id:
        args.extend(["--server-id", str(server_id)])
    try:
        code, out, err = _run_cli(args, timeout=120)
    except Exception as exc:
        return {"ok": False, "error": str(exc)}
    if code != 0 or not out.strip():
        return {"ok": False, "error": err or out or f"speedtest exited {code}"}
    try:
        parsed = parse_ookla_json(out)
    except json.JSONDecodeError as exc:
        return {"ok": False, "error": f"Could not parse Ookla JSON: {exc}"}
    parsed["ok"] = parsed.get("download_mbps") is not None
    return parsed
