"""Safe subprocess helpers. Commands that touch hosts or reset the stack are refused."""

from __future__ import annotations

import os
import subprocess
from typing import Sequence

from .hosts_guard import (
    command_is_forbidden_stack_reset,
    command_touches_hosts,
)


class CommandBlockedError(RuntimeError):
    pass


def _guard_command(command: str | Sequence[str]) -> None:
    if command_touches_hosts(command if isinstance(command, str) else list(command)):
        raise CommandBlockedError(
            "Refusing to run a command that references the hosts file or drivers\\etc."
        )
    if command_is_forbidden_stack_reset(command if isinstance(command, str) else list(command)):
        raise CommandBlockedError(
            "Refusing to automate a full network-stack reset. See Help for the manual last-resort steps."
        )


def run_command(
    command: str | Sequence[str],
    timeout: float = 30.0,
    shell: bool | None = None,
) -> tuple[int, str, str]:
    _guard_command(command)
    use_shell = bool(shell) if shell is not None else isinstance(command, str)
    try:
        completed = subprocess.run(
            command,
            shell=use_shell,
            capture_output=True,
            text=True,
            timeout=timeout,
            encoding="utf-8",
            errors="replace",
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0,
        )
    except subprocess.TimeoutExpired as exc:
        stdout = exc.stdout.decode("utf-8", errors="replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        stderr = exc.stderr.decode("utf-8", errors="replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
        reason = f"timed out after {timeout:.0f} seconds"
        return 124, stdout, (stderr + "\n" + reason).strip()
    except OSError as exc:
        return 127, "", str(exc)
    return completed.returncode, completed.stdout or "", completed.stderr or ""


def run_powershell(script: str, timeout: float = 45.0) -> tuple[int, str, str]:
    _guard_command(script)
    command = [
        "powershell",
        "-NoProfile",
        "-NonInteractive",
        "-ExecutionPolicy",
        "Bypass",
        "-Command",
        script,
    ]
    return run_command(command, timeout=timeout, shell=False)


def is_windows() -> bool:
    return os.name == "nt"


def is_admin() -> bool:
    if not is_windows():
        return False
    try:
        import ctypes

        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False
