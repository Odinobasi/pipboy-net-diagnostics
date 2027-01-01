"""Read-only cable modem status from the standard 192.168.100.1 page."""

from __future__ import annotations

import re
import urllib.request

from ..https import urlopen


MODEM_URLS = (
    "http://192.168.100.1/",
    "http://192.168.100.1/cmconnectionstatus.html",
    "http://192.168.100.1/Docsis_system.php",
    "http://192.168.100.1/RgConnect.asp",
)


def _fetch(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "ShelterLink/1.0.1"})
    with urlopen(req, timeout=3) as resp:
        return resp.read().decode("utf-8", errors="replace")


def _first(patterns: list[str], text: str) -> str:
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE | re.DOTALL)
        if match:
            return re.sub(r"\s+", " ", match.group(1)).strip()
    return ""


def read_modem_status() -> dict:
    html = ""
    for url in MODEM_URLS:
        try:
            html = _fetch(url)
            if html:
                break
        except Exception:
            continue
    if not html:
        return {"reachable": False}
    text = re.sub(r"<[^>]+>", " ", html)
    model = _first(
        [
            r"Model(?:\s*Name)?\s*[:#]?\s*([A-Za-z0-9._-]{3,24})",
            r"(SB\d{4}|MB\d{4}|CM\d{3,4}|CODA-?\d+)",
        ],
        text,
    )
    docsis = _first([r"DOCSIS\s*([0-9.]+)"], text)
    ds = _first([r"(\d+)\s*(?:Locked|Downstream).*Channel", r"Downstream\s*Channels?\s*[:#]?\s*(\d+)"], text)
    us = _first([r"Upstream\s*Channels?\s*[:#]?\s*(\d+)"], text)
    power = _first([r"Power(?:\s*Level)?\s*[:#]?\s*([-\d.]+\s*dBmV)"], text)
    snr = _first([r"(?:SNR|Signal to Noise)\s*[:#]?\s*([-\d.]+\s*dB)"], text)
    return {
        "reachable": True,
        "model": model,
        "docsis": docsis,
        "ds_channels": ds,
        "us_channels": us,
        "power": power,
        "snr": snr,
    }
