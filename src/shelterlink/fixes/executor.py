"""Apply and undo fixes. Elevates only when a fix needs admin."""

from __future__ import annotations

import json
import os
import sys
from typing import Any

from ..cmd import is_admin, is_windows, run_command, run_powershell
from ..hosts_guard import command_is_forbidden_stack_reset, command_touches_hosts
from .catalog import FIXES
from .undo import pop_undo, push_undo


class FixError(RuntimeError):
    pass


def _guard(command: str) -> None:
    if command_touches_hosts(command):
        raise FixError("Blocked: command references the hosts file.")
    if command_is_forbidden_stack_reset(command):
        raise FixError("Blocked: full stack reset is not automated.")


def snapshot_prior(fix_id: str, adapter: str, wifi: str = "Wi-Fi") -> dict[str, Any]:
    prior: dict[str, Any] = {"fix_id": fix_id, "adapter": adapter, "wifi": wifi}
    if not is_windows():
        prior["demo"] = True
        return prior
    if fix_id in {"disable_eee", "disable_nic_powersave", "set_autoneg"}:
        display = {
            "disable_eee": "Energy-Efficient Ethernet",
            "disable_nic_powersave": "Selective Suspend",
            "set_autoneg": "Speed & Duplex",
        }[fix_id]
        _, out, _ = run_powershell(
            f"Get-NetAdapterAdvancedProperty -Name '{adapter}' -DisplayName '{display}' | "
            "Select-Object DisplayName,DisplayValue | ConvertTo-Json"
        )
        prior["advanced"] = out
    elif fix_id == "tcp_autotune_normal":
        _, out, _ = run_command(["netsh", "int", "tcp", "show", "global"])
        prior["tcp"] = out
    elif fix_id == "enable_rss":
        _, out, _ = run_command(["netsh", "int", "tcp", "show", "global"])
        prior["tcp"] = out
    elif fix_id == "set_fast_dns":
        _, out, _ = run_powershell(
            f"Get-DnsClientServerAddress -InterfaceAlias '{adapter}' -AddressFamily IPv4 | ConvertTo-Json"
        )
        prior["dns"] = out
    elif fix_id == "prefer_ethernet":
        _, out, _ = run_powershell(
            f"Get-NetIPInterface -InterfaceAlias '{wifi}' -AddressFamily IPv4 | Select-Object InterfaceMetric | ConvertTo-Json"
        )
        prior["wifi_metric"] = out
    elif fix_id == "clear_proxy":
        _, out, _ = run_powershell(
            "Get-ItemProperty 'HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Internet Settings' | "
            "Select-Object ProxyEnable,ProxyServer | ConvertTo-Json"
        )
        prior["proxy"] = out
    elif fix_id == "cap_delivery_opt":
        _, out, _ = run_powershell(
            "Get-ItemProperty 'HKLM:\\SOFTWARE\\Policies\\Microsoft\\Windows\\DeliveryOptimization' "
            "-ErrorAction SilentlyContinue | ConvertTo-Json"
        )
        prior["do"] = out
    return prior


def apply_fix(fix_id: str, adapter: str = "Ethernet", wifi: str = "Wi-Fi", dry_run: bool = False) -> str:
    fix = FIXES.get(fix_id)
    if not fix:
        raise FixError(f"Unknown fix: {fix_id}")
    commands = [c.format(adapter=adapter, wifi=wifi) for c in fix.commands]
    for command in commands:
        _guard(command)
    if dry_run or not is_windows():
        return "Demo/dry-run: " + " | ".join(commands)
    if fix.needs_admin and not is_admin():
        return elevate_fix(fix_id, adapter, wifi)
    prior = snapshot_prior(fix_id, adapter, wifi)
    outputs = []
    for command in commands:
        if command.lower().startswith("netsh") or command.lower().startswith("ipconfig"):
            code, out, err = run_command(command, timeout=40, shell=True)
        else:
            code, out, err = run_powershell(command, timeout=40)
        if code != 0:
            raise FixError(err or out or f"Command failed: {command}")
        outputs.append(out.strip())
    prior["applied"] = commands
    push_undo(prior)
    return "\n".join(outputs) or "Fix applied."


