"""Fix catalog. No action may reference the hosts file or reset the whole stack."""

from __future__ import annotations

from ..hosts_guard import command_is_forbidden_stack_reset, command_touches_hosts
from ..models import FixAction

FIXES: dict[str, FixAction] = {
    "disable_eee": FixAction(
        id="disable_eee",
        title="Disable Energy Efficient Ethernet",
        description="Turns off Energy Efficient / Green Ethernet on the active adapter.",
        preview="Set Energy-Efficient Ethernet / Green Ethernet to Disabled on the active Ethernet adapter.",
        needs_admin=True,
        commands=["Set-NetAdapterAdvancedProperty -Name '{adapter}' -DisplayName 'Energy-Efficient Ethernet' -DisplayValue 'Disabled'"],
        undo_hint="Restore the previous DisplayValue recorded before the change.",
    ),
    "disable_nic_powersave": FixAction(
        id="disable_nic_powersave",
        title="Disable adapter power saving",
        description="Turns off Selective Suspend / power saving on the Ethernet adapter.",
        preview="Set Selective Suspend (or Power Saving Mode) to Disabled on the active adapter.",
        needs_admin=True,
        commands=["Set-NetAdapterAdvancedProperty -Name '{adapter}' -DisplayName 'Selective Suspend' -DisplayValue 'Disabled'"],
        undo_hint="Restore the previous power-saving value.",
    ),
    "set_autoneg": FixAction(
        id="set_autoneg",
        title="Restore Speed & Duplex auto-negotiate",
        description="Sets Speed & Duplex back to Auto Negotiation.",
        preview="Set Speed & Duplex to Auto Negotiation on the active Ethernet adapter.",
        needs_admin=True,
        commands=["Set-NetAdapterAdvancedProperty -Name '{adapter}' -DisplayName 'Speed & Duplex' -DisplayValue 'Auto Negotiation'"],
        undo_hint="Restore the previous Speed & Duplex value.",
    ),
    "tcp_autotune_normal": FixAction(
        id="tcp_autotune_normal",
        title="Set TCP auto-tuning to normal",
        description="Restores Receive Window Auto-Tuning to the Windows default.",
        preview="netsh int tcp set global autotuninglevel=normal",
        needs_admin=True,
        commands=["netsh int tcp set global autotuninglevel=normal"],
        undo_hint="Set autotuninglevel back to the recorded previous level.",
    ),
    "enable_rss": FixAction(
        id="enable_rss",
        title="Re-enable Receive Side Scaling",
        description="Turns RSS back on so gigabit traffic can use multiple CPU cores.",
        preview="netsh int tcp set global rss=enabled",
        needs_admin=True,
        commands=["netsh int tcp set global rss=enabled"],
        undo_hint="Restore the previous RSS state.",
    ),
    "flush_dns": FixAction(
        id="flush_dns",
        title="Flush DNS cache",
        description="Clears the Windows DNS resolver cache only.",
        preview="ipconfig /flushdns",
        needs_admin=False,
        commands=["ipconfig /flushdns"],
        undo_hint="DNS cache refill happens automatically; nothing to undo.",
        recommended=False,
    ),
    "renew_dhcp": FixAction(
        id="renew_dhcp",
        title="Renew DHCP lease",
        description="Releases and renews the IPv4 DHCP lease on the active adapter.",
        preview="ipconfig /release then ipconfig /renew",
        needs_admin=False,
        commands=["ipconfig /release", "ipconfig /renew"],
        undo_hint="The previous lease is replaced by the router; reconnect if needed.",
        recommended=False,
    ),
    "set_fast_dns": FixAction(
        id="set_fast_dns",
        title="Use a faster DNS resolver",
        description="Sets the adapter DNS servers to Cloudflare (1.1.1.1 and 1.0.0.1).",
        preview="Set DNS on the active adapter to 1.1.1.1 and 1.0.0.1. Previous servers are saved for Undo.",
        needs_admin=True,
        commands=["Set-DnsClientServerAddress -InterfaceAlias '{adapter}' -ServerAddresses 1.1.1.1,1.0.0.1"],
        undo_hint="Restore the DNS servers recorded before the change.",
    ),
    "prefer_ethernet": FixAction(
        id="prefer_ethernet",
        title="Prefer Ethernet over Wi-Fi",
        description="Raises the Wi-Fi interface metric so wired traffic stays on Ethernet.",
        preview="Set the Wi-Fi interface metric to 5000 so Ethernet wins. Wi-Fi stays available.",
        needs_admin=True,
        commands=["Set-NetIPInterface -InterfaceAlias '{wifi}' -InterfaceMetric 5000"],
        undo_hint="Restore the previous Wi-Fi interface metric.",
    ),
    "restart_adapter": FixAction(
        id="restart_adapter",
        title="Restart the Ethernet adapter",
        description="Disables and re-enables the active Ethernet adapter.",
        preview="Restart-NetAdapter -Name '{adapter}'",
        needs_admin=True,
        commands=["Restart-NetAdapter -Name '{adapter}' -Confirm:$false"],
        undo_hint="The adapter comes back up on its own.",
        recommended=False,
    ),
    "cap_delivery_opt": FixAction(
        id="cap_delivery_opt",
        title="Cap Delivery Optimization bandwidth",
        description="Limits Windows Update peer-to-peer upload so it cannot eat the uplink.",
        preview="Set Delivery Optimization max upload to 5 Mbps.",
        needs_admin=True,
        commands=[
            "New-Item -Path 'HKLM:\\SOFTWARE\\Policies\\Microsoft\\Windows\\DeliveryOptimization' -Force | Out-Null; "
            "Set-ItemProperty -Path 'HKLM:\\SOFTWARE\\Policies\\Microsoft\\Windows\\DeliveryOptimization' -Name DOMaxUploadBandwidth -Value 5 -Type DWord"
        ],
        undo_hint="Remove or restore the previous DOMaxUploadBandwidth value.",
        recommended=False,
    ),
    "clear_proxy": FixAction(
        id="clear_proxy",
        title="Remove stale proxy settings",
        description="Turns off the current-user WinINET proxy.",
        preview="Set HKCU Internet Settings ProxyEnable=0. Previous server is saved for Undo.",
        needs_admin=False,
        commands=[
            "Set-ItemProperty -Path 'HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Internet Settings' -Name ProxyEnable -Value 0"
        ],
        undo_hint="Restore ProxyEnable and ProxyServer from the undo record.",
    ),
}


def all_fixes() -> list[FixAction]:
    return list(FIXES.values())


def assert_catalog_safe() -> None:
    for fix in FIXES.values():
        blob = " ".join([fix.id, fix.title, fix.description, fix.preview, fix.undo_hint, *fix.commands])
        lowered = blob.lower().replace("/", "\\")
        if command_touches_hosts(blob) or "drivers\\etc" in lowered or "\\etc\\hosts" in lowered:
            raise AssertionError(f"Fix {fix.id} references the hosts path")
        for command in fix.commands:
            if command_touches_hosts(command):
                raise AssertionError(f"Fix {fix.id} command touches hosts: {command}")
            if command_is_forbidden_stack_reset(command):
                raise AssertionError(f"Fix {fix.id} automates a forbidden stack reset")
        # Explicit: no fix id or command may mention the hosts path.
        if "system32\\drivers\\etc" in blob.lower().replace("/", "\\"):
            raise AssertionError(f"Fix {fix.id} mentions the hosts path")
