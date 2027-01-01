"""Main ShelterLink window: resizable retro vault terminal."""

from __future__ import annotations

import os
import webbrowser
from pathlib import Path

from PySide6.QtCore import Qt, QEvent, QThread, Signal
from PySide6.QtGui import QCloseEvent, QFont
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSplitter,
    QStatusBar,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ..history import append_history, load_history
from ..models import ScanReport, Status
from ..report import save_report
from ..settings import XFINITY_PLANS, Settings, load_settings, plan_up_floor, save_settings
from ..update.github import apply_update_and_relaunch, check_for_update
from ..diagnostics.runner import run_scan
from ..fixes.catalog import FIXES, all_fixes
from ..fixes.executor import apply_fix, undo_last
from .chrome import apply_themed_titlebar, load_app_icon
from .sounds import SoundBoard
from .theme import AMBER, GREEN, GREEN_BRIGHT, RED
from .widgets import Gauge, HistoryChart, MascotLabel, ScanlineOverlay


class ScanWorker(QThread):
    progress = Signal(object)
    speed = Signal(str, float)
    finished_ok = Signal(object)
    failed = Signal(str)

    def __init__(self, settings: Settings, demo: bool, run_speed: bool) -> None:
        super().__init__()
        self.settings = settings
        self.demo = demo
        self.run_speed = run_speed

    def run(self) -> None:
        try:
            report = run_scan(
                self.settings,
                force_demo=self.demo,
                run_speed=self.run_speed,
                progress=self.progress.emit,
                speed_progress=lambda kind, mbps: self.speed.emit(kind, mbps),
            )
            self.finished_ok.emit(report)
        except Exception as exc:
            self.failed.emit(str(exc))


class UpdateWorker(QThread):
    finished_ok = Signal(object)

    def run(self) -> None:
        self.finished_ok.emit(check_for_update())