def undo_last() -> str:
    record = pop_undo()
    if not record:
        return "Nothing to undo."
    if record.get("demo") or not is_windows():
        return f"Demo undo of {record.get('fix_id')}."
    fix_id = record.get("fix_id")
    adapter = record.get("adapter") or "Ethernet"
    wifi = record.get("wifi") or "Wi-Fi"
    if fix_id in {"disable_eee", "disable_nic_powersave", "set_autoneg"} and record.get("advanced"):
        try:
            data = json.loads(record["advanced"])
            if isinstance(data, list):
                data = data[0]
            display = data.get("DisplayName")
            value = data.get("DisplayValue")
            if display and value:
                run_powershell(
                    f"Set-NetAdapterAdvancedProperty -Name '{adapter}' -DisplayName '{display}' -DisplayValue '{value}'"
                )
                return f"Restored {display} to {value}."
        except Exception as exc:
            raise FixError(str(exc)) from exc
    if fix_id == "tcp_autotune_normal":
        run_command("netsh int tcp set global autotuninglevel=normal", shell=True)
        return "TCP auto-tuning left at normal (safe default)."
    if fix_id == "enable_rss":
        run_command("netsh int tcp set global rss=enabled", shell=True)
        return "RSS left enabled (safe default)."
    if fix_id == "set_fast_dns" and record.get("dns"):
        try:
            data = json.loads(record["dns"])
            servers = data.get("ServerAddresses") or []
            if servers:
                joined = ",".join(servers)
                run_powershell(
                    f"Set-DnsClientServerAddress -InterfaceAlias '{adapter}' -ServerAddresses {joined}"
                )
                return f"Restored DNS servers: {joined}"
        except Exception:
            run_powershell(f"Set-DnsClientServerAddress -InterfaceAlias '{adapter}' -ResetServerAddresses")
            return "Reset DNS servers to DHCP."
    if fix_id == "prefer_ethernet" and record.get("wifi_metric"):
        try:
            data = json.loads(record["wifi_metric"])
            metric = data.get("InterfaceMetric")
            if metric is not None:
                run_powershell(f"Set-NetIPInterface -InterfaceAlias '{wifi}' -InterfaceMetric {int(metric)}")
                return f"Restored Wi-Fi metric to {metric}."
        except Exception as exc:
            raise FixError(str(exc)) from exc
    if fix_id == "clear_proxy" and record.get("proxy"):
        try:
            data = json.loads(record["proxy"])
            enable = int(data.get("ProxyEnable") or 0)
            server = str(data.get("ProxyServer") or "")
            run_powershell(
                "Set-ItemProperty -Path 'HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Internet Settings' "
                f"-Name ProxyEnable -Value {enable}"
            )
            if server:
                run_powershell(
                    "Set-ItemProperty -Path 'HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Internet Settings' "
                    f"-Name ProxyServer -Value '{server}'"
                )
            return "Restored previous proxy settings."
        except Exception as exc:
            raise FixError(str(exc)) from exc
    return f"Undo recorded for {fix_id}, but no automatic restore was needed."


def elevate_fix(fix_id: str, adapter: str, wifi: str) -> str:
    """Relaunch this program elevated for a single fix."""
    if not is_windows():
        return "Elevation is only used on Windows."
    import ctypes

    exe = sys.executable
    if getattr(sys, "frozen", False):
        params = f"--apply-fix {fix_id} --adapter \"{adapter}\" --wifi \"{wifi}\""
        target = exe
    else:
        params = f"-m shelterlink --apply-fix {fix_id} --adapter \"{adapter}\" --wifi \"{wifi}\""
        target = exe
    rc = ctypes.windll.shell32.ShellExecuteW(None, "runas", target, params, None, 1)
    if rc <= 32:
        raise FixError("Administrator approval was cancelled or failed.")
    return "Fix was sent to an elevated ShelterLink process. Re-scan after it finishes."
