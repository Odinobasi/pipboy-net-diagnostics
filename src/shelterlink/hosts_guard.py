"""Hard guarantee: ShelterLink never writes the Windows hosts file or drivers\\etc.

The hosts file may be read so the UI can show an informational summary.
Custom entries are user-managed and are never scored as problems.
"""

from __future__ import annotations

import builtins
import io
import os
import pathlib
from typing import Any, Callable

PROTECTED_MARKERS = (
    "\\drivers\\etc",
    "/drivers/etc",
)

_WRITE_MODES = set("wax+")


class HostsFileProtectedError(PermissionError):
    """Raised when any write is attempted under drivers\\etc."""


def normalize_path(path: Any) -> str:
    try:
        text = os.fspath(path)
    except TypeError:
        text = str(path)
    return os.path.normpath(text).replace("/", "\\").lower()


def is_protected_path(path: Any) -> bool:
    if path is None:
        return False
    normalized = normalize_path(path)
    if "\\drivers\\etc" in normalized or normalized.endswith("\\drivers\\etc"):
        return True
    # Also catch a bare hosts file sitting in an etc folder.
    if normalized.endswith("\\etc\\hosts") or normalized.endswith("/etc/hosts"):
        return True
    return False


def assert_write_allowed(path: Any) -> None:
    if is_protected_path(path):
        raise HostsFileProtectedError(
            "ShelterLink refused a write to the Windows hosts folder "
            f"(drivers\\etc). Path: {path!s}. The hosts file is user-managed "
            "and is never modified by this program."
        )


def _mode_writes(mode: str) -> bool:
    return any(flag in mode for flag in _WRITE_MODES)


_original_open = builtins.open
_original_io_open = io.open
_original_path_open = pathlib.Path.open
_original_path_write_text = pathlib.Path.write_text
_original_path_write_bytes = pathlib.Path.write_bytes
_original_replace = os.replace
_original_rename = os.rename
_original_remove = os.remove
_original_unlink = os.unlink
_guard_installed = False


def _guarded_open(file, mode="r", *args, **kwargs):
    if _mode_writes(str(mode)):
        assert_write_allowed(file)
    return _original_open(file, mode, *args, **kwargs)


def _guarded_io_open(file, mode="r", *args, **kwargs):
    if _mode_writes(str(mode)):
        assert_write_allowed(file)
    return _original_io_open(file, mode, *args, **kwargs)


def _guarded_path_open(self, mode="r", *args, **kwargs):
    if _mode_writes(str(mode)):
        assert_write_allowed(self)
    return _original_path_open(self, mode, *args, **kwargs)


def _guarded_write_text(self, *args, **kwargs):
    assert_write_allowed(self)
    return _original_path_write_text(self, *args, **kwargs)


def _guarded_write_bytes(self, *args, **kwargs):
    assert_write_allowed(self)
    return _original_path_write_bytes(self, *args, **kwargs)


def _guarded_replace(src, dst, *args, **kwargs):
    assert_write_allowed(src)
    assert_write_allowed(dst)
    return _original_replace(src, dst, *args, **kwargs)


def _guarded_rename(src, dst, *args, **kwargs):
    assert_write_allowed(src)
    assert_write_allowed(dst)
    return _original_rename(src, dst, *args, **kwargs)


def _guarded_remove(path, *args, **kwargs):
    assert_write_allowed(path)
    return _original_remove(path, *args, **kwargs)


def _guarded_unlink(path, *args, **kwargs):
    assert_write_allowed(path)
    return _original_unlink(path, *args, **kwargs)


def install_runtime_guard() -> None:
    """Patch file APIs so any write under drivers\\etc raises immediately."""
    global _guard_installed
    if _guard_installed:
        return
    builtins.open = _guarded_open  # type: ignore[assignment]
    io.open = _guarded_io_open  # type: ignore[assignment]
    pathlib.Path.open = _guarded_path_open  # type: ignore[assignment]
    pathlib.Path.write_text = _guarded_write_text  # type: ignore[assignment]
    pathlib.Path.write_bytes = _guarded_write_bytes  # type: ignore[assignment]
    os.replace = _guarded_replace  # type: ignore[assignment]
    os.rename = _guarded_rename  # type: ignore[assignment]
    os.remove = _guarded_remove  # type: ignore[assignment]
    os.unlink = _guarded_unlink  # type: ignore[assignment]
    _guard_installed = True


def uninstall_runtime_guard() -> None:
    """Restore original APIs. Used only by unit tests."""
    global _guard_installed
    builtins.open = _original_open
    io.open = _original_io_open
    pathlib.Path.open = _original_path_open  # type: ignore[assignment]
    pathlib.Path.write_text = _original_path_write_text  # type: ignore[assignment]
    pathlib.Path.write_bytes = _original_path_write_bytes  # type: ignore[assignment]
    os.replace = _original_replace
    os.rename = _original_rename
    os.remove = _original_remove
    os.unlink = _original_unlink
    _guard_installed = False


def read_hosts_text(hosts_path: str | os.PathLike[str] | None = None) -> str:
    """Read-only hosts access. Never opens the file for writing."""
    path = hosts_path or default_hosts_path()
    with _original_open(path, "r", encoding="utf-8", errors="replace") as handle:
        return handle.read()


def default_hosts_path() -> str:
    windir = os.environ.get("SystemRoot") or os.environ.get("WINDIR") or r"C:\Windows"
    return os.path.join(windir, "System32", "drivers", "etc", "hosts")


def command_touches_hosts(command: str | list[str]) -> bool:
    """True if a command string appears to target the hosts file or etc folder."""
    if isinstance(command, (list, tuple)):
        text = " ".join(str(part) for part in command)
    else:
        text = str(command)
    lowered = text.lower().replace("/", "\\")
    needles = (
        "drivers\\etc",
        "\\etc\\hosts",
        "system32\\drivers\\etc",
    )
    return any(n in lowered for n in needles)


FORBIDDEN_FIX_COMMANDS = (
    "netsh int ip reset",
    "netsh winsock reset",
    "netsh winsock reset catalog",
    "netcfg -d",
    "reset network",
)


def command_is_forbidden_stack_reset(command: str | list[str]) -> bool:
    if isinstance(command, (list, tuple)):
        text = " ".join(str(part) for part in command)
    else:
        text = str(command)
    lowered = " ".join(text.lower().split())
    return any(item in lowered for item in FORBIDDEN_FIX_COMMANDS)
