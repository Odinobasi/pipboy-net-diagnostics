from __future__ import annotations

import os
from pathlib import Path

import pytest

from shelterlink.fixes.catalog import assert_catalog_safe, all_fixes
from shelterlink.hosts_guard import (
    HostsFileProtectedError,
    assert_write_allowed,
    command_touches_hosts,
    install_runtime_guard,
    is_protected_path,
    uninstall_runtime_guard,
)
from shelterlink.parsers.hosts import domain_blocked_by_hosts, parse_hosts
from shelterlink.diagnostics.scoring import dns_targets_for_test


FIXTURES = Path(__file__).parent / "fixtures"


def test_protected_hosts_paths():
    assert is_protected_path(r"C:\Windows\System32\drivers\etc\hosts")
    assert is_protected_path(r"C:\Windows\System32\drivers\etc")
    assert is_protected_path(r"C:/Windows/System32/drivers/etc/hosts")
    assert not is_protected_path(r"C:\Users\Michael\AppData\Local\ShelterLink\settings.json")


def test_runtime_guard_refuses_etc_writes(tmp_path):
    install_runtime_guard()
    try:
        fake = Path(r"C:\Windows\System32\drivers\etc\hosts")
        with pytest.raises(HostsFileProtectedError):
            assert_write_allowed(fake)
        with pytest.raises(HostsFileProtectedError):
            open(fake, "w", encoding="utf-8")
        with pytest.raises(HostsFileProtectedError):
            Path(r"C:\Windows\System32\drivers\etc\lmhosts").write_text("nope", encoding="utf-8")
        # Unrelated writes still work.
        target = tmp_path / "ok.txt"
        target.write_text("ok", encoding="utf-8")
        assert target.read_text(encoding="utf-8") == "ok"
    finally:
        uninstall_runtime_guard()


def test_no_fix_references_hosts_path():
    assert_catalog_safe()
    for fix in all_fixes():
        blob = " ".join([fix.id, fix.title, fix.description, fix.preview, fix.undo_hint, *fix.commands]).lower()
        assert "drivers\\etc" not in blob.replace("/", "\\")
        assert "drivers/etc" not in blob
        assert r"system32\drivers\etc" not in blob.replace("/", "\\")
        for command in fix.commands:
            assert not command_touches_hosts(command)
            assert "winsock reset" not in command.lower()
            assert "int ip reset" not in command.lower()


def test_hosts_summary_and_dns_exclusion():
    text = (FIXTURES / "hosts_adobe.txt").read_text(encoding="utf-8")
    summary = parse_hosts(text)
    assert summary.custom_entries >= 6
    assert summary.blocked_domains >= 6
    assert "user-managed, left untouched" in summary.informational_text()
    assert domain_blocked_by_hosts("activate.adobe.com", summary)
    kept = dns_targets_for_test(["example.com", "activate.adobe.com", "cloudflare.com"], summary)
    assert "activate.adobe.com" not in kept
    assert "example.com" in kept
