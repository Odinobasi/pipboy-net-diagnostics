"""CRT overlay, gauges, mascot, and history chart."""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QLabel, QWidget

from ..paths import asset_path
from .theme import AMBER, GREEN, GREEN_BRIGHT, GREEN_DIM, RED


class ScanlineOverlay(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self._phase = 0
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(80)

    def _tick(self) -> None:
        self._phase = (self._phase + 1) % 6
        self.update()

    def resizeEvent(self, event) -> None:  # noqa: N802
        if self.parent():
            self.setGeometry(self.parent().rect())
        super().resizeEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        color = QColor(0, 0, 0, 50)
        for y in range(self._phase, self.height(), 3):
            painter.fillRect(0, y, self.width(), 1, color)
        glow = QColor(124, 255, 107, 18)
        painter.fillRect(0, 0, self.width(), 8, glow)
        painter.fillRect(0, self.height() - 8, self.width(), 8, glow)


class Gauge(QWidget):
    def __init__(self, title: str, unit: str = "Mbps", maximum: float = 1200.0, parent=None) -> None:
        super().__init__(parent)
        self.title = title
        self.unit = unit
        self.maximum = maximum
        self.value = 0.0
        self.setMinimumSize(180, 180)

    def set_value(self, value: float) -> None:
        self.value = max(0.0, float(value))
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        side = min(self.width(), self.height()) - 12
        rect = QRectF((self.width() - side) / 2, 8, side, side)
        painter.setPen(QPen(QColor(GREEN_DIM), 8))
        painter.drawArc(rect, 225 * 16, -270 * 16)
        ratio = 0 if self.maximum <= 0 else min(1.0, self.value / self.maximum)
        painter.setPen(QPen(QColor(GREEN_BRIGHT), 8))
        painter.drawArc(rect, 225 * 16, int(-270 * 16 * ratio))
        painter.setPen(QColor(GREEN))
        font = QFont(self.font())
        font.setPointSize(max(14, int(side / 9)))
        painter.setFont(font)
        painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, f"{self.value:.0f}\n{self.unit}")
        painter.setPen(QColor(GREEN_DIM))
        painter.drawText(
            self.rect().adjusted(0, 0, 0, -int(side * 0.18)),
            Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignBottom,
            self.title,
        )


class MascotLabel(QLabel):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setMinimumSize(160, 160)
        self._up = QPixmap(str(asset_path("art", "mascot-thumbs-up.jpg")))
        self._down = QPixmap(str(asset_path("art", "mascot-thumbs-down.jpg")))
        self.set_ok(True)

    def set_ok(self, ok: bool) -> None:
        pix = self._up if ok else self._down
        if pix.isNull():
            self.setText("OK" if ok else "!!")
            return
        self.setPixmap(pix.scaled(220, 220, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))


class HistoryChart(QWidget):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.points: list[float] = []
        self.plan = 1000.0
        self.setMinimumHeight(140)

    def set_history(self, values: list[float], plan: float) -> None:
        self.points = values
        self.plan = plan
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#071007"))
        painter.setPen(QPen(QColor(GREEN_DIM), 1))
        painter.drawRect(self.rect().adjusted(0, 0, -1, -1))
        if not self.points:
            painter.setPen(QColor(GREEN_DIM))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "No history yet")
            return
        w, h = self.width() - 16, self.height() - 16
        peak = max(self.plan, max(self.points), 1)
        # plan line
        y_plan = 8 + h - (self.plan / peak) * h
        painter.setPen(QPen(QColor(AMBER), 1, Qt.PenStyle.DashLine))
        painter.drawLine(8, int(y_plan), 8 + w, int(y_plan))
        painter.setPen(QPen(QColor(GREEN_BRIGHT), 2))
        coords = []
        for i, value in enumerate(self.points):
            x = 8 + (w * i / max(1, len(self.points) - 1))
            y = 8 + h - (value / peak) * h
            coords.append((x, y))
        for i in range(1, len(coords)):
            painter.drawLine(int(coords[i - 1][0]), int(coords[i - 1][1]), int(coords[i][0]), int(coords[i][1]))
        painter.setBrush(QColor(GREEN))
        for x, y in coords:
            painter.drawEllipse(int(x) - 3, int(y) - 3, 6, 6)
