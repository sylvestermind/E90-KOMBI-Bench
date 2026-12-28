"""
Page 9: SimHub & BeamNG.drive Live Telemetry Bridge.

Feeds real-time vehicle telemetry directly to BOTH:
  1. Real BMW E90 KOMBI hardware via high-speed `$S;...` Arduino CAN frames
  2. Real-time 1:1 3D OpenGL Virtual Cluster (`Kombi3DHeroPanel`)

Includes one-click BeamNG.drive universal mod (`simhubextras.zip`) & OutGauge
configuration helpers plus SimHub Custom Serial profile exporter (`.shsds`).
"""

from __future__ import annotations

import json
import os
import shutil
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from can_worker import CanSerialWorker
from data_loader import StudioPaths
from game_telemetry import GameTelemetryState, GameTelemetryWorker
from widgets_cluster import Kombi3DHeroPanel, SectionCard


def find_beamng_user_dirs() -> list[Path]:
    local = Path(os.environ.get("LOCALAPPDATA", ""))
    home = Path.home()
    candidates = [
        local / "BeamNG" / "BeamNG.drive" / "current",
        local / "BeamNG.drive" / "current",
        home / "Documents" / "BeamNG.drive",
    ]
    out: list[Path] = []
    for p in candidates:
        if p.exists() and p not in out:
            out.append(p)
    # Also scan versioned subfolders like %LOCALAPPDATA%\BeamNG.drive\0.38
    bng_root = local / "BeamNG.drive"
    if bng_root.exists():
        for sub in sorted(bng_root.iterdir(), reverse=True):
            if sub.is_dir() and (sub / "settings").exists() and sub not in out:
                out.append(sub)
    return out


