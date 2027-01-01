"""Window chrome: themed icon, taskbar identity, and Windows title-bar colors."""

from __future__ import annotations

import os
from typing import Any

from ..paths import asset_path

# Keep these in sync with ui.theme so importing chrome does not pull in Qt.
BG = "#050A05"
GREEN = "#7CFF6B"
GREEN_BRIGHT = "#C8FFB0"

APP_USER_MODEL_ID = "Odinobasi.ShelterLink.NetworkTerminal"

# DWMWINDOWATTRIBUTE values. Caption/text/border colors need Windows 11.
DWMWA_USE_IMMERSIVE_DARK_MODE_BEFORE_20H1 = 19
DWMWA_USE_IMMERSIVE_DARK_MODE = 20
DWMWA_BORDER_COLOR = 34
DWMWA_CAPTION_COLOR = 35
DWMWA_TEXT_COLOR = 36


def hex_to_colorref(value: str) -> int:
    """Convert #RRGGBB to a Windows COLORREF (0x00BBGGRR)."""
    raw = value.lstrip("#")
    red = int(raw[0:2], 16)
    green = int(raw[2:4], 16)
    blue = int(raw[4:6], 16)
    return red | (green << 8) | (blue << 16)


def icon_paths() -> list:
    return [asset_path(name) for name in ("shelterlink.ico", "shelterlink.png")]


def load_app_icon():
    from PySide6.QtGui import QIcon

    icon = QIcon()
    for path in icon_paths():
        if path.exists():
            icon.addFile(str(path))
    return icon


def set_windows_app_id() -> None:
    """Give the process a stable AppUserModelID so the taskbar uses our icon."""
    if os.name != "nt":
        return
    try:
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_USER_MODEL_ID)
    except Exception:
        return


def apply_app_identity(app: Any):
    set_windows_app_id()
    icon = load_app_icon()
    if not icon.isNull():
        app.setWindowIcon(icon)
    app.setApplicationName("ShelterLink")
    app.setApplicationDisplayName("ShelterLink Network Terminal")
    app.setOrganizationName("ShelterLink")
    return icon


def apply_themed_titlebar(widget: Any) -> bool:
    """Paint the native Windows caption to match the phosphor CRT theme.

    Keeps the standard frame so snap, edge-resize, and min/max/close stay native.
    Windows 11 gets caption, text, and border colors. Windows 10 falls back to
    immersive dark mode. No-op on other platforms.
    """
    if os.name != "nt":
        return False
    try:
        hwnd = int(widget.winId())
    except Exception:
        return False
    if not hwnd:
        return False
    return _apply_dwm_attributes(hwnd)


def _apply_dwm_attributes(hwnd: int) -> bool:
    try:
        import ctypes
        from ctypes import wintypes
    except Exception:
        return False

    try:
        dwmapi = ctypes.WinDLL("dwmapi")
    except Exception:
        return False

    dwmapi.DwmSetWindowAttribute.argtypes = [
        wintypes.HWND,
        wintypes.DWORD,
        ctypes.c_void_p,
        wintypes.DWORD,
    ]
    dwmapi.DwmSetWindowAttribute.restype = ctypes.HRESULT

    applied = False
    dark = ctypes.c_int(1)
    for attr in (DWMWA_USE_IMMERSIVE_DARK_MODE, DWMWA_USE_IMMERSIVE_DARK_MODE_BEFORE_20H1):
        hr = dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(dark), ctypes.sizeof(dark))
        if hr == 0:
            applied = True
            break

    colors = (
        (DWMWA_CAPTION_COLOR, hex_to_colorref(BG)),
        (DWMWA_TEXT_COLOR, hex_to_colorref(GREEN_BRIGHT)),
        (DWMWA_BORDER_COLOR, hex_to_colorref(GREEN)),
    )
    for attr, color in colors:
        value = ctypes.c_uint(color)
        hr = dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(value), ctypes.sizeof(value))
        if hr == 0:
            applied = True
    return applied


def install_titlebar_theme(app: Any):
    from PySide6.QtCore import QEvent, QObject
    from PySide6.QtWidgets import QWidget

    class TitleBarThemeFilter(QObject):
        """Re-apply DWM colors whenever a top-level window is shown or recreated."""

        def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802
            if event.type() in (QEvent.Type.Show, QEvent.Type.WinIdChange, QEvent.Type.WindowActivate):
                widget = watched if isinstance(watched, QWidget) else None
                if widget is not None and widget.isWindow():
                    apply_themed_titlebar(widget)
            return False

    filt = TitleBarThemeFilter(app)
    app.installEventFilter(filt)
    return filt
