"""Entry point for ShelterLink."""

from __future__ import annotations

import argparse
import sys

from .crashlog import guard_main, write_log
from .elevate import ensure_admin
from .hosts_guard import install_runtime_guard
from .fixes.executor import apply_fix


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="ShelterLink personal network diagnostics")
    parser.add_argument("--demo", action="store_true", help="Use recorded fixtures instead of live Windows data")
    parser.add_argument("--apply-fix", dest="apply_fix", default="", help=argparse.SUPPRESS)
    parser.add_argument("--adapter", default="Ethernet", help=argparse.SUPPRESS)
    parser.add_argument("--wifi", default="Wi-Fi", help=argparse.SUPPRESS)
    parser.add_argument("--scan-cli", action="store_true", help="Run a scan on the console and exit")
    parser.add_argument("--no-elevate", action="store_true", help=argparse.SUPPRESS)
    return parser.parse_args(argv)


@guard_main
def main(argv: list[str] | None = None) -> int:
    install_runtime_guard()
    args = parse_args(argv)
    if args.no_elevate:
        import os

        os.environ["SHELTERLINK_NO_ELEVATE"] = "1"
    if not args.demo and not args.scan_cli and not args.apply_fix:
        if not ensure_admin(sys.argv[1:] if argv is None else argv):
            write_log("Exiting so the elevated process can start, or because UAC was cancelled")
            return 0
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

    from .ui.chrome import apply_app_identity, install_titlebar_theme, set_windows_app_id
    from .ui.main_window import MainWindow
    from .ui.theme import STYLESHEET, app_font, load_fonts

    set_windows_app_id()
    app = QApplication(sys.argv)
    family = load_fonts()
    app.setFont(app_font(family, 16))
    app.setStyleSheet(STYLESHEET)
    apply_app_identity(app)
    install_titlebar_theme(app)
    window = MainWindow(demo=args.demo)
    window.show()
    write_log("Main window shown")
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
