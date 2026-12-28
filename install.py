#!/usr/bin/env python3
"""
BMW E90/E91 KOMBI Studio & Firmware — Automated Dependency Installer

Installs all required Python packages (PySide6, PyOpenGL, pyserial, numpy,
Pillow, opencv-python, python-can, cantools, reportlab, matplotlib, PyInstaller),
verifies every module import, checks Arduino CLI / AVR core / mcp_can library,
detects attached USB serial ports, and can optionally compile/flash the
idle-safe Arduino firmware or launch BMW_E90_KOMBI_Launcher.exe.

Usage:
    python install.py            # Install all Python & Arduino dependencies cleanly
    python install.py --check    # Verify environment without modifying packages
    python install.py --flash    # Also compile & upload Arduino firmware to detected port
    python install.py --launch   # Launch BMW_E90_KOMBI_Launcher.exe after install
"""

from __future__ import annotations

import argparse
import importlib
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import List, Tuple

ROOT = Path(__file__).resolve().parent
REQ_FILE = ROOT / "requirements.txt"
FW_DIR = ROOT / "firmware" / "E90_Cluster_KS0411_MCP2515"
LAUNCHER_EXE = ROOT / "BMW_E90_KOMBI_Launcher.exe"
LAUNCHER_PY = ROOT / "src" / "launcher.py"

REQUIRED_IMPORTS: List[Tuple[str, str]] = [
    ("PySide6.QtWidgets", "PySide6"),
    ("OpenGL.GL", "PyOpenGL"),
    ("numpy", "numpy"),
    ("serial", "pyserial"),
    ("PIL.Image", "Pillow"),
    ("cv2", "opencv-python"),
    ("can", "python-can"),
    ("cantools", "cantools"),
    ("reportlab", "reportlab"),
    ("matplotlib", "matplotlib"),
    ("PyInstaller", "pyinstaller"),
    ("sqlite3", "stdlib sqlite3"),
]

OPTIONAL_PIP_PACKAGES: List[str] = [
    "PyOpenGL-accelerate>=3.1.7",
]


def _run(cmd: List[str], check: bool = True) -> subprocess.CompletedProcess:
    print(f"  > {' '.join(cmd)}")
    return subprocess.run(cmd, check=check)


def _check_python_version() -> None:
    if sys.version_info < (3, 9):
        raise SystemExit(
            f"[ERR] Python 3.9+ required (found {sys.version.split()[0]}). "
            "Install Python 3.11+ from python.org and re-run install.py."
        )
    print(f"[OK] Python {sys.version.split()[0]} ({sys.executable})")


def install_python_packages() -> None:
    print("\n[1/4] Upgrading pip & installing required Python libraries...")
    _run([sys.executable, "-m", "pip", "install", "--upgrade", "pip", "setuptools", "wheel"], check=False)
    if not REQ_FILE.exists():
        raise SystemExit(f"[ERR] Missing {REQ_FILE}")
    _run([sys.executable, "-m", "pip", "install", "-r", str(REQ_FILE)], check=True)

    for opt in OPTIONAL_PIP_PACKAGES:
        print(f"  [opt] Trying optional package: {opt}")
        res = _run([sys.executable, "-m", "pip", "install", opt], check=False)
        if res.returncode != 0:
            print(f"  [INFO] Optional {opt} skipped cleanly (PyOpenGL pure-Python mode works fine).")


def verify_imports() -> bool:
    print("\n[2/4] Verifying all Python library imports...")
    all_ok = True
    for mod, pkg in REQUIRED_IMPORTS:
        try:
            importlib.import_module(mod)
            print(f"  [OK] {pkg:<16} ({mod})")
        except Exception as exc:
            print(f"  [FAIL] {pkg:<16} ({mod}) -> {exc}")
            all_ok = False
    return all_ok


def check_arduino_toolchain(flash: bool = False) -> None:
    print("\n[3/4] Checking Arduino CLI toolchain (for UNO + KS0411 MCP2515 firmware)...")
    cli = shutil.which("arduino-cli")
    if not cli:
        print("  [WARN] arduino-cli not found on PATH.")
        if sys.platform.startswith("win") and shutil.which("winget"):
            print("         Install automatically with:  winget install ArduinoSA.CLI")
        else:
            print("         Download arduino-cli or Arduino IDE 2.x from https://arduino.github.io/arduino-cli/")
        print("         Required library: 'mcp_can' by Cory J. Fowler (v1.5.1)")
        return

    print(f"  [OK] Found arduino-cli: {cli}")
    try:
        cores = subprocess.check_output([cli, "core", "list"], text=True, stderr=subprocess.STDOUT)
    except Exception:
        cores = ""
    if "arduino:avr" not in cores:
        print("  [SETUP] Installing arduino:avr core...")
        _run([cli, "core", "update-index"], check=False)
        _run([cli, "core", "install", "arduino:avr"], check=False)
    else:
        print("  [OK] arduino:avr core installed.")

    try:
        libs = subprocess.check_output([cli, "lib", "list"], text=True, stderr=subprocess.STDOUT)
    except Exception:
        libs = ""
    if "mcp_can" not in libs.lower():
        print("  [SETUP] Installing mcp_can library (Cory J. Fowler)...")
        _run([cli, "lib", "install", "mcp_can"], check=False)
    else:
        print("  [OK] mcp_can library installed.")

    if flash and FW_DIR.exists():
        port = detect_arduino_port()
        print(f"  [BUILD] Compiling {FW_DIR.name}...")
        _run([cli, "compile", "--fqbn", "arduino:avr:uno", str(FW_DIR)], check=True)
        if port:
            print(f"  [UPLOAD] Flashing Arduino Uno on {port}...")
            _run([cli, "upload", "-p", port, "--fqbn", "arduino:avr:uno", str(FW_DIR)], check=True)
        else:
            print("  [WARN] No Arduino USB serial port detected; connect board and run:")
            print(f"         arduino-cli upload -p <COM_PORT> --fqbn arduino:avr:uno \"{FW_DIR}\"")


