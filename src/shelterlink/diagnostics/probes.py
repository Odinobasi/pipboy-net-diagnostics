"""Live internet probes: public IP, DNS timings, SSDP, HTTP title, MTU."""

from __future__ import annotations

import json
import re
import socket
import time
import urllib.request
from typing import Any

from ..https import urlopen

DNS_NAMES = ["example.com", "cloudflare.com", "wikipedia.org", "microsoft.com"]
RESOLVERS = {
    "cloudflare": "1.1.1.1",
    "google": "8.8.8.8",
    "quad9": "9.9.9.9",
}


def fetch_text(url: str, timeout: float = 8.0) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "ShelterLink/1.0"})
    with urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


def public_identity() -> dict[str, str]:
    info = {"public_ip": "", "isp": "", "org": ""}
    try:
        trace = fetch_text("https://www.cloudflare.com/cdn-cgi/trace")
        for line in trace.splitlines():
            if line.startswith("ip="):
                info["public_ip"] = line.split("=", 1)[1].strip()
    except Exception:
        try:
            info["public_ip"] = fetch_text("https://api.ipify.org").strip()
        except Exception:
            pass
    ip = info["public_ip"]
    if ip:
        try:
            payload = json.loads(fetch_text(f"http://ip-api.com/json/{ip}?fields=status,isp,org,as,query"))
            info["isp"] = str(payload.get("isp") or "")
            info["org"] = str(payload.get("org") or payload.get("as") or "")
        except Exception:
            pass
    return info


def resolve_ms(name: str, server: str | None = None) -> float | None:
    start = time.perf_counter()
    try:
        if server:
            import dns.resolver  # type: ignore

            resolver = dns.resolver.Resolver(configure=False)
            resolver.nameservers = [server]
            resolver.lifetime = 3.0
            resolver.resolve(name, "A")
        else:
            socket.getaddrinfo(name, 80, socket.AF_INET)
        return (time.perf_counter() - start) * 1000.0
    except Exception:
        return None


def dns_timings(names: list[str]) -> dict[str, dict[str, float | None]]:
    results: dict[str, dict[str, float | None]] = {}
    for name in names:
        row: dict[str, float | None] = {"current": resolve_ms(name)}
        for label, server in RESOLVERS.items():
            row[label] = resolve_ms(name, server)
        results[name] = row
    return results


def ssdp_discover(timeout: float = 2.5) -> list[dict[str, str]]:
    message = "\r\n".join(
        [
            "M-SEARCH * HTTP/1.1",
            "HOST: 239.255.255.250:1900",
            'MAN: "ssdp:discover"',
            "MX: 2",
            "ST: upnp:rootdevice",
            "",
            "",
        ]
    ).encode("utf-8")
    found: list[dict[str, str]] = []
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
    sock.settimeout(timeout)
    try:
        sock.sendto(message, ("239.255.255.250", 1900))
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                data, addr = sock.recvfrom(65535)
            except socket.timeout:
                break
            text = data.decode("utf-8", errors="replace")
            location = ""
            server = ""
            for line in text.splitlines():
                lower = line.lower()
                if lower.startswith("location:"):
                    location = line.split(":", 1)[1].strip()
                if lower.startswith("server:"):
                    server = line.split(":", 1)[1].strip()
            found.append({"ip": addr[0], "location": location, "server": server})
    except OSError:
        return found
    finally:
        sock.close()
    return found


def http_title(url: str) -> str:
    try:
        html = fetch_text(url, timeout=4.0)
    except Exception:
        return ""
    match = re.search(r"<title>(.*?)</title>", html, re.IGNORECASE | re.DOTALL)
    return re.sub(r"\s+", " ", match.group(1)).strip() if match else ""


def friendly_from_location(location: str) -> str:
    if not location:
        return ""
    try:
        xml = fetch_text(location, timeout=4.0)
    except Exception:
        return ""
    match = re.search(r"<friendlyName>(.*?)</friendlyName>", xml, re.IGNORECASE | re.DOTALL)
    model = re.search(r"<modelName>(.*?)</modelName>", xml, re.IGNORECASE | re.DOTALL)
    parts = []
    if match:
        parts.append(match.group(1).strip())
    if model:
        parts.append(model.group(1).strip())
    return " ".join(parts)


def path_mtu(host: str = "1.1.1.1") -> int | None:
    """Best-effort path MTU using a TCP probe size is not portable; ping DF on Windows."""
    import os
    import subprocess

    if os.name != "nt":
        return 1500
    low, high = 1200, 1500
    best = None
    while low <= high:
        mid = (low + high) // 2
        payload = mid - 28
        try:
            completed = subprocess.run(
                ["ping", "-n", "1", "-f", "-l", str(payload), host],
                capture_output=True,
                text=True,
                timeout=5,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            out = (completed.stdout or "") + (completed.stderr or "")
        except Exception:
            return best
        if "DF" in out or "fragment" in out.lower() or "too big" in out.lower() or completed.returncode != 0:
            high = mid - 1
        else:
            best = mid
            low = mid + 1
    return best
