"""
Main entrypoint for BMW E90 KOMBI Studio.

Can be launched either via BMW_E90_KOMBI_Launcher.exe or directly from Python source.
"""

from __future__ import annotations

import argparse
import faulthandler
import logging
import os
import sys
import threading
from datetime import datetime
from pathlib import Path

from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
)

# Ensure local src folder is importable whether frozen or source
SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from data_loader import resolve_paths, resolve_studio_root
from main_window import KombiStudioWindow
from styles import MAIN_STYLESHEET


STARTUP_DISCLAIMER = (
    "• Work in Progress: This version is still in active development, so you may "
    "experience bugs, errors, or crashes. This is a new project — thank you for your "
    "patience with any bugs that may occur.\n\n"
    "• Biggest Known Issue (Fuel Gauge): The Fuel gauge may work, but it can still be "
    "uncalibrated and may crash the Arduino or cause CAN communication to stop responding "
    "completely — please be cautious.\n\n"
    "• Emergency Reset: If anything freezes or stops responding, unplug the Arduino USB "
    "cable and disconnect +12 V power from the E90 cluster to reset everything.\n\n"
    "• Double-Click Tip: Double-click the function button you want to test (for example, "
    "double-click the blinker button) to make sure it powers on properly.\n\n"
    "• Scope & SimHub / BeamNG: Includes E90 KOMBI bench testing plus universal "
    "BeamNG.drive + SimHub Live Bridge (Page 9). More features and cluster profiles are "
    "actively arriving — check GitHub for updates.\n\n"
    "• Open Source: This is an open-source project, so feel free to inspect and tweak "
    "the files any way you like."
)


def _show_startup_disclaimer() -> bool:
    dlg = QDialog()
    dlg.setWindowTitle("BMW E90 KOMBI Studio — Important Disclaimer")
    dlg.setFixedSize(600, 410)
    lay = QVBoxLayout(dlg)
    lay.setContentsMargins(16, 14, 16, 14)
    lay.setSpacing(10)

    box = QFrame()
    box.setStyleSheet("background-color:#1A120A; border:1px solid #FF7A00; border-radius:10px;")
    blay = QVBoxLayout(box)
    blay.setContentsMargins(12, 10, 12, 10)
    title = QLabel("IMPORTANT DISCLAIMER & KNOWN ISSUES (READ BEFORE STARTING)")
    title.setStyleSheet("color:#FFA238; font-size:13px; font-weight:800; border:none;")
    blay.addWidget(title)

    txt = QTextEdit()
    txt.setReadOnly(True)
    txt.setPlainText(STARTUP_DISCLAIMER)
    txt.setStyleSheet("background:transparent; border:none; color:#F4E6D4; font-size:12px;")
    blay.addWidget(txt)
    lay.addWidget(box, 1)

    row = QHBoxLayout()
    btn_ok = QPushButton("I UNDERSTAND — START STUDIO")
    btn_ok.setStyleSheet(
        "background-color:#1C69D4; color:#FFFFFF; border:1px solid #4BB8FF; "
        "border-radius:8px; padding:9px 16px; font-weight:800;"
    )
    btn_cancel = QPushButton("Exit")
    btn_cancel.setStyleSheet(
        "background-color:#161F2D; color:#D4E1F4; border:1px solid #2A3B52; "
        "border-radius:8px; padding:9px 14px; font-weight:600;"
    )
    btn_ok.clicked.connect(dlg.accept)
    btn_cancel.clicked.connect(dlg.reject)
    row.addWidget(btn_ok, 2)
    row.addWidget(btn_cancel, 1)
    lay.addLayout(row)
    return dlg.exec() == QDialog.DialogCode.Accepted


def main() -> int:
    ap = argparse.ArgumentParser(description="BMW E90 KOMBI Diagnostic Studio")
    ap.add_argument("--studio-root", default=None, help="Path to BMW_KOMBI_Studio root")
    ap.add_argument("--workspace-root", default=None, help="Override path to E90 workspace containing knowledge_base/ and exports/")
    ap.add_argument("--profile", default=None, help="Profile ID or filename stem to activate")
    ap.add_argument("--auto-connect", action="store_true", help="Connect default COM port on startup")
    ap.add_argument("--from-launcher", action="store_true", help="Skip duplicate disclaimer when acknowledged in Launcher")
    ap.add_argument("--smoke-test", action="store_true", help="Load external files, build window, verify without hardware and exit 0")
    args, qt_args = ap.parse_known_args()

    app = QApplication([sys.argv[0]] + qt_args)
    app.setStyle("Fusion")
    app.setStyleSheet(MAIN_STYLESHEET)

    studio_root = resolve_studio_root(args.studio_root)
    paths = resolve_paths(studio_root, workspace_override=args.workspace_root)

    # Persistent crash & diagnostic logging (captures serial/CAN errors & freezes)
    paths.logs_dir.mkdir(parents=True, exist_ok=True)
    log_files = sorted(paths.logs_dir.glob("studio_debug_*.log"))
    for old_log in log_files[:-9]:
        try:
            old_log.unlink()
        except Exception:
            pass
    log_path = paths.logs_dir / f"studio_debug_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[logging.FileHandler(log_path, encoding="utf-8")],
    )
    crash_file = open(paths.logs_dir / "studio_crash.log", "a", encoding="utf-8")
    try:
        crash_file.write(f"\n=== STUDIO START {datetime.now().isoformat()} ===\n")
        crash_file.flush()
        faulthandler.enable(file=crash_file, all_threads=True)
    except Exception:
        pass

    def _excepthook(exc_type, exc_val, exc_tb):
        logging.getLogger("kombi_studio").critical("Uncaught exception", exc_info=(exc_type, exc_val, exc_tb))
        sys.__excepthook__(exc_type, exc_val, exc_tb)

    sys.excepthook = _excepthook
    threading.excepthook = lambda a: logging.getLogger("kombi_studio").critical(
        "Thread exception in %s", a.thread, exc_info=(a.exc_type, a.exc_value, a.exc_traceback)
    )
    logging.getLogger("kombi_studio").info("Session started (smoke=%s)", args.smoke_test)

    if not args.smoke_test and not args.from_launcher:
        if not _show_startup_disclaimer():
            return 0

    win = KombiStudioWindow(paths=paths, auto_connect=args.auto_connect, profile_name=args.profile)

    if args.smoke_test:
        print(
            f"[SMOKE_OK] root={paths.studio_root} db={paths.db_path.exists()} "
            f"can_ids={len(win.dataset.can_ids)} cc_rows={len(win.dataset.check_control_rows)} "
            f"kwp={len(win.dataset.kwp_commands)} csvs={len(win.dataset.csv_files_found)}"
        )
        win.close()
        return 0

    win.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
