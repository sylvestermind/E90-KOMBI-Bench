"""
Lightweight Modular Launcher for BMW E90 KOMBI Diagnostic Studio.

The launcher stays small and ONLY verifies external files (config, profiles,
SQLite DB, CSV exports, and app/BMW_E90_KOMBI_Studio.exe) before launching
the external application with paths passed cleanly.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)


LAUNCHER_CSS = """
QWidget { background-color: #07090D; color: #F2F6FC; font-family: "Segoe UI", Arial, sans-serif; }
QFrame#Shell { background-color: #0E141E; border: 1px solid #263852; border-radius: 14px; }
QLabel#Title { font-size: 17px; font-weight: 800; letter-spacing: 0.8px; color: #FFFFFF; }
QLabel#Sub { font-size: 12px; color: #8EA1BC; }
QPushButton#LaunchBtn {
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #1C69D4, stop:1 #0095EB);
    color: #FFFFFF; border: 1px solid #4BB8FF; border-radius: 9px; padding: 10px 18px; font-weight: 800;
}
QPushButton#LaunchBtn:hover { background-color: #267AE8; }
QPushButton#SmallBtn {
    background-color: #161F2D; color: #D4E1F4; border: 1px solid #2A3B52; border-radius: 8px; padding: 8px 12px; font-weight: 600;
}
QComboBox { background-color: #090D14; border: 1px solid #25344A; border-radius: 8px; padding: 6px 10px; }
QFrame#WarnBox { background-color: #1A120A; border: 1px solid #FF7A00; border-radius: 10px; }
QLabel#WarnTitle { font-size: 13px; font-weight: 800; color: #FFA238; letter-spacing: 0.4px; }
QTextEdit#WarnText { background-color: transparent; border: none; color: #F4E6D4; font-size: 12px; }
"""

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
    "the files any way you want."
)


def _launcher_root() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    here = Path(__file__).resolve()
    return here.parent.parent if here.parent.name == "src" else here.parent


class LauncherWindow(QWidget):
    def __init__(self, root: Path, smoke_test: bool = False):
        super().__init__()
        self.root = root
        self.smoke_test = smoke_test
        self.setWindowTitle("BMW E90 KOMBI Studio — Launcher & Disclaimer")
        self.setFixedSize(640, 560)
        ico = root / "assets" / "bmw_launcher.ico"
        if ico.exists():
            self.setWindowIcon(QIcon(str(ico)))

        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 14, 14, 14)

        card = QFrame()
        card.setObjectName("Shell")
        c_lay = QVBoxLayout(card)
        c_lay.setContentsMargins(18, 16, 18, 16)
        c_lay.setSpacing(10)

        # M Accent bar
        mbar = QHBoxLayout()
        mbar.setSpacing(4)
        for col in ("#0066B1", "#1E2D5A", "#E22718"):
            s = QFrame()
            s.setFixedHeight(4)
            s.setStyleSheet(f"background:{col}; border-radius:2px;")
            mbar.addWidget(s)
        c_lay.addLayout(mbar)

        t = QLabel("BMW KOMBI DIAGNOSTIC STUDIO")
        t.setObjectName("Title")
        sub = QLabel("Modular Launcher — Loads External EXE, Profiles, SQLite DB & CSV Exports")
        sub.setObjectName("Sub")
        c_lay.addWidget(t)
        c_lay.addWidget(sub)

        # Check modular dependencies
        self.app_exe = root / "app" / "BMW_E90_KOMBI_Studio.exe"
        self.src_main = root / "src" / "main.py"
        cfg_file = root / "config" / "app_config.json"
        cfg = json.loads(cfg_file.read_text(encoding="utf-8")) if cfg_file.exists() else {}
        ws = (root / cfg.get("workspace_root", "..")).resolve()
        if not (ws / "knowledge_base").exists() and not (ws / "database").exists():
            if (root / "database" / "bmw_e90_kombi.db").exists():
                ws = root.resolve()
            elif (root.parent / "knowledge_base").exists():
                ws = root.parent.resolve()
        self.ws = ws
        db_rel = cfg.get("database_relpath", "knowledge_base/bmw_e90_kombi.db")
        db_ok = (ws / db_rel).exists() or (ws / "database" / "bmw_e90_kombi.db").exists() or (ws / "knowledge_base" / "bmw_e90_kombi.db").exists()
        exp_dir = (ws / "reference_tables") if (ws / "reference_tables").exists() else (ws / "exports")
        exp_cnt = len(list(exp_dir.glob("*.csv"))) if exp_dir.exists() else 0
        log_cnt = len(list((ws / "logs").glob("*.csv"))) if (ws / "logs").exists() else 0
        prof_files = sorted((root / "profiles").glob("*.json")) if (root / "profiles").exists() else []

        target_str = f"App EXE: {'FOUND' if self.app_exe.exists() else 'Fallback Python Source'}"
        self.preflight_lbl = QLabel(
            f"• {target_str}\n"
            f"• Workspace: {ws}\n"
            f"• Database: {'OK (bmw_e90_kombi.db)' if db_ok else 'MISSING'}  |  CSVs: {exp_cnt} exports, {log_cnt} logs\n"
            f"• Profiles Found: {len(prof_files)}"
        )
        self.preflight_lbl.setStyleSheet("background:#090D14; border:1px solid #1E2C3E; border-radius:8px; padding:10px; font-family:Consolas; font-size:11px; color:#C4D4EA;")
        c_lay.addWidget(self.preflight_lbl)

        prow = QHBoxLayout()
        prow.addWidget(QLabel("Cluster Profile:"))
        self.prof_cb = QComboBox()
        for pf in prof_files:
            self.prof_cb.addItem(pf.stem, str(pf))
        if self.prof_cb.count() == 0:
            self.prof_cb.addItem("default", "")
        self.chk_autocon = QCheckBox("Auto-Connect COM Port")
        self.chk_autocon.setChecked(False)
        prow.addWidget(self.prof_cb, 1)
        prow.addWidget(self.chk_autocon)
        c_lay.addLayout(prow)

        warn_box = QFrame()
        warn_box.setObjectName("WarnBox")
        w_lay = QVBoxLayout(warn_box)
        w_lay.setContentsMargins(12, 10, 12, 10)
        w_lay.setSpacing(6)
        wt = QLabel("IMPORTANT DISCLAIMER & KNOWN ISSUES (READ BEFORE STARTING)")
        wt.setObjectName("WarnTitle")
        w_lay.addWidget(wt)
        wtxt = QTextEdit()
        wtxt.setObjectName("WarnText")
        wtxt.setReadOnly(True)
        wtxt.setPlainText(STARTUP_DISCLAIMER)
        wtxt.setMinimumHeight(210)
        w_lay.addWidget(wtxt)
        c_lay.addWidget(warn_box, 1)

        brow = QHBoxLayout()
        self.btn_launch = QPushButton("I UNDERSTAND — LAUNCH STUDIO")
        self.btn_launch.setObjectName("LaunchBtn")
        self.btn_launch.clicked.connect(self.launch_app)

        btn_folder = QPushButton("Open Data Folder")
        btn_folder.setObjectName("SmallBtn")
        btn_folder.clicked.connect(lambda: os.startfile(str(self.ws)))

        btn_exit = QPushButton("Exit")
        btn_exit.setObjectName("SmallBtn")
        btn_exit.clicked.connect(QApplication.quit)

        brow.addWidget(self.btn_launch, 2)
        brow.addWidget(btn_folder, 1)
        brow.addWidget(btn_exit, 1)
        c_lay.addLayout(brow)

        lay.addWidget(card)

    def launch_app(self) -> None:
        extra = ["--studio-root", str(self.root), "--workspace-root", str(self.ws), "--from-launcher"]
        sel_prof = self.prof_cb.currentText()
        if sel_prof and sel_prof != "default":
            extra.extend(["--profile", sel_prof])
        if self.chk_autocon.isChecked():
            extra.append("--auto-connect")

        if self.app_exe.exists():
            subprocess.Popen([str(self.app_exe)] + extra, cwd=str(self.root))
        else:
            subprocess.Popen([sys.executable, str(self.src_main)] + extra, cwd=str(self.root))
        QApplication.quit()


def main() -> int:
    ap = argparse.ArgumentParser(description="BMW E90 KOMBI Studio Launcher")
    ap.add_argument("--smoke-test", action="store_true", help="Verify external files and exit 0")
    args, qt_args = ap.parse_known_args()

    app = QApplication([sys.argv[0]] + qt_args)
    app.setStyle("Fusion")
    app.setStyleSheet(LAUNCHER_CSS)
    root = _launcher_root()
    win = LauncherWindow(root=root, smoke_test=args.smoke_test)

    if args.smoke_test:
        print(f"[LAUNCHER_SMOKE_OK] root={root} app_exe={win.app_exe.exists()} ws={win.ws}")
        return 0

    win.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