def detect_arduino_port() -> str:
    try:
        import serial.tools.list_ports as lp
        ports = list(lp.comports())
        for p in ports:
            desc = (p.description or "").lower()
            if any(k in desc for k in ("arduino", "usb serial", "ch340", "cp210", "ftdi")):
                return p.device
        return ports[0].device if ports else ""
    except Exception:
        return ""


def check_runtime_files() -> None:
    print("\n[4/4] Checking Studio Launcher & Workspace files...")
    db_file = ROOT / "database" / "bmw_e90_kombi.db"
    cfg_file = ROOT / "config" / "app_config.json"
    cal_file = ROOT / "calibration" / "calibrated_constants.json"
    html_file = ROOT / "reference_tables" / "BMW_E90_KOMBI_OpenSource_Reference.html"
    simhub_file = ROOT / "simhub" / "E90_KOMBI_SimHub_v2.shsds"
    bng_mod = ROOT / "simhub" / "beamng" / "simhubextras.zip"
    print(f"  Launcher EXE : {'FOUND' if LAUNCHER_EXE.exists() else 'MISSING'} ({LAUNCHER_EXE.name})")
    print(f"  Studio App   : {'FOUND' if (ROOT / 'app' / 'BMW_E90_KOMBI_Studio.exe').exists() else 'Source fallback'}")
    print(f"  Config JSON  : {'FOUND' if cfg_file.exists() else 'MISSING'}")
    print(f"  Calibration  : {'FOUND' if cal_file.exists() else 'MISSING'}")
    print(f"  OpenRef HTML : {'FOUND' if html_file.exists() else 'MISSING'}")
    print(f"  SQLite DB    : {'FOUND' if db_file.exists() else 'MISSING'}")
    print(f"  SimHub Prof  : {'FOUND' if simhub_file.exists() else 'MISSING'}")
    print(f"  BeamNG Mod   : {'FOUND' if bng_mod.exists() else 'MISSING'}")

    try:
        import serial.tools.list_ports as lp
        ports = list(lp.comports())
        if ports:
            print("  Serial Ports :", ", ".join(f"{p.device} ({p.description})" for p in ports))
        else:
            print("  Serial Ports : None detected right now")
    except Exception:
        pass


def main() -> int:
    ap = argparse.ArgumentParser(description="BMW E90 KOMBI Studio Auto-Installer")
    ap.add_argument("--check", action="store_true", help="Only verify imports, Arduino toolchain, and files (no pip install)")
    ap.add_argument("--flash", action="store_true", help="Also compile and upload Arduino firmware to detected port")
    ap.add_argument("--simhub", action="store_true", help="Also install BeamNG universal mod, enable OutGauge UDP, and enable SimHub CustomSerial")
    ap.add_argument("--launch", action="store_true", help="Start BMW_E90_KOMBI_Launcher.exe after install")
    args = ap.parse_args()

    print("===============================================================")
    print(" BMW E90/E91 KOMBI Diagnostic Studio — Auto-Installer")
    print("===============================================================")
    _check_python_version()

    if not args.check:
        install_python_packages()

    ok = verify_imports()
    check_arduino_toolchain(flash=args.flash)
    if args.simhub:
        inst_script = ROOT / "tools" / "install_simhub_beamng.py"
        if inst_script.exists():
            print("\n[SIMHUB/BEAMNG] Configuring BeamNG mod, UDP OutGauge, and SimHub...")
            _run([sys.executable, str(inst_script)], check=False)
    check_runtime_files()

    if not ok:
        print("\n[ERROR] Some Python libraries failed to import. Re-run: python install.py")
        return 1

    print("\n[READY] All dependencies verified cleanly.")
    if args.launch:
        if LAUNCHER_EXE.exists():
            print(f"Launching {LAUNCHER_EXE.name}...")
            subprocess.Popen([str(LAUNCHER_EXE)], cwd=str(ROOT))
        elif LAUNCHER_PY.exists():
            print("Launching src/launcher.py...")
            subprocess.Popen([sys.executable, str(LAUNCHER_PY)], cwd=str(ROOT))
    else:
        print("Next step: Double-click BMW_E90_KOMBI_Launcher.exe (or run: python src/launcher.py)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
