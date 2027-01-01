"""Cloudflare multi-stream speed test and loaded-latency (bufferbloat) measurement."""

from __future__ import annotations

import socket
import threading
import time
import urllib.request
from typing import Callable

from ..https import urlopen
from ..models import SpeedSample
from .scoring import bufferbloat_grade

HTTPS_ERRORS: list[str] = []
_HTTPS_LOCK = threading.Lock()


def _record_https_error(exc: BaseException) -> None:
    text = str(exc)
    with _HTTPS_LOCK:
        if text not in HTTPS_ERRORS:
            HTTPS_ERRORS.append(text)

DOWN_URL = "https://speed.cloudflare.com/__down?bytes={bytes}"
UP_URL = "https://speed.cloudflare.com/__up"
Progress = Callable[[str, float], None]


def _http_download(nbytes: int, stop: threading.Event, counter: list[int], lock: threading.Lock) -> None:
    url = DOWN_URL.format(bytes=nbytes)
    req = urllib.request.Request(url, headers={"User-Agent": "ShelterLink/1.0"})
    try:
        with urlopen(req, timeout=20) as resp:
            while not stop.is_set():
                chunk = resp.read(64 * 1024)
                if not chunk:
                    break
                with lock:
                    counter[0] += len(chunk)
    except Exception as exc:
        _record_https_error(exc)
        return


def _http_upload(nbytes: int, stop: threading.Event, counter: list[int], lock: threading.Lock) -> None:
    payload = b"0" * min(nbytes, 256 * 1024)
    sent = 0
    while not stop.is_set() and sent < nbytes:
        try:
            req = urllib.request.Request(
                UP_URL,
                data=payload,
                method="POST",
                headers={"User-Agent": "ShelterLink/1.0", "Content-Type": "application/octet-stream"},
            )
            with urlopen(req, timeout=20) as resp:
                resp.read()
            sent += len(payload)
            with lock:
                counter[0] += len(payload)
        except Exception as exc:
            _record_https_error(exc)
            return


def _run_streams(kind: str, streams: int, seconds: float, progress: Progress | None) -> float:
    stop = threading.Event()
    counter = [0]
    lock = threading.Lock()
    threads = []
    target = _http_download if kind == "down" else _http_upload
    chunk = 25_000_000 if kind == "down" else 8_000_000
    for _ in range(streams):
        thread = threading.Thread(target=target, args=(chunk, stop, counter, lock), daemon=True)
        thread.start()
        threads.append(thread)
    start = time.perf_counter()
    last = 0
    while time.perf_counter() - start < seconds:
        time.sleep(0.25)
        with lock:
            now = counter[0]
        elapsed = max(0.001, time.perf_counter() - start)
        mbps = (now * 8) / elapsed / 1_000_000
        if progress:
            progress(kind, mbps)
        last = now
        # Recycle finished download threads so the pipe stays full on gigabit.
        if kind == "down":
            alive = [t for t in threads if t.is_alive()]
            while len(alive) < streams and time.perf_counter() - start < seconds:
                thread = threading.Thread(target=target, args=(chunk, stop, counter, lock), daemon=True)
                thread.start()
                threads.append(thread)
                alive.append(thread)
    stop.set()
    elapsed = max(0.001, time.perf_counter() - start)
    with lock:
        total = counter[0]
    return (total * 8) / elapsed / 1_000_000


def tcp_ping_ms(host: str = "1.1.1.1", port: int = 443, timeout: float = 1.5) -> float | None:
    start = time.perf_counter()
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return (time.perf_counter() - start) * 1000.0
    except OSError:
        return None