class PageSimHubBeamNG(QWidget):
    def __init__(
        self,
        worker: CanSerialWorker,
        preview: Kombi3DHeroPanel,
        paths: StudioPaths,
        parent=None,
    ):
        super().__init__(parent)
        self.worker = worker
        self.preview = preview
        self.paths = paths
        self._bridge_active = False
        self._last_active_sent = False
        self._last_clk_ts = 0.0
        self._hb_bit = 0

        self.telem = GameTelemetryWorker(self)
        self.telem.telemetry_updated.connect(self._on_telemetry)
        self.telem.status_changed.connect(self._on_status_msg)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        inner = QWidget()
        scroll.setWidget(inner)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)

        lay = QVBoxLayout(inner)
        lay.setContentsMargins(6, 6, 6, 12)
        lay.setSpacing(10)

        # ------------------------------------------------------------------
        # 1. Live Game Telemetry Bridge
        # ------------------------------------------------------------------
        card_live = SectionCard(
            "SIMHUB & BEAMNG.DRIVE LIVE BRIDGE (REAL CLUSTER + 3D SIMULATOR)",
            "Stream live vehicle telemetry from BeamNG.drive (OutGauge :4444 + SimHubExtras :9999) or SimHub (:8888) across ANY vehicle (Gas, Diesel, EV, Mods).",
        )
        c_row = QHBoxLayout()
        c_row.addWidget(QLabel("Source:"))
        self.src_cb = QComboBox()
        self.src_cb.addItem("BeamNG Direct (SimHubExtras :9999 + OutGauge :4444)", "beamng_udp")
        self.src_cb.addItem("SimHub Live Web API (http://127.0.0.1:8888 — All Games)", "simhub_api")
        self.src_cb.addItem("Built-In Driving Simulation (Bench Test)", "demo")
        self.src_cb.setMinimumWidth(330)
        c_row.addWidget(self.src_cb, 1)

        self.btn_toggle = QPushButton("START LIVE BRIDGE")
        self.btn_toggle.setObjectName("ActionHero")
        self.btn_toggle.setCheckable(True)
        self.btn_toggle.clicked.connect(self._on_toggle_bridge)
        c_row.addWidget(self.btn_toggle)
        card_live.body.addLayout(c_row)

        opts = QHBoxLayout()
        self.chk_scale_rpm = QCheckBox("Auto-Scale >7400 RPM Cars (F1 / EV / Supercars)")
        self.chk_scale_rpm.setChecked(True)
        self.chk_kwp_fuel = QCheckBox("Fast KWP Fuel Sync (0x30 0x22)")
        self.chk_kwp_fuel.setChecked(True)
        self.chk_warns = QCheckBox("Game Check-Control Popups (ABS/DSC/MIL/Doors/TPMS)")
        self.chk_warns.setChecked(True)
        self.chk_clock = QCheckBox("Sync PC Clock (0x39E)")
        self.chk_clock.setChecked(True)
        for chk in (self.chk_scale_rpm, self.chk_kwp_fuel, self.chk_warns, self.chk_clock):
            chk.toggled.connect(self._push_options)
            opts.addWidget(chk)
        opts.addStretch(1)
        card_live.body.addLayout(opts)

        self.status_lbl = QLabel("Bridge Idle — Start BeamNG or SimHub, then click START LIVE BRIDGE.")
        self.status_lbl.setObjectName("MutedLabel")
        card_live.body.addWidget(self.status_lbl)

        # Live Telemetry Readout Grid
        hud = QGridLayout()
        hud.setSpacing(8)
        self._hud_labels: dict[str, QLabel] = {}
        hud_items = [
            ("game", "Game / Source"),
            ("vehicle", "Active Vehicle"),
            ("speed", "Speed"),
            ("rpm", "Engine / Motor"),
            ("gear", "Gear"),
            ("fuel", "Fuel / Battery"),
            ("temps", "Coolant / Oil"),
            ("rate", "Fuel Rate (MPG)"),
            ("lamps", "Lights & Signals"),
            ("warns", "Active CC / Flags"),
        ]
        for idx, (key, title) in enumerate(hud_items):
            r, c = divmod(idx, 2)
            box = QLabel(f"<b>{title}:</b> -")
            box.setStyleSheet(
                "background:#12171F; border:1px solid #242E3D; border-radius:6px; padding:7px 10px; color:#DCE6F2;"
            )
            box.setWordWrap(True)
            hud.addWidget(box, r, c)
            self._hud_labels[key] = box
        card_live.body.addLayout(hud)
        lay.addWidget(card_live)

        # ------------------------------------------------------------------
        # 2. One-Click SimHub & BeamNG Integration Setup
        # ------------------------------------------------------------------
        card_setup = SectionCard(
            "ONE-CLICK BEAMNG & SIMHUB SETUP",
            "Installs the universal EV/ICE/Mod BeamNG protocol (`simhubextras.zip`), enables BeamNG OutGauge UDP (`127.0.0.1:4444` & `:9999`), and provides the SimHub `v2` profile.",
        )
        btn_row = QHBoxLayout()
        btn_bng = QPushButton("Install Universal BeamNG Mod (simhubextras.zip)")
        btn_bng.setObjectName("ActionPrimary")
        btn_bng.clicked.connect(self._install_beamng_mod)

        btn_og = QPushButton("Enable BeamNG OutGauge UDP (:4444 + :9999)")
        btn_og.setObjectName("ActionAmber")
        btn_og.clicked.connect(self._enable_beamng_udp)

        btn_sh = QPushButton("Open / Check SimHub Profile (.shsds)")
        btn_sh.setObjectName("SmallPill")
        btn_sh.clicked.connect(self._check_simhub_profile)

        btn_row.addWidget(btn_bng)
        btn_row.addWidget(btn_og)
        btn_row.addWidget(btn_sh)
        card_setup.body.addLayout(btn_row)

        self.setup_log = QLabel(
            "Note: SimHub and Studio share the same COM port. Use THIS tab to drive BOTH your real cluster & 3D simulator from BeamNG/SimHub, "
            "or disconnect COM here and connect inside SimHub Custom Serial Devices (`115200` baud) using `simhub/E90_KOMBI_SimHub_v2.shsds`."
        )
        self.setup_log.setWordWrap(True)
        self.setup_log.setObjectName("MutedLabel")
        card_setup.body.addWidget(self.setup_log)
        lay.addWidget(card_setup)
        lay.addStretch(1)

    def _push_options(self) -> None:
        self.telem.configure(
            mode=str(self.src_cb.currentData()),
            auto_scale_rpm=self.chk_scale_rpm.isChecked(),
            enable_warnings=self.chk_warns.isChecked(),
        )

    def _on_toggle_bridge(self, checked: bool) -> None:
        if checked:
            self._bridge_active = True
            self.btn_toggle.setText("STOP LIVE BRIDGE")
            self._push_options()
            if self.worker.is_connected():
                self.worker.send_cli("mode 2")
                self.worker.send_cli("sniff 0")
                self.worker.send_cli("txmode 2")
                self.worker.send_cli("suppress 1")
                self.worker.send_cli("oneshot 0")
            self.telem.start_stream()
        else:
            self.stop_bridge()

    def stop_bridge(self) -> None:
        was_active = self._bridge_active or self.telem.isRunning()
        self._bridge_active = False
        self.btn_toggle.blockSignals(True)
        self.btn_toggle.setChecked(False)
        self.btn_toggle.setText("START LIVE BRIDGE")
        self.btn_toggle.blockSignals(False)
        self.telem.stop_stream()
        if was_active and self.worker.is_connected():
            self.worker.send_cli("simstop")
            self.worker.send_cli("sniff 2")
        if was_active:
            self.preview.update_tx_state(
                ign=2 if self.worker.is_connected() else 0,
                rpm=0, speed=0, fuel=0, fuelrate=0,
                low=False, high=False, ffog=False, rfog=False, hb=False,
                backlight=False, ind="off", cc_set=set(), cruise_active=False,
                banner="Live Telemetry Bridge Stopped",
            )
            self.status_lbl.setText("Bridge Stopped — cluster returned to idle.")

    def _on_status_msg(self, msg: str) -> None:
        self.status_lbl.setText(msg)

    def _on_telemetry(self, st: GameTelemetryState) -> None:
        if not self._bridge_active:
            return
        if not st.active:
            if self._last_active_sent:
                self._last_active_sent = False
                if self.worker.is_connected():
                    self.worker.send_cli("simstop")
                self.preview.update_tx_state(
                    ign=0, rpm=0, speed=0, fuel=0, fuelrate=0,
                    low=False, high=False, ffog=False, rfog=False, hb=False,
                    backlight=False, ind="off", cc_set=set(), cruise_active=False,
                    banner=f"{st.game_name} Idle / Paused",
                )
            self._hud_labels["game"].setText(f"<b>Game / Source:</b> {st.source} ({st.game_name} — Idle)")
            return

        self._last_active_sent = True

        # 1. Stream compact high-speed frame (<55 B fits AVR 64 B UART FIFO cleanly)
        if self.worker.is_connected():
            self._hb_bit ^= 1
            line = st.to_firmware_line(
                kwp_fuel=self.chk_kwp_fuel.isChecked(),
                sync_clock=False,
                hb=self._hb_bit,
            )
            self.worker.send_simhub_frame(line)
            if self.chk_clock.isChecked():
                import time as _t
                now_m = _t.monotonic()
                if (now_m - self._last_clk_ts) >= 5.0:
                    self._last_clk_ts = now_m
                    dt = datetime.now()
                    self.worker.send_cli(f"$T;{dt.hour};{dt.minute};{dt.second};{dt.day};{dt.month};{dt.year}")

        # 2. Update 1:1 3D OpenGL Cluster Simulator in real time
        self.preview.update_tx_state(
            ign=st.ign_mode,
            txmode=2 if st.ign_mode > 0 else 1,
            rpm=st.rpm,
            speed=int(round(st.speed_kmh)),
            fuel=int(round(st.fuel_pct)),
            fuelrate=st.fuel_rate_ul_sec,
            low=st.low_beam,
            high=st.high_beam,
            ffog=st.front_fog,
            rfog=st.rear_fog,
            hb=st.handbrake,
            seatbelt=False,
            backlight=st.backlight,
            ind=st.indicators,
            cc_set=set(st.active_cc),
            cruise_active=st.cruise_on,
            cruise_spd=int(round(st.cruise_kmh / 1.60934)),
            banner=f"{st.game_name}: {st.vehicle_name}",
        )

        # 3. Refresh Telemetry HUD cards
        self._hud_labels["game"].setText(f"<b>Game / Source:</b> {st.source}")
        self._hud_labels["vehicle"].setText(f"<b>Active Vehicle:</b> {st.vehicle_name}")
        self._hud_labels["speed"].setText(f"<b>Speed:</b> {st.speed_kmh:.1f} km/h ({st.speed_kmh / 1.60934:.1f} mph)")
        self._hud_labels["rpm"].setText(f"<b>Engine / Motor:</b> {st.rpm} RPM (max {st.max_rpm})")
        self._hud_labels["gear"].setText(f"<b>Gear / IGN:</b> {st.gear_str} | IGN {st.ign_mode}")
        self._hud_labels["fuel"].setText(f"<b>Fuel / Battery:</b> {st.fuel_pct:.1f}%")
        self._hud_labels["temps"].setText(f"<b>Coolant / Oil:</b> {st.water_temp_c} C / {st.oil_temp_c} C")
        self._hud_labels["rate"].setText(f"<b>Fuel Rate (MPG):</b> {st.fuel_rate_ul_sec} uL/s")
        lamps = []
        if st.low_beam: lamps.append("LOW")
        if st.high_beam: lamps.append("HIGH")
        if st.front_fog: lamps.append("FOG")
        if st.rear_fog: lamps.append("RFOG")
        if st.handbrake: lamps.append("HB")
        if st.indicators != "off": lamps.append(st.indicators.upper())
        if st.cruise_on: lamps.append(f"CC={st.cruise_kmh}")
        self._hud_labels["lamps"].setText(f"<b>Lights & Signals:</b> {' | '.join(lamps) or 'OFF'}")
        cc_txt = ", ".join(str(x) for x in sorted(st.active_cc)) or "None (Clean)"
        self._hud_labels["warns"].setText(f"<b>Active CC / Flags:</b> {cc_txt}")

    def _find_simhub_zip_src(self) -> Optional[Path]:
        for base in (self.paths.studio_root, self.paths.workspace_root, self.paths.workspace_root.parent):
            zp = base / "simhub" / "beamng" / "simhubextras.zip"
            lua = base / "simhub" / "beamng" / "lua" / "vehicle" / "protocols" / "simhubextras.lua"
            if lua.exists():
                need_rebuild = (not zp.exists()) or (lua.stat().st_mtime > zp.stat().st_mtime)
                if need_rebuild:
                    zp.parent.mkdir(parents=True, exist_ok=True)
                    with zipfile.ZipFile(zp, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                        zf.write(lua, "lua/vehicle/protocols/simhubextras.lua")
                return zp
            if zp.exists():
                return zp
        return None

    def _install_beamng_mod(self) -> None:
        src_zip = self._find_simhub_zip_src()
        if src_zip is None:
            QMessageBox.warning(self, "Missing Mod File", "Could not locate simhub/beamng/simhubextras.zip or simhubextras.lua.")
            return
        dirs = find_beamng_user_dirs()
        if not dirs:
            QMessageBox.information(
                self,
                "BeamNG Folder Not Found",
                f"Copy:\n{src_zip}\ninto your BeamNG.drive `current\\mods\\` folder.",
            )
            return
        lua_src = src_zip.parent / "lua" / "vehicle" / "protocols" / "simhubextras.lua"
        installed = []
        for d in dirs:
            mods_dir = d / "mods"
            mods_dir.mkdir(parents=True, exist_ok=True)
            dst = mods_dir / "simhubextras.zip"
            shutil.copy2(src_zip, dst)
            installed.append(str(dst))
            if lua_src.exists():
                vfs_dst = d / "lua" / "vehicle" / "protocols" / "simhubextras.lua"
                vfs_dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(lua_src, vfs_dst)
                installed.append(str(vfs_dst))
        self.setup_log.setText("Installed universal BeamNG mod + direct VFS protocol: " + " ; ".join(installed))

    def _enable_beamng_udp(self) -> None:
        dirs = find_beamng_user_dirs()
        updated = []
        for d in dirs:
            for rel in ("settings/cloud/settings.json", "settings/settings.json"):
                p = d / rel
                if p.exists():
                    try:
                        data = json.loads(p.read_text(encoding="utf-8"))
                        data["protocols_outgauge_enabled"] = True
                        data["protocols_outgauge_address"] = "127.0.0.1"
                        data["protocols_outgauge_port"] = 4444
                        data["protocols_outgauge_maxUpdateRate"] = 60
                        data["protocols_others_enabled"] = True
                        data["protocols_simhubextras_enabled"] = True
                        data["protocols_simhubextras_address"] = "127.0.0.1"
                        data["protocols_simhubextras_port"] = 9999
                        data["protocols_simhubextras_maxUpdateRate"] = 60
                        p.write_text(json.dumps(data, indent=2), encoding="utf-8")
                        updated.append(str(p))
                    except Exception:
                        pass
        if updated:
            self.setup_log.setText("Enabled OutGauge (:4444) & SimHubExtras (:9999) in: " + " ; ".join(updated))
        else:
            self.setup_log.setText("No editable BeamNG settings.json found; in BeamNG open Options -> Other -> Protocols and enable OutGauge on 127.0.0.1:4444.")

    def _check_simhub_profile(self) -> None:
        for base in (self.paths.studio_root, self.paths.workspace_root, self.paths.workspace_root.parent):
            sh = base / "simhub" / "E90_KOMBI_SimHub_v2.shsds"
            if sh.exists():
                self.setup_log.setText(
                    f"SimHub profile ready at: {sh} — Open SimHub -> Custom Serial Devices -> Import Device, pick your Arduino COM port (`115200` baud), and Enable."
                )
                return
        self.setup_log.setText("E90_KOMBI_SimHub_v2.shsds not found in workspace simhub/ folder.")
