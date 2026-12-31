"""Crash logging and a visible error dialog. Windowed exes otherwise die silently."""

from __future__ import annotations

import os
import sys
import traceback
from datetime import datetime, timezone
from pathlib import Path


def log_paths() -> list[Path]:
    paths: list[Path] = []
    try:
        if getattr(sys, "frozen", False):
            paths.append(Path(sys.executable).resolve().parent / "ShelterLink-crash.log")
        else:
            paths.append(Path.cwd() / "ShelterLink-crash.log")
    except Exception:
        pass
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    paths.append(base / "ShelterLink" / "ShelterLink-crash.log")
    return paths


def write_log(message: str) -> Path | None:
    stamp = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    text = f"[{stamp}] {message.rstrip()}\n"
    written = None
    for path in log_paths():
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as handle:
                handle.write(text)
            written = path
        except Exception:
            continue
    return written


def show_error_dialog(title: str, message: str) -> None:
    try:
        from PySide6.QtWidgets import QApplication, QMessageBox

        app = QApplication.instance() or QApplication(sys.argv)
        QMessageBox.critical(None, title, message)
        return
    except Exception:
        pass
    if os.name == "nt":
        try:
            import ctypes

            ctypes.windll.user32.MessageBoxW(None, message, title, 0x10)
            return
        except Exception:
            pass
    try:
        sys.stderr.write(f"{title}: {message}\n")
    except Exception:
        pass


def install_excepthook() -> None:
    def _hook(exc_type, exc, tb):
        detail = "".join(traceback.format_exception(exc_type, exc, tb))
        path = write_log(detail)
        show_error_dialog(
            "ShelterLink failed to start",
            f"{exc_type.__name__}: {exc}\n\nDetails were written to:\n{path or 'ShelterLink-crash.log'}",
        )

    sys.excepthook = _hook


def guard_main(fn):
    def wrapped(*args, **kwargs):
        install_excepthook()
        write_log("ShelterLink starting")
        try:
            return fn(*args, **kwargs)
        except SystemExit:
            raise
        except Exception:
            detail = traceback.format_exc()
            path = write_log(detail)
            show_error_dialog(
                "ShelterLink failed to start",
                f"{detail[-1500:]}\n\nDetails were written to:\n{path or 'ShelterLink-crash.log'}",
            )
            return 1

    return wrapped
