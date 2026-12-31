"""Resource and writable-data locations, including PyInstaller onefile."""

from __future__ import annotations

import os
import sys
from pathlib import Path


def frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def bundle_root() -> Path:
    if frozen():
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return Path(__file__).resolve().parents[2]


def asset_path(*parts: str) -> Path:
    return bundle_root() / "assets" / Path(*parts)


def data_dir() -> Path:
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    path = base / "ShelterLink"
    path.mkdir(parents=True, exist_ok=True)
    return path


def reports_dir() -> Path:
    path = data_dir() / "reports"
    path.mkdir(parents=True, exist_ok=True)
    return path


def history_path() -> Path:
    return data_dir() / "history.json"


def settings_path() -> Path:
    return data_dir() / "settings.json"


def undo_path() -> Path:
    return data_dir() / "undo.json"


def executable_path() -> Path:
    if frozen():
        return Path(sys.executable).resolve()
    return Path(sys.argv[0]).resolve()
