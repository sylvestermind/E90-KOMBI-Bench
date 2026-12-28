#!/usr/bin/env python3
"""
One-Click Installer for BeamNG.drive Universal Telemetry Mod & SimHub Profile.

1. Builds/copies `simhub/beamng/simhubextras.zip` into the active BeamNG.drive `mods/` folder
   (supports ICE, Diesel, Hybrid, EVs, Air-cooled cars, Trucks, and custom mod vehicles).
2. Enables BeamNG OutGauge UDP (127.0.0.1:4444) and SimHubExtras UDP (127.0.0.1:9999) in settings.
3. Enables `CustomSerialPlugin` in SimHub if SimHub is installed and NOT currently running.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import zipfile
from pathlib import Path
from typing import List


def get_beamng_user_dirs() -> List[Path]:
    local = Path(os.environ.get("LOCALAPPDATA", ""))
    home = Path.home()
    candidates = [
        local / "BeamNG" / "BeamNG.drive" / "current",
        local / "BeamNG.drive" / "current",
        home / "Documents" / "BeamNG.drive",
    ]
    found: List[Path] = []
    for p in candidates:
        if p.exists() and p not in found:
            found.append(p)
    bng_root = local / "BeamNG.drive"
    if bng_root.exists():
        for sub in sorted(bng_root.iterdir(), reverse=True):
            if sub.is_dir() and (sub / "settings").exists() and sub not in found:
                found.append(sub)
    return found


def build_simhubextras_zip(repo_root: Path) -> Path:
    lua = repo_root / "simhub" / "beamng" / "lua" / "vehicle" / "protocols" / "simhubextras.lua"
    zp = repo_root / "simhub" / "beamng" / "simhubextras.zip"
    if lua.exists():
        zp.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(zp, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.write(lua, "lua/vehicle/protocols/simhubextras.lua")
    return zp


def install_beamng_mod_and_settings(repo_root: Path) -> None:
    zp = build_simhubextras_zip(repo_root)
    if not zp.exists():
        print(f"[WARN] Missing {zp}")
        return
    dirs = get_beamng_user_dirs()
    if not dirs:
        print(f"[INFO] BeamNG user folder not detected automatically. Copy {zp} into <BeamNG User Folder>\\mods\\simhubextras.zip")
        return

    lua_src = repo_root / "simhub" / "beamng" / "lua" / "vehicle" / "protocols" / "simhubextras.lua"
    for d in dirs:
        mods_dir = d / "mods"
        mods_dir.mkdir(parents=True, exist_ok=True)
        dst = mods_dir / "simhubextras.zip"
        shutil.copy2(zp, dst)
        print(f"[OK] Installed universal BeamNG mod -> {dst}")
        if lua_src.exists():
            vfs_dst = d / "lua" / "vehicle" / "protocols" / "simhubextras.lua"
            vfs_dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(lua_src, vfs_dst)
            print(f"[OK] Installed direct VFS protocol -> {vfs_dst}")

        for rel in ("settings/cloud/settings.json", "settings/settings.json"):
            sp = d / rel
            if sp.exists():
                try:
                    data = json.loads(sp.read_text(encoding="utf-8"))
                    data["protocols_outgauge_enabled"] = True
                    data["protocols_outgauge_address"] = "127.0.0.1"
                    data["protocols_outgauge_port"] = 4444
                    data["protocols_outgauge_maxUpdateRate"] = 60
                    data["protocols_others_enabled"] = True
                    data["protocols_simhubextras_enabled"] = True
                    data["protocols_simhubextras_address"] = "127.0.0.1"
                    data["protocols_simhubextras_port"] = 9999
                    data["protocols_simhubextras_maxUpdateRate"] = 60
                    sp.write_text(json.dumps(data, indent=2), encoding="utf-8")
                    print(f"[OK] Enabled OutGauge (:4444) + Custom Protocols + SimHubExtras (:9999) in {sp}")
                except Exception as exc:
                    print(f"[WARN] Could not update {sp}: {exc}")


def enable_simhub_custom_serial() -> None:
    simhub_act = Path(r"C:\Program Files (x86)\SimHub\PluginsData\PluginsActivation.json")
    if not simhub_act.exists():
        print("[INFO] SimHub PluginsActivation.json not found — skipping SimHub plugin enable.")
        return

    # Check if SimHub is running before modifying PluginsActivation.json
    try:
        out = subprocess.check_output(["tasklist", "/FI", "IMAGENAME eq SimHubWPF.exe"], text=True, stderr=subprocess.DEVNULL)
        if "SimHubWPF.exe" in out:
            print("[WARN] SimHubWPF.exe is running — close SimHub first or enable 'Custom serial devices' under SimHub Settings -> Plugins.")
            return
    except Exception:
        pass

    try:
        plugins = json.loads(simhub_act.read_text(encoding="utf-8"))
        changed = False
        for item in plugins:
            if item.get("ClassName") == "SimHub.Plugins.OutputPlugins.SerialComm.CustomSerialPlugin":
                if not item.get("IsEnabled"):
                    item["IsEnabled"] = True
                    changed = True
        if changed:
            simhub_act.write_text(json.dumps(plugins, indent=2), encoding="utf-8")
            print(f"[OK] Enabled CustomSerialPlugin in {simhub_act}")
        else:
            print(f"[OK] CustomSerialPlugin already enabled in {simhub_act}")
    except Exception as exc:
        print(f"[WARN] Could not edit {simhub_act}: {exc}")


if __name__ == "__main__":
    root = Path(__file__).resolve().parent.parent
    install_beamng_mod_and_settings(root)
    enable_simhub_custom_serial()
