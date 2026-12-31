"""M-Lab ndt7 download/upload measurement (no signup)."""

from __future__ import annotations

import json
import time
import urllib.request


LOCATE = "https://locate.measurementlab.net/v2/nearest/ndt/ndt7"


def _locate() -> dict:
    req = urllib.request.Request(LOCATE, headers={"User-Agent": "ShelterLink/1.0.1"})
    with urllib.request.urlopen(req, timeout=12) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _ws_url(locate: dict, key: str) -> str:
    results = locate.get("results") or []
    if not results:
        raise RuntimeError("M-Lab locate returned no servers")
    urls = results[0].get("urls") or {}
    url = urls.get(key)
    if not url:
        raise RuntimeError(f"M-Lab locate missing {key}")
    return url


def run_ndt7(seconds: float = 10.0) -> tuple[float | None, float | None]:
    """Return (download_mbps, upload_mbps). Either value may be None on failure."""
    try:
        import websocket
    except Exception:
        return None, None
    try:
        locate = _locate()
    except Exception:
        return None, None

    down = _ndt7_download(_ws_url(locate, "wss:///ndt/v7/download"), seconds, websocket)
    up = _ndt7_upload(_ws_url(locate, "wss:///ndt/v7/upload"), seconds, websocket)
    return down, up


def _ndt7_download(url: str, seconds: float, websocket) -> float | None:
    try:
        ws = websocket.create_connection(url, timeout=12, subprotocols=["net.measurementlab.ndt.v7"])
    except Exception:
        return None
    total = 0
    start = time.perf_counter()
    try:
        while time.perf_counter() - start < seconds:
            opcode, data = ws.recv_data()
            if data:
                total += len(data)
    except Exception:
        pass
    finally:
        try:
            ws.close()
        except Exception:
            pass
    elapsed = max(0.001, time.perf_counter() - start)
    if total <= 0:
        return None
    return round((total * 8) / elapsed / 1_000_000, 1)


def _ndt7_upload(url: str, seconds: float, websocket) -> float | None:
    try:
        ws = websocket.create_connection(url, timeout=12, subprotocols=["net.measurementlab.ndt.v7"])
    except Exception:
        return None
    payload = b"0" * (1 << 16)
    total = 0
    start = time.perf_counter()
    try:
        while time.perf_counter() - start < seconds:
            ws.send_binary(payload)
            total += len(payload)
            # Drain any server measurements without blocking the send loop.
            ws.settimeout(0.0)
            try:
                ws.recv()
            except Exception:
                pass
            ws.settimeout(12)
    except Exception:
        pass
    finally:
        try:
            ws.close()
        except Exception:
            pass
    elapsed = max(0.001, time.perf_counter() - start)
    if total <= 0:
        return None
    return round((total * 8) / elapsed / 1_000_000, 1)