class MainWindow(QMainWindow):
    def __init__(self, demo: bool = False) -> None:
        super().__init__()
        self.demo = demo or os.environ.get("SHELTERLINK_DEMO") == "1"
        self.settings = load_settings()
        self.sounds = SoundBoard()
        self.sounds.muted = self.settings.mute
        self.report: ScanReport | None = None
        self.worker: ScanWorker | None = None
        self.setWindowTitle("ShelterLink Network Terminal")
        icon = load_app_icon()
        if not icon.isNull():
            self.setWindowIcon(icon)
        self.resize(self.settings.window_width, self.settings.window_height)
        if self.settings.window_x is not None and self.settings.window_y is not None:
            self.move(self.settings.window_x, self.settings.window_y)
        self._build()
        self.overlay = ScanlineOverlay(self)
        self.overlay.raise_()
        self._refresh_history()
        self.statusBar().showMessage("Ready. Hosts file is user-managed and will not be changed.")
        self._start_update_check()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        if hasattr(self, "overlay"):
            self.overlay.setGeometry(self.rect())

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802
        geo = self.geometry()
        self.settings.window_width = geo.width()
        self.settings.window_height = geo.height()
        self.settings.window_x = geo.x()
        self.settings.window_y = geo.y()
        self.settings.mute = self.sounds.muted
        save_settings(self.settings)
        super().closeEvent(event)

    def _build(self) -> None:
        root = QWidget()
        layout = QVBoxLayout(root)
        header = QHBoxLayout()
        titles = QVBoxLayout()
        title = QLabel("SHELTERLINK")
        title.setObjectName("title")
        subtitle = QLabel("PERSONAL NETWORK TERMINAL  ·  RETRO VAULT CRT")
        subtitle.setObjectName("subtitle")
        titles.addWidget(title)
        titles.addWidget(subtitle)
        header.addLayout(titles, 1)
        self.mute_box = QCheckBox("Mute")
        self.mute_box.setChecked(self.settings.mute)
        self.mute_box.toggled.connect(self._toggle_mute)
        header.addWidget(self.mute_box)
        self.scan_btn = QPushButton("RUN SCAN")
        self.scan_btn.clicked.connect(self.start_scan)
        header.addWidget(self.scan_btn)
        self.refresh_btn = QPushButton("REFRESH / UPDATE")
        self.refresh_btn.clicked.connect(self._manual_refresh)
        header.addWidget(self.refresh_btn)
        layout.addLayout(header)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._status_tab(), "STATUS")
        self.tabs.addTab(self._section_tab("LINK"), "LINK")
        self.tabs.addTab(self._section_tab("ROUTER"), "ROUTER")
        self.tabs.addTab(self._section_tab("INTERNET"), "INTERNET")
        self.tabs.addTab(self._speed_tab(), "SPEED")
        self.tabs.addTab(self._fixes_tab(), "FIXES")
        self.tabs.addTab(self._log_tab(), "LOG")
        self.tabs.addTab(self._settings_tab(), "DATA")
        self.tabs.addTab(self._help_tab(), "HELP")
        layout.addWidget(self.tabs, 1)
        self.setCentralWidget(root)
        self.setStatusBar(QStatusBar())

    def _status_tab(self) -> QWidget:
        page = QWidget()
        layout = QHBoxLayout(page)
        left = QVBoxLayout()
        self.mascot = MascotLabel()
        left.addWidget(self.mascot)
        self.overall_label = QLabel("OVERALL: STANDBY")
        self.overall_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        left.addWidget(self.overall_label)
        self.bottleneck_label = QLabel("Run a scan to grade the link.")
        self.bottleneck_label.setWordWrap(True)
        self.bottleneck_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        left.addWidget(self.bottleneck_label)
        left.addStretch(1)
        layout.addLayout(left, 1)
        right = QVBoxLayout()
        self.plan_label = QLabel(self._plan_text())
        right.addWidget(self.plan_label)
        self.progress_name = QLabel("STANDBY")
        self.progress_name.setStyleSheet("font-size: 26px;")
        right.addWidget(self.progress_name)
        self.progress_step = QLabel("Step 0 of 0")
        right.addWidget(self.progress_step)
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 12)
        self.progress_bar.setValue(0)
        self.progress_bar.setMinimumHeight(28)
        right.addWidget(self.progress_bar)
        self.live_results = QTextEdit()
        self.live_results.setReadOnly(True)
        self.live_results.setMaximumHeight(140)
        self.live_results.setPlaceholderText("Live results appear here during a scan.")
        right.addWidget(self.live_results)
        self.status_text = QTextEdit()
        self.status_text.setReadOnly(True)
        right.addWidget(self.status_text, 1)
        self.update_label = QLabel("")
        self.update_label.setWordWrap(True)
        self.update_label.setOpenExternalLinks(True)
        self.update_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        right.addWidget(self.update_label)
        self.hosts_label = QLabel("Hosts: not scanned yet. User-managed, never modified.")
        self.hosts_label.setWordWrap(True)
        right.addWidget(self.hosts_label)
        self.history_chart = HistoryChart()
        right.addWidget(self.history_chart)
        layout.addLayout(right, 2)
        return page

    def _section_tab(self, section: str) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        view = QTextEdit()
        view.setReadOnly(True)
        layout.addWidget(view)
        if section == "ROUTER":
            open_btn = QPushButton("OPEN ROUTER ADMIN PAGE")
            open_btn.clicked.connect(self._open_router)
            layout.addWidget(open_btn)
        setattr(self, f"section_{section}", view)
        return page

    def _speed_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        gauges = QHBoxLayout()
        self.down_gauge = Gauge("DOWNLOAD", maximum=max(1200.0, self.settings.plan_down_mbps * 1.2))
        self.up_gauge = Gauge("UPLOAD", maximum=max(150.0, self.settings.plan_up_mbps * 1.5))
        self.lat_gauge = Gauge("LATENCY", unit="ms", maximum=120)
        gauges.addWidget(self.down_gauge)
        gauges.addWidget(self.up_gauge)
        gauges.addWidget(self.lat_gauge)
        layout.addLayout(gauges, 1)
        self.speed_label = QLabel(
            "Speed test runs as part of RUN SCAN. Primary engine is the official Ookla Speedtest CLI "
            "(downloaded on demand after you accept the license). Cloudflare 16-stream and M-Lab ndt7 "
            "are shown beside it. Gigabit Ethernet typically tops out around 940 Mbps."
        )
        self.speed_label.setWordWrap(True)
        layout.addWidget(self.speed_label)
        self.bloat_label = QLabel("Bufferbloat grade: —")
        layout.addWidget(self.bloat_label)
        return page

    def _fixes_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        note = QLabel(
            "Each fix shows exactly what it will change, asks before running, records the prior value, "
            "and can be undone. Hosts entries are never offered as a fix. Full stack resets are manual-only."
        )
        note.setWordWrap(True)
        layout.addWidget(note)
        self.fix_list = QListWidget()
        layout.addWidget(self.fix_list, 1)
        row = QHBoxLayout()
        apply_btn = QPushButton("FIX SELECTED")
        apply_btn.clicked.connect(self._fix_selected)
        all_btn = QPushButton("FIX ALL RECOMMENDED")
        all_btn.clicked.connect(self._fix_all)
        undo_btn = QPushButton("UNDO LAST FIX")
        undo_btn.clicked.connect(self._undo)
        row.addWidget(apply_btn)
        row.addWidget(all_btn)
        row.addWidget(undo_btn)
        layout.addLayout(row)
        help_box = QTextEdit()
        help_box.setReadOnly(True)
        help_box.setMaximumHeight(140)
        help_box.setPlainText(
            "Last-resort manual steps (never automated):\n"
            "1. netsh int ip reset\n"
            "2. netsh winsock reset\n"
            "3. Windows Settings → Network & internet → Advanced network settings → Network reset\n"
            "These rewrite large parts of the stack and require a reboot. ShelterLink will not run them.\n"
            "Cable, 100 Mbps link, USB 2.0 ports, and ISP faults need hardware or provider action, not a button."
        )
        layout.addWidget(help_box)
        return page

    def _log_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        self.log = QTextEdit()
        self.log.setReadOnly(True)
        layout.addWidget(self.log, 1)
        save_btn = QPushButton("SAVE HTML + TEXT REPORT")
        save_btn.clicked.connect(self._save_report)
        layout.addWidget(save_btn)
        return page

    def _settings_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        box = QGroupBox("Plan comparison")
        form = QFormLayout(box)
        self.plan_combo = QComboBox()
        for plan in XFINITY_PLANS:
            self.plan_combo.addItem(plan["name"], plan)
        idx = next((i for i, p in enumerate(XFINITY_PLANS) if p["name"] == self.settings.plan_name), 4)
        self.plan_combo.setCurrentIndex(idx)
        self.plan_combo.currentIndexChanged.connect(self._plan_changed)
        self.down_spin = QDoubleSpinBox()
        self.down_spin.setRange(10, 10000)
        self.down_spin.setValue(self.settings.plan_down_mbps)
        self.up_spin = QDoubleSpinBox()
        self.up_spin.setRange(1, 5000)
        self.up_spin.setValue(self.settings.plan_up_mbps)
        form.addRow("Plan", self.plan_combo)
        form.addRow("Download Mbps", self.down_spin)
        form.addRow("Upload Mbps", self.up_spin)
        self.modem_edit = QLineEdit()
        self.modem_edit.setPlaceholderText("Optional, e.g. SB6183")
        self.modem_edit.setText(getattr(self.settings, "modem_model", ""))
        form.addRow("Modem model", self.modem_edit)
        self.server_combo = QComboBox()
        self.server_combo.addItem("Auto / nearest (Comcast Richmond if Ookla picks it)", "")
        if getattr(self.settings, "ookla_server_id", ""):
            self.server_combo.addItem(f"Saved server {self.settings.ookla_server_id}", self.settings.ookla_server_id)
            self.server_combo.setCurrentIndex(1)
        form.addRow("Ookla server", self.server_combo)
        layout.addWidget(box)
        save_btn = QPushButton("SAVE SETTINGS")
        save_btn.clicked.connect(self._save_plan)
        layout.addWidget(save_btn)
        note = QLabel(
            "Upload varies by area. Older Xfinity nodes often provision about 20-40 Mbps up on gigabit; "
            "mid-split areas are often about 100 Mbps; DOCSIS 4.0 can be symmetrical. "
            "Pick the tier that matches your Broadband Facts label, or type the exact numbers."
        )
        note.setWordWrap(True)
        layout.addWidget(note)
        about = QLabel(
            "ShelterLink is original software with a retro vault CRT look. "
            "It is not affiliated with any game studio. Fonts: VT323 and Share Tech Mono (SIL OFL)."
        )
        about.setWordWrap(True)
        layout.addWidget(about)
        layout.addStretch(1)
        return page

    def _help_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        help_box = QTextEdit()
        help_box.setReadOnly(True)
        help_box.setPlainText(
            "Windows protected your PC (SmartScreen)\n"
            "This portable exe is not code-signed, so Windows SmartScreen may say "
            "\"Windows protected your PC\". Click More info, then Run anyway.\n\n"
            "Administrator\n"
            "ShelterLink asks for UAC once at launch and runs elevated so adapter and TCP fixes can apply.\n\n"
            "Hosts file\n"
            "Custom hosts entries are user-managed and never changed.\n\n"
            "Upload speeds\n"
            "Xfinity upload depends on the node. Set your exact plan on the DATA tab.\n\n"
            "Last-resort resets (never automated): netsh int ip reset, netsh winsock reset, Windows Network reset."
        )
        layout.addWidget(help_box)
        return page

    def _plan_text(self) -> str:
        return (
            f"PLAN: {self.settings.plan_name}  ·  "
            f"{self.settings.plan_down_mbps:.0f} Mbps down / {self.settings.plan_up_mbps:.0f} Mbps up"
        )

    def _toggle_mute(self, muted: bool) -> None:
        self.sounds.muted = muted

    def _plan_changed(self, index: int) -> None:
        plan = self.plan_combo.itemData(index)
        if plan:
            self.down_spin.setValue(plan["down"])
            self.up_spin.setValue(plan["up"])
            self.settings.plan_up_floor_mbps = float(plan.get("up_floor") or plan_up_floor(plan["name"], plan["up"]))

    def _save_plan(self) -> None:
        self.settings.plan_name = self.plan_combo.currentText()
        self.settings.plan_down_mbps = float(self.down_spin.value())
        self.settings.plan_up_mbps = float(self.up_spin.value())
        plan = self.plan_combo.currentData()
        if plan:
            self.settings.plan_up_floor_mbps = float(plan.get("up_floor") or plan_up_floor(self.settings.plan_name, self.settings.plan_up_mbps))
        self.settings.modem_model = self.modem_edit.text().strip()
        self.settings.ookla_server_id = str(self.server_combo.currentData() or "")
        save_settings(self.settings)
        self.plan_label.setText(self._plan_text())
        self.sounds.play("ok")

    def _ensure_ookla_acceptance(self) -> None:
        if self.demo or self.settings.ookla_license_accepted:
            return
        from ..diagnostics.ookla import LICENSE_TEXT

        answer = QMessageBox.question(
            self,
            "Ookla Speedtest license",
            LICENSE_TEXT + "\n\nAccept the Ookla license and GDPR notice and use Speedtest CLI as the primary test?",
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.settings.ookla_license_accepted = True
            save_settings(self.settings)
            self._refresh_ookla_servers()

    def _refresh_ookla_servers(self) -> None:
        if not self.settings.ookla_license_accepted or self.demo:
            return
        try:
            from ..diagnostics.ookla import list_servers

            servers = list_servers(True)
        except Exception:
            return
        current = self.settings.ookla_server_id
        self.server_combo.clear()
        self.server_combo.addItem("Auto / nearest (Comcast Richmond if Ookla picks it)", "")
        for server in servers[:20]:
            label = f"{server.get('name', 'server')} — {server.get('location', '')} ({server.get('id')})"
            self.server_combo.addItem(label, str(server.get("id") or ""))
        if current:
            idx = self.server_combo.findData(current)
            if idx >= 0:
                self.server_combo.setCurrentIndex(idx)

    def start_scan(self) -> None:
        self.sounds.play("click")
        self._ensure_ookla_acceptance()
        self.scan_btn.setEnabled(False)
        self.statusBar().showMessage("Scanning...")
        self.progress_name.setText("STARTING SCAN")
        self.progress_step.setText("Step 0 of 7")
        self.progress_bar.setValue(0)
        self.live_results.clear()
        self.tabs.setCurrentIndex(0)
        self.worker = ScanWorker(self.settings, demo=self.demo, run_speed=True)
        self.worker.progress.connect(self._on_progress)
        self.worker.speed.connect(self._on_speed)
        self.worker.finished_ok.connect(self._on_report)
        self.worker.failed.connect(self._on_fail)
        self.worker.start()

    def _on_progress(self, message) -> None:
        if isinstance(message, dict):
            name = str(message.get("name") or "")
            step = int(message.get("step") or 0)
            total = int(message.get("total") or 7)
            line = str(message.get("line") or name)
            self.progress_name.setText(name.upper())
            self.progress_step.setText(f"Step {step} of {total}")
            self.progress_bar.setRange(0, total)
            self.progress_bar.setValue(step)
            self.live_results.append(f"[{step}/{total}] {line}")
            self.statusBar().showMessage(f"{name} ({step}/{total})")
            self.log.append(f"{name}: {line}")
            return
        text = str(message)
        self.statusBar().showMessage(text)
        self.log.append(text)

    def _on_speed(self, kind: str, value: float) -> None:
        if kind == "down":
            self.down_gauge.set_value(value)
        elif kind == "up":
            self.up_gauge.set_value(value)
        elif kind == "idle":
            self.lat_gauge.set_value(value)

    def _on_fail(self, message: str) -> None:
        self.scan_btn.setEnabled(True)
        self.sounds.play("warn")
        self.progress_name.setText("SCAN INTERRUPTED")
        self.live_results.append("Scan could not finish: " + message)
        self.statusBar().showMessage("Scan interrupted: " + message)
        self.log.append("Scan interrupted: " + message)

    def _on_report(self, report: ScanReport) -> None:
        self.report = report
        self.scan_btn.setEnabled(True)
        ok = report.overall != Status.FAIL
        self.mascot.set_ok(ok)
        color = GREEN_BRIGHT if ok else (AMBER if report.overall == Status.WARN else RED)
        self.overall_label.setText(f"OVERALL: {report.overall.value.upper()}")
        self.overall_label.setStyleSheet(f"color: {color}; font-size: 26px;")
        self.bottleneck_label.setText(f"Likely bottleneck: {report.bottleneck}")
        self.hosts_label.setText("Hosts: " + report.hosts_summary)
        self._fill_status(report)
        for section in ("LINK", "ROUTER", "INTERNET"):
            self._fill_section(section, report)
        self._fill_speed(report)
        self._fill_fixes(report)
        append_history(report)
        self._refresh_history()
        self.sounds.play("ok" if ok else "warn")
        self.progress_name.setText("SCAN COMPLETE")
        self.progress_step.setText(f"Step {self.progress_bar.maximum()} of {self.progress_bar.maximum()}")
        self.progress_bar.setValue(self.progress_bar.maximum())
        self.statusBar().showMessage("Scan complete." + (" (demo fixtures)" if report.demo else ""))
        self.log.append(f"Overall {report.overall.value}: {report.bottleneck}")

    def _fill_status(self, report: ScanReport) -> None:
        lines = [
            f"Host: {report.hostname}",
            f"Finished: {report.finished_at}",
            f"Download: {report.speed.download_mbps} Mbps",
            f"Upload: {report.speed.upload_mbps} Mbps",
            f"Idle latency: {report.speed.idle_latency_ms} ms",
            f"Bufferbloat: {report.speed.bufferbloat_grade}",
            "",
        ]
        for check in report.checks:
            if check.status in {Status.FAIL, Status.WARN}:
                lines.append(f"[{check.status.value.upper()}] {check.title}: {check.summary}")
        if len(lines) == 7:
            lines.append("No warnings. Connection looks healthy.")
        self.status_text.setPlainText("\n".join(lines))

    def _fill_section(self, section: str, report: ScanReport) -> None:
        view: QTextEdit = getattr(self, f"section_{section}")
        lines = []
        for check in report.checks:
            if check.section != section:
                continue
            lines.append(f"[{check.status.value.upper()}] {check.title}")
            lines.append(f"  {check.summary}")
            if check.detail:
                lines.append(f"  {check.detail}")
            if check.advice:
                lines.append(f"  Advice: {check.advice}")
            lines.append("")
        view.setPlainText("\n".join(lines) or "No results.")

    def _fill_speed(self, report: ScanReport) -> None:
        if report.speed.download_mbps is not None:
            self.down_gauge.set_value(report.speed.download_mbps)
        if report.speed.upload_mbps is not None:
            self.up_gauge.set_value(report.speed.upload_mbps)
        if report.speed.idle_latency_ms is not None:
            self.lat_gauge.set_value(report.speed.idle_latency_ms)
        pct = ""
        if report.speed.download_mbps and report.plan_down_mbps:
            pct = f" ({100 * report.speed.download_mbps / report.plan_down_mbps:.0f}% of plan)"
        link = f"  ·  Link {report.speed.link_mbps:.0f} Mbps" if report.speed.link_mbps else ""
        providers = []
        if report.speed.ookla_down_mbps is not None:
            providers.append(
                f"Ookla {report.speed.ookla_down_mbps:.0f}/{report.speed.ookla_up_mbps or 0:.0f}"
                + (f" ({report.speed.ookla_server})" if report.speed.ookla_server else "")
            )
        if report.speed.cloudflare_down_mbps is not None:
            providers.append(
                f"Cloudflare {report.speed.cloudflare_down_mbps:.0f}/{report.speed.cloudflare_up_mbps or 0:.0f}"
            )
        if report.speed.ndt7_down_mbps is not None:
            providers.append(f"ndt7 {report.speed.ndt7_down_mbps:.0f}/{report.speed.ndt7_up_mbps or 0:.0f}")
        provider_txt = ("  ·  " + "  ·  ".join(providers)) if providers else ""
        primary = "Ookla" if report.speed.ookla_down_mbps is not None else "fallback"
        self.speed_label.setText(
            f"{primary} download {report.speed.download_mbps} Mbps{pct}  ·  upload {report.speed.upload_mbps} Mbps"
            f"{link}{provider_txt}"
        )
        self.bloat_label.setText(
            f"Bufferbloat grade: {report.speed.bufferbloat_grade}   "
            f"idle {report.speed.idle_latency_ms} ms / down {report.speed.download_latency_ms} ms / "
            f"up {report.speed.upload_latency_ms} ms"
        )

    def _fill_fixes(self, report: ScanReport) -> None:
        self.fix_list.clear()
        seen = set()
        recommended = []
        for check in report.checks:
            if check.fix_id and check.fix_id in FIXES and check.status in {Status.WARN, Status.FAIL}:
                if check.fix_id in seen:
                    continue
                seen.add(check.fix_id)
                recommended.append(check)
        recommended.sort(key=lambda c: 0 if c.fix_id == "disable_eee" else 1)
        for check in recommended:
            fix = FIXES[check.fix_id]
            prefix = "RECOMMENDED: " if check.fix_id == "disable_eee" else ""
            item = QListWidgetItem(f"{prefix}{fix.title}  —  {check.summary}  (Undo available after apply)")
            item.setData(Qt.ItemDataRole.UserRole, fix.id)
            self.fix_list.addItem(item)
        if self.fix_list.count() == 0:
            self.fix_list.addItem("No automatic fixes recommended. Hardware advice is on the LINK tab.")

    def _selected_fix_id(self) -> str | None:
        item = self.fix_list.currentItem()
        if not item:
            return None
        return item.data(Qt.ItemDataRole.UserRole)

    def _confirm_fix(self, fix_id: str) -> bool:
        fix = FIXES[fix_id]
        admin = " This needs Administrator approval." if fix.needs_admin else ""
        text = f"{fix.title}\n\nThis will change:\n{fix.preview}\n\nUndo: {fix.undo_hint}{admin}\n\nProceed?"
        return QMessageBox.question(self, "Confirm fix", text) == QMessageBox.StandardButton.Yes

    def _adapter_name(self) -> str:
        if self.report:
            for check in self.report.checks:
                if check.id == "adapter" and ":" in check.summary:
                    return check.summary.split(":", 1)[0]
        return "Ethernet"

    def _fix_selected(self) -> None:
        fix_id = self._selected_fix_id()
        if not fix_id:
            QMessageBox.information(self, "Fixes", "Select a recommended fix first.")
            return
        self._run_fix(fix_id)

    def _fix_all(self) -> None:
        ids = []
        for i in range(self.fix_list.count()):
            fix_id = self.fix_list.item(i).data(Qt.ItemDataRole.UserRole)
            if fix_id and FIXES[fix_id].recommended:
                ids.append(fix_id)
        if not ids:
            QMessageBox.information(self, "Fixes", "No recommended fixes.")
            return
        preview = "\n".join(f"- {FIXES[i].preview}" for i in ids)
        if QMessageBox.question(self, "Fix all recommended", preview + "\n\nApply all?") != QMessageBox.StandardButton.Yes:
            return
        for fix_id in ids:
            self._run_fix(fix_id, already_confirmed=True)

    def _run_fix(self, fix_id: str, already_confirmed: bool = False) -> None:
        if not already_confirmed and not self._confirm_fix(fix_id):
            return
        try:
            result = apply_fix(fix_id, adapter=self._adapter_name(), dry_run=self.demo)
            self.log.append(result)
            QMessageBox.information(self, "Fix", result)
            self.start_scan()
        except Exception as exc:
            QMessageBox.warning(self, "Fix failed", str(exc))

    def _undo(self) -> None:
        try:
            result = undo_last()
            QMessageBox.information(self, "Undo", result)
            self.log.append(result)
        except Exception as exc:
            QMessageBox.warning(self, "Undo failed", str(exc))

    def _save_report(self) -> None:
        if not self.report:
            QMessageBox.information(self, "Report", "Run a scan first.")
            return
        html, text = save_report(self.report)
        QMessageBox.information(self, "Report saved", f"{html}\n{text}")

    def _refresh_history(self) -> None:
        history = load_history()
        values = [float(row["download_mbps"]) for row in history if row.get("download_mbps") is not None]
        self.history_chart.set_history(values, self.settings.plan_down_mbps)

    def _open_router(self) -> None:
        gateway = "10.0.0.1"
        if self.report:
            gateway = self.report.raw.get("gateway") or gateway
        webbrowser.open(f"http://{gateway}/")

    def _start_update_check(self) -> None:
        self.update_worker = UpdateWorker()
        self.update_worker.finished_ok.connect(self._on_update_info)
        self.update_worker.start()

    def _manual_refresh(self) -> None:
        self.sounds.play("click")
        self._start_update_check()
        if self.report:
            self.start_scan()

    def _on_update_info(self, info: dict) -> None:
        if not info.get("ok"):
            from ..crashlog import write_log

            error = str(info.get("error") or "unknown error")
            page = str(info.get("release_page") or "https://github.com/Odinobasi/pipboy-net-diagnostics/releases/latest")
            write_log("Update check failed: " + error)
            self.update_label.setText(
                "Update check failed. Download the latest release manually: "
                f'<a href="{page}">{page}</a><br>{error}'
            )
            self.statusBar().showMessage("Update check failed. See the status area for the download link.")
            return
        self.update_label.setText("")
        if info.get("update") and info.get("url"):
            if QMessageBox.question(
                self,
                "Update available",
                f"Version {info.get('tag')} is available (you have {info.get('current')}). Download and relaunch?",
            ) == QMessageBox.StandardButton.Yes:
                apply_update_and_relaunch(info["url"])
        else:
            self.statusBar().showMessage(f"ShelterLink {info.get('current')} is current.")

    def event(self, event) -> bool:  # noqa: N802
        handled = super().event(event)
        if event.type() == QEvent.Type.WinIdChange:
            apply_themed_titlebar(self)
        return handled

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        apply_themed_titlebar(self)
        self.overlay.setGeometry(self.rect())
        self.overlay.raise_()
