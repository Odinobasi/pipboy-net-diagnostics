"""Always run elevated on Windows so adapter and TCP fixes can apply."""

from __future__ import annotations

import os
import sys

from .cmd import is_admin, is_windows
from .crashlog import show_error_dialog, write_log


def wants_elevation(argv: list[str] | None = None) -> bool:
    args = argv if argv is not None else sys.argv[1:]
    if os.environ.get("SHELTERLINK_NO_ELEVATE") == "1":
        return False
    if "--demo" in args or "--scan-cli" in args:
        return False
    if os.environ.get("SHELTERLINK_DEMO") == "1":
        return False
    return is_windows()


def relaunch_elevated() -> bool:
    """Return True if a new elevated process was started and this one should exit."""
    import ctypes

    if getattr(sys, "frozen", False):
        target = sys.executable
        params = " ".join(f'"{a}"' if " " in a else a for a in sys.argv[1:])
    else:
        target = sys.executable
        params = "-m shelterlink " + " ".join(f'"{a}"' if " " in a else a for a in sys.argv[1:])
    write_log(f"Requesting elevation: {target} {params}")
    rc = ctypes.windll.shell32.ShellExecuteW(None, "runas", target, params, None, 1)
    if rc <= 32:
        write_log(f"Elevation failed or was cancelled (ShellExecute={rc})")
        show_error_dialog(
            "Administrator approval needed",
            "ShelterLink needs to run as Administrator.\n"
            "The UAC prompt was cancelled or failed. Start the program again and choose Yes.",
        )
        return False
    return True


def ensure_admin(argv: list[str] | None = None) -> bool:
    """If elevation is required and missing, relaunch. Return False if this process should exit."""
    if not wants_elevation(argv):
        return True
    if is_admin():
        write_log("Running elevated")
        return True
    started = relaunch_elevated()
    return False if started or True else False
