"""Entry point for ShelterLink."""

from __future__ import annotations

import argparse
import sys

from .hosts_guard import install_runtime_guard
from .fixes.executor import apply_fix


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="ShelterLink personal network diagnostics")
    parser.add_argument("--demo", action="store_true", help="Use recorded fixtures instead of live Windows data")
    parser.add_argument("--apply-fix", dest="apply_fix", default="", help=argparse.SUPPRESS)
    parser.add_argument("--adapter", default="Ethernet", help=argparse.SUPPRESS)
    parser.add_argument("--wifi", default="Wi-Fi", help=argparse.SUPPRESS)
    parser.add_argument("--scan-cli", action="store_true", help="Run a scan on the console and exit")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    install_runtime_guard()
    args = parse_args(argv)
    if args.apply_fix:
        print(apply_fix(args.apply_fix, adapter=args.adapter, wifi=args.wifi))
        return 0
    if args.scan_cli:
        from .diagnostics.runner import run_scan
        from .report import render_text
        from .settings import load_settings

        report = run_scan(load_settings(), force_demo=args.demo, run_speed=False)
        print(render_text(report))
        return 0

    from PySide6.QtWidgets import QApplication

    from .ui.main_window import MainWindow
    from .ui.theme import STYLESHEET, app_font, load_fonts

    app = QApplication(sys.argv)
    family = load_fonts()
    app.setFont(app_font(family, 16))
    app.setStyleSheet(STYLESHEET)
    window = MainWindow(demo=args.demo)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
