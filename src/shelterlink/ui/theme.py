"""Phosphor CRT stylesheet and font loading."""

from __future__ import annotations

from PySide6.QtGui import QFont, QFontDatabase

from ..paths import asset_path

GREEN = "#7CFF6B"
GREEN_DIM = "#3FAF38"
GREEN_BRIGHT = "#C8FFB0"
AMBER = "#E6C35C"
RED = "#FF6B4A"
BG = "#050A05"
PANEL = "#0A140A"
LINE = "#1C4A1C"

STYLESHEET = f"""
QMainWindow, QWidget {{
    background-color: {BG};
    color: {GREEN};
    font-family: "VT323", "Share Tech Mono", "Cascadia Mono", monospace;
    font-size: 20px;
}}
QTabWidget::pane {{
    border: 2px solid {LINE};
    background: {PANEL};
    top: -1px;
}}
QTabBar::tab {{
    background: #071007;
    color: {GREEN_DIM};
    border: 2px solid {LINE};
    padding: 8px 16px;
    margin-right: 4px;
    min-width: 90px;
}}
QTabBar::tab:selected {{
    color: {BG};
    background: {GREEN};
    border-color: {GREEN_BRIGHT};
}}
QTabBar::tab:hover {{
    color: {GREEN_BRIGHT};
}}
QPushButton {{
    background: #0C1A0C;
    color: {GREEN};
    border: 2px solid {GREEN_DIM};
    padding: 6px 14px;
    min-height: 28px;
}}
QPushButton:hover {{
    background: #143014;
    color: {GREEN_BRIGHT};
    border-color: {GREEN};
}}
QPushButton:pressed {{
    background: {GREEN};
    color: {BG};
}}
QPushButton:disabled {{
    color: #2A5A2A;
    border-color: #1A3A1A;
}}
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {{
    background: #071007;
    color: {GREEN_BRIGHT};
    border: 1px solid {LINE};
    padding: 4px;
    selection-background-color: {GREEN_DIM};
}}
QTextEdit, QPlainTextEdit, QListWidget, QTableWidget {{
    background: #071007;
    color: {GREEN};
    border: 1px solid {LINE};
    gridline-color: {LINE};
}}
QHeaderView::section {{
    background: #0C1A0C;
    color: {GREEN_BRIGHT};
    border: 1px solid {LINE};
    padding: 4px;
}}
QScrollBar:vertical {{
    background: #071007;
    width: 12px;
}}
QScrollBar::handle:vertical {{
    background: {GREEN_DIM};
    min-height: 24px;
}}
QProgressBar {{
    border: 2px solid {LINE};
    background: #071007;
    color: {GREEN_BRIGHT};
    text-align: center;
}}
QProgressBar::chunk {{
    background: {GREEN_DIM};
}}
QLabel#title {{
    color: {GREEN_BRIGHT};
    font-size: 34px;
    letter-spacing: 2px;
}}
QLabel#subtitle {{
    color: {GREEN_DIM};
    font-size: 18px;
}}
QCheckBox {{
    color: {GREEN};
    spacing: 8px;
}}
QGroupBox {{
    border: 1px solid {LINE};
    margin-top: 12px;
    padding: 8px;
}}
QGroupBox::title {{
    subcontrol-origin: margin;
    left: 8px;
    color: {GREEN_BRIGHT};
}}
QStatusBar {{
    background: #071007;
    color: {GREEN_DIM};
}}
"""


def load_fonts() -> str:
    family = "VT323"
    for filename in ("VT323-Regular.ttf", "ShareTechMono-Regular.ttf"):
        path = asset_path("fonts", filename)
        if path.exists():
            QFontDatabase.addApplicationFont(str(path))
    families = QFontDatabase.families()
    if "VT323" in families:
        family = "VT323"
    elif "Share Tech Mono" in families:
        family = "Share Tech Mono"
    return family


def app_font(family: str, size: int = 18) -> QFont:
    font = QFont(family, size)
    font.setStyleHint(QFont.StyleHint.Monospace)
    return font
