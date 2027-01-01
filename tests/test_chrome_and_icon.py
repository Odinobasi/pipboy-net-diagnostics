from __future__ import annotations

import os
import struct
from pathlib import Path

from shelterlink import __version__
from shelterlink.paths import asset_path
from shelterlink.ui.chrome import (
    APP_USER_MODEL_ID,
    DWMWA_BORDER_COLOR,
    DWMWA_CAPTION_COLOR,
    DWMWA_TEXT_COLOR,
    DWMWA_USE_IMMERSIVE_DARK_MODE,
    DWMWA_USE_IMMERSIVE_DARK_MODE_BEFORE_20H1,
    apply_themed_titlebar,
    hex_to_colorref,
    icon_paths,
    set_windows_app_id,
)

ROOT = Path(__file__).resolve().parents[1]
REQUIRED_SIZES = {16, 24, 32, 48, 64, 128, 256}


def _ico_sizes(path: Path) -> set[int]:
    data = path.read_bytes()
    reserved, kind, count = struct.unpack_from("<HHH", data, 0)
    assert reserved == 0
    assert kind == 1
    sizes = set()
    for index in range(count):
        width, height, *_rest = struct.unpack_from("<BBBBHHII", data, 6 + 16 * index)
        sizes.add(256 if width == 0 else width)
        assert (256 if height == 0 else height) == (256 if width == 0 else width)
    return sizes


def test_version_is_104():
    assert __version__ == "1.0.4"


def test_icon_assets_exist_and_ico_has_required_sizes():
    ico = asset_path("shelterlink.ico")
    png = asset_path("shelterlink.png")
    svg = asset_path("shelterlink.svg")
    assert ico.exists()
    assert png.exists()
    assert svg.exists()
    assert _ico_sizes(ico) == REQUIRED_SIZES
    assert png.stat().st_size > 1000
    assert all(path.exists() for path in icon_paths())


def test_pyinstaller_spec_uses_custom_icon():
    spec = (ROOT / "shelterlink.spec").read_text(encoding="utf-8")
    assert 'icon="assets/shelterlink.ico"' in spec
    assert "ShelterLink-portable" in spec
    source = (ROOT / "src" / "shelterlink" / "ui" / "main_window.py").read_text(encoding="utf-8")
    assert "setWindowIcon" in source
    assert "apply_themed_titlebar" in source
    entry = (ROOT / "src" / "shelterlink" / "__main__.py").read_text(encoding="utf-8")
    assert "set_windows_app_id" in entry
    assert "apply_app_identity" in entry


def test_colorref_matches_theme():
    assert hex_to_colorref("#050A05") == 0x00050A05
    assert hex_to_colorref("#7CFF6B") == 0x006BFF7C
    assert hex_to_colorref("#C8FFB0") == 0x00B0FFC8
    assert hex_to_colorref("#112233") == 0x00332211


def test_dwm_attribute_ids():
    assert DWMWA_USE_IMMERSIVE_DARK_MODE == 20
    assert DWMWA_USE_IMMERSIVE_DARK_MODE_BEFORE_20H1 == 19
    assert DWMWA_BORDER_COLOR == 34
    assert DWMWA_CAPTION_COLOR == 35
    assert DWMWA_TEXT_COLOR == 36
    assert APP_USER_MODEL_ID == "Odinobasi.ShelterLink.NetworkTerminal"


def test_titlebar_and_appid_are_safe_off_windows():
    set_windows_app_id()
    if os.name != "nt":
        class Dummy:
            def winId(self):
                return 1

        assert apply_themed_titlebar(Dummy()) is False


def test_window_and_app_load_custom_icon():
    """Run in a child process so Qt does not poison later subprocess tests."""
    import subprocess
    import sys

    env = os.environ.copy()
    env["QT_QPA_PLATFORM"] = env.get("QT_QPA_PLATFORM", "offscreen")
    env["PYTHONPATH"] = str(ROOT / "src")
    env["SHELTERLINK_DEMO"] = "1"
    script = """
from PySide6.QtWidgets import QApplication
from shelterlink.ui.chrome import apply_app_identity, load_app_icon
app = QApplication.instance() or QApplication([])
icon = apply_app_identity(app)
assert not icon.isNull()
loaded = load_app_icon()
assert not loaded.isNull()
assert loaded.availableSizes()
print("ok")
"""
    result = subprocess.run(
        [sys.executable, "-c", script],
        cwd=str(ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )
    if result.returncode != 0:
        combined = (result.stdout or "") + (result.stderr or "")
        lowered = combined.lower()
        if (
            "could not connect" in lowered
            or "qt.qpa" in lowered
            or "libegl" in lowered
            or "cannot open shared object file" in lowered
        ):
            import pytest

            pytest.skip("Qt platform libraries unavailable: " + combined[-400:])
        raise AssertionError(combined)
    assert "ok" in result.stdout