def measure_latency(samples: int = 6, host: str = "1.1.1.1") -> float | None:
    values = []
    for _ in range(samples):
        ms = tcp_ping_ms(host)
        if ms is not None:
            values.append(ms)
    if not values:
        return None
    values.sort()
    return values[len(values) // 2]


def loaded_latency(kind: str, streams: int, seconds: float, progress: Progress | None) -> tuple[float, float | None]:
    samples: list[float] = []
    stop = threading.Event()

    def pinger():
        while not stop.is_set():
            ms = tcp_ping_ms()
            if ms is not None:
                samples.append(ms)
            time.sleep(0.2)

    thread = threading.Thread(target=pinger, daemon=True)
    thread.start()
    mbps = _run_streams(kind, streams, seconds, progress)
    stop.set()
    thread.join(timeout=2)
    loaded = None
    if samples:
        samples.sort()
        loaded = samples[len(samples) // 2]
    return mbps, loaded


def run_speed_test(
    progress: Progress | None = None,
    down_seconds: float = 15.0,
    up_seconds: float = 12.0,
    streams: int = 16,
    link_mbps: float | None = None,
    ookla_accepted: bool = False,
    ookla_server_id: str = "",
) -> SpeedSample:
    HTTPS_ERRORS.clear()
    idle = measure_latency()
    if progress:
        progress("idle", idle or 0)
    down, down_lat = loaded_latency("down", streams, down_seconds, progress)
    up, up_lat = loaded_latency("up", max(8, streams // 2), up_seconds, progress)
    ndt_down = ndt_up = None
    try:
        from .ndt7 import run_ndt7

        if progress:
            progress("ndt7", 0)
        ndt_down, ndt_up = run_ndt7(seconds=10.0)
        from . import ndt7 as ndt7_mod

        if ndt7_mod.LAST_ERROR:
            _record_https_error(RuntimeError(ndt7_mod.LAST_ERROR))
    except Exception as exc:
        ndt_down = ndt_up = None
        _record_https_error(exc)
    ookla = {"ok": False}
    if ookla_accepted:
        try:
            from .ookla import run_ookla

            if progress:
                progress("ookla", 0)
            ookla = run_ookla(True, ookla_server_id)
        except Exception as exc:
            ookla = {"ok": False, "error": str(exc)}
    ookla_down = ookla.get("download_mbps") if ookla.get("ok") else None
    ookla_up = ookla.get("upload_mbps") if ookla.get("ok") else None
    fallback_down = max(v for v in (down, ndt_down) if v is not None) if any(v is not None for v in (down, ndt_down)) else down
    fallback_up = max(v for v in (up, ndt_up) if v is not None) if any(v is not None for v in (up, ndt_up)) else up
    best_down = ookla_down if ookla_down is not None else fallback_down
    best_up = ookla_up if ookla_up is not None else fallback_up
    loaded = max(v for v in (down_lat, up_lat, idle) if v is not None) if any(
        v is not None for v in (down_lat, up_lat)
    ) else None
    grade = bufferbloat_grade(idle, loaded)
    note_parts = [
        f"Cloudflare {down:.0f}/{up:.0f} Mbps",
    ]
    if ndt_down is not None or ndt_up is not None:
        note_parts.append(f"M-Lab ndt7 {ndt_down or 0:.0f}/{ndt_up or 0:.0f} Mbps")
    else:
        note_parts.append("M-Lab ndt7 did not complete")
    if ookla_down is not None:
        note_parts.append(
            f"Ookla {ookla_down:.0f}/{ookla_up or 0:.0f} Mbps"
            + (f" via {ookla.get('server')}" if ookla.get("server") else "")
        )
    elif ookla_accepted:
        note_parts.append("Ookla unavailable: " + str(ookla.get("error") or "no result"))
    else:
        note_parts.append("Ookla skipped until the license is accepted")
    if link_mbps:
        note_parts.append(f"adapter link {link_mbps:.0f} Mbps")
    if HTTPS_ERRORS:
        note_parts.append("HTTPS errors: " + " | ".join(HTTPS_ERRORS[:4]))
    sample = SpeedSample(
        download_mbps=round(best_down, 1) if best_down is not None else None,
        upload_mbps=round(best_up, 1) if best_up is not None else None,
        idle_latency_ms=None if idle is None else round(idle, 1),
        download_latency_ms=None if down_lat is None else round(down_lat, 1),
        upload_latency_ms=None if up_lat is None else round(up_lat, 1),
        bufferbloat_grade=grade,
        server="Ookla Speedtest" if ookla_down is not None else "best of Cloudflare and M-Lab ndt7",
        cloudflare_down_mbps=round(down, 1),
        cloudflare_up_mbps=round(up, 1),
        ndt7_down_mbps=ndt_down,
        ndt7_up_mbps=ndt_up,
        ookla_down_mbps=ookla_down,
        ookla_up_mbps=ookla_up,
        ookla_latency_ms=ookla.get("latency_ms") if ookla.get("ok") else None,
        ookla_server=str(ookla.get("server") or ""),
        link_mbps=link_mbps,
        note="; ".join(note_parts),
        https_errors=list(HTTPS_ERRORS),
    )
    return sample
