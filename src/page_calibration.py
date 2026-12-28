"""
Page 8: Open-Source Gauge Calibration Suite.

Lets any user calibrate each physical BMW E90 KOMBI gauge individually:
- Fuel Tank Gauge (5-point 0%/25%/50%/75%/100% KWP 0x30 0x22 + CAN 0x349 LUT)
- Tachometer (RPM scale % + live RPM presets)
- Speedometer (Speed scale % + wheel pulse cal + live 0x1B4 echo readout)
- Instantaneous MPG / Econometer (fuel-flow scale % + live driving presets)

Automatically saves calibrated constants to:
- config/gauge_calibration.json
- calibration/calibrated_constants.json, .csv, and .h (for external tools/AI)
- Arduino ATmega328P EEPROM via `cal_save` so settings survive power cycles.
"""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path
from typing import Any, Dict, List

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QDoubleSpinBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from widgets_cluster import SectionCard


DEFAULT_CAL: Dict[str, Any] = {
    "schema_version": 2,
    "cluster_profile": "bmw_e90_rhd_lci_sw89_45_80",
    "rpm_scale_permille": 1000,
    "speed_scale_permille": 1000,
    "speed_pulse_cal": 44,
    "mpg_scale_permille": 1000,
    "fuel_kwp_pts": [0, 680, 1359, 2038, 2718],
    "fuel_can_pts": [500, 2100, 3530, 5420, 9800],
    "notes": "Calibrated BMW E90 KOMBI constants (v2: 5-bar 0/1/4/1/2/3/4/1 fuel dial + 62.5L 0x349 curve); used automatically by firmware EEPROM, Studio, and SimHub.",
}

_CAL_RE = re.compile(
    r"\[CAL\]\s+rpm=(\d+)\s+spd=(\d+)\s+spdpulse=(\d+)\s+mpg=(\d+)\s+"
    r"fkwp=([\d,]+)\s+fcan=([\d,]+)"
)


class _FuelAnchorRow(QWidget):
    def __init__(self, pct: int, mark: str, kwp_val: int, can_val: int, on_live_test, on_edited, parent=None):
        super().__init__(parent)
        self.pct = pct
        self.on_live_test = on_live_test
        self.on_edited = on_edited

        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 2, 0, 2)
        lay.setSpacing(8)

        lbl = QLabel(f"{pct:3d}% ({mark})")
        lbl.setMinimumWidth(96)
        lbl.setStyleSheet("font-weight:700; color:#E8F0FA;")

        self.sl = QSlider(Qt.Horizontal)
        self.sl.setRange(0, 3500)
        self.sl.setValue(kwp_val)

        self.kwp_spin = QSpinBox()
        self.kwp_spin.setRange(0, 3500)
        self.kwp_spin.setValue(kwp_val)
        self.kwp_spin.setPrefix("KWP ")
        self.kwp_spin.setMinimumWidth(105)

        self.can_spin = QSpinBox()
        self.can_spin.setRange(0, 12000)
        self.can_spin.setValue(can_val)
        self.can_spin.setPrefix("0x349 ")
        self.can_spin.setMinimumWidth(115)

        btn_test = QPushButton("Test Needle")
        btn_test.setObjectName("ActionPrimary")
        btn_test.clicked.connect(lambda: self.on_live_test(self.pct, self.kwp_spin.value()))

        lay.addWidget(lbl)
        lay.addWidget(self.sl, 1)
        lay.addWidget(self.kwp_spin)
        lay.addWidget(self.can_spin)
        lay.addWidget(btn_test)

        self._deb = QTimer(self)
        self._deb.setSingleShot(True)
        self._deb.timeout.connect(self._fire_live)

        self.sl.valueChanged.connect(self._on_sl)
        self.kwp_spin.valueChanged.connect(self._on_sp)
        self.can_spin.valueChanged.connect(lambda _v: self.on_edited(False))

    def _on_sl(self, v: int) -> None:
        self.kwp_spin.blockSignals(True)
        self.kwp_spin.setValue(v)
        self.kwp_spin.blockSignals(False)
        self._deb.start(35)

    def _on_sp(self, v: int) -> None:
        self.sl.blockSignals(True)
        self.sl.setValue(v)
        self.sl.blockSignals(False)
        self._deb.start(35)

    def _fire_live(self) -> None:
        self.on_edited(True)
        self.on_live_test(self.pct, self.kwp_spin.value())

    def set_values(self, kwp_v: int, can_v: int) -> None:
        self._deb.stop()
        self.sl.blockSignals(True)
        self.kwp_spin.blockSignals(True)
        self.can_spin.blockSignals(True)
        self.sl.setValue(kwp_v)
        self.kwp_spin.setValue(kwp_v)
        self.can_spin.setValue(can_v)
        self.sl.blockSignals(False)
        self.kwp_spin.blockSignals(False)
        self.can_spin.blockSignals(False)


class PageCalibration(QWidget):
    def __init__(self, worker, paths, preview, parent=None):
        super().__init__(parent)
        self.worker = worker
        self.paths = paths
        self.preview = preview
        self.cal_file = paths.studio_root / "config" / "gauge_calibration.json"
        self.cal_dir = paths.workspace_root / "calibration"
        if (paths.studio_root / "calibration").exists():
            self.cal_dir = paths.studio_root / "calibration"

        self.cal = self._load_json()

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        outer.addWidget(scroll)

        container = QWidget()
        scroll.setWidget(container)
        lay = QVBoxLayout(container)
        lay.setContentsMargins(14, 10, 14, 18)
        lay.setSpacing(12)

        # Header & Persistence Action Bar
        hdr = SectionCard(
            "OPEN-SOURCE GAUGE CALIBRATION SUITE (EEPROM + JSON/CSV/C++ EXPORT)",
            "Adjust each gauge point live on your real cluster. Parameters auto-save locally & burn to Arduino EEPROM.",
        )
        hbar = QHBoxLayout()
        btn_save = QPushButton("SAVE CALIBRATION + BURN EEPROM")
        btn_save.setObjectName("ActionGreen")
        btn_save.clicked.connect(lambda: self.save_and_push(burn_eeprom=True))

        btn_read = QPushButton("Read From Arduino (cal_get)")
        btn_read.setObjectName("ActionPrimary")
        btn_read.clicked.connect(lambda: self.worker.send_cli("cal_get"))

        btn_reset = QPushButton("Reset Defaults (cal_reset)")
        btn_reset.setObjectName("ActionAmber")
        btn_reset.clicked.connect(self.reset_defaults)

        self.status_lbl = QLabel(f"Saved JSON: {self.cal_file}")
        self.status_lbl.setObjectName("MutedLabel")
        self.status_lbl.setWordWrap(True)

        hbar.addWidget(btn_save)
        hbar.addWidget(btn_read)
        hbar.addWidget(btn_reset)
        hbar.addStretch(1)
        hdr.body.addLayout(hbar)
        hdr.body.addWidget(self.status_lbl)
        lay.addWidget(hdr)

        # 1. Fuel Gauge 5-Point Calibration
        fcard = SectionCard(
            "1. FUEL TANK LEVEL CALIBRATION (0% / 25% / 50% / 75% / 100%)",
            "Click 'Test Needle' or drag KWP raw steps (0..3500) until physical needle hits 0, 1/4, 1/2, 3/4, 1 exactly.",
        )
        marks = [(0, "0 Empty"), (25, "1/4"), (50, "1/2"), (75, "3/4"), (100, "1 Full")]
        self.fuel_rows: List[_FuelAnchorRow] = []
        fk = self.cal["fuel_kwp_pts"]
        fc = self.cal["fuel_can_pts"]
        for i, (pct, mk) in enumerate(marks):
            row = _FuelAnchorRow(pct, mk, int(fk[i]), int(fc[i]), self._test_fuel_pt, self._on_fuel_edited)
            self.fuel_rows.append(row)
            fcard.body.addWidget(row)

        frow_btns = QHBoxLayout()
        btn_f_rel = QPushButton("Release KWP Stepper (CAN-Only)")
        btn_f_rel.setObjectName("SmallPill")
        btn_f_rel.clicked.connect(lambda: self.worker.send_cli("cal_step 22 -1"))
        frow_btns.addWidget(btn_f_rel)
        frow_btns.addStretch(1)
        fcard.body.addLayout(frow_btns)
        lay.addWidget(fcard)

        # 2. Speedometer Calibration
        scard = SectionCard(
            "2. SPEEDOMETER CALIBRATION (0x1A6 + 0x1A0 vs 0x1B4 Echo)",
            "Fine-tune scale (%) & wheel-pulse offset until physical needle & [0x1B4] echo match your target mph/kmh.",
        )
        sgrid = QGridLayout()
        self.spd_scale = QDoubleSpinBox()
        self.spd_scale.setRange(70.0, 130.0)
        self.spd_scale.setDecimals(1)
        self.spd_scale.setSingleStep(0.5)
        self.spd_scale.setSuffix(" %")
        self.spd_scale.setValue(self.cal["speed_scale_permille"] / 10.0)
        self.spd_scale.valueChanged.connect(self._on_scalar_changed)

        self.spd_pulse = QSpinBox()
        self.spd_pulse.setRange(0, 150)
        self.spd_pulse.setValue(int(self.cal["speed_pulse_cal"]))
        self.spd_pulse.valueChanged.connect(self._on_scalar_changed)

        self.spd_echo_lbl = QLabel("Cluster 0x1B4 Echo: - mph")
        self.spd_echo_lbl.setStyleSheet("font-weight:700; color:#55C2FF;")

        sgrid.addWidget(QLabel("Speed Scale Factor:"), 0, 0)
        sgrid.addWidget(self.spd_scale, 0, 1)
        sgrid.addWidget(QLabel("Pulse Offset (SPEED_CAL):"), 0, 2)
        sgrid.addWidget(self.spd_pulse, 0, 3)
        sgrid.addWidget(self.spd_echo_lbl, 0, 4)

        spills = QHBoxLayout()
        spills.addWidget(QLabel("Quick Speed Test:"))
        for mph in (0, 30, 50, 70, 100, 140):
            b = QPushButton(f"{mph} mph")
            b.setObjectName("SmallPill")
            b.clicked.connect(lambda _c, m=mph: self._test_speed_mph(m))
            spills.addWidget(b)
        spills.addStretch(1)
        scard.body.addLayout(sgrid)
        scard.body.addLayout(spills)
        lay.addWidget(scard)

        # 3. Tachometer Calibration
        rcard = SectionCard(
            "3. TACHOMETER CALIBRATION (0x0AA)",
            "Fine-tune RPM scale (%) so physical needle matches 0..7000 RPM.",
        )
        rgrid = QHBoxLayout()
        self.rpm_scale = QDoubleSpinBox()
        self.rpm_scale.setRange(70.0, 130.0)
        self.rpm_scale.setDecimals(1)
        self.rpm_scale.setSingleStep(0.5)
        self.rpm_scale.setSuffix(" %")
        self.rpm_scale.setValue(self.cal["rpm_scale_permille"] / 10.0)
        self.rpm_scale.valueChanged.connect(self._on_scalar_changed)

        rgrid.addWidget(QLabel("RPM Scale Factor:"))
        rgrid.addWidget(self.rpm_scale)
        for rpm in (0, 1000, 3000, 5000, 7000):
            b = QPushButton(f"{rpm} RPM")
            b.setObjectName("SmallPill")
            b.clicked.connect(lambda _c, r=rpm: self._test_rpm(r))
            rgrid.addWidget(b)
        rgrid.addStretch(1)
        rcard.body.addLayout(rgrid)
        lay.addWidget(rcard)

        # 4. MPG / Econometer Calibration
        mcard = SectionCard(
            "4. INSTANTANEOUS MPG / ECONOMETER CALIBRATION (0x1D0 + 0x12F)",
            "Adjust injection flow multiplier (%) while simulating driving (auto-sets IGN 3, 64 km/h, 1800 RPM).",
        )
        mgrid = QHBoxLayout()
        self.mpg_scale = QDoubleSpinBox()
        self.mpg_scale.setRange(50.0, 150.0)
        self.mpg_scale.setDecimals(1)
        self.mpg_scale.setSingleStep(1.0)
        self.mpg_scale.setSuffix(" %")
        self.mpg_scale.setValue(self.cal["mpg_scale_permille"] / 10.0)
        self.mpg_scale.valueChanged.connect(self._on_scalar_changed)

        mgrid.addWidget(QLabel("Fuel-Flow Scale Factor:"))
        mgrid.addWidget(self.mpg_scale)
        for lbl, uls in [("0 Coast", 0), ("800 Idle", 800), ("2500 Cruise", 2500), ("6000 Accel", 6000), ("15000 Max", 15000)]:
            b = QPushButton(lbl)
            b.setObjectName("SmallPill")
            b.clicked.connect(lambda _c, u=uls: self._test_mpg(u))
            mgrid.addWidget(b)
        mgrid.addStretch(1)
        mcard.body.addLayout(mgrid)
        lay.addWidget(mcard)
        lay.addStretch(1)

        self._autosave_timer = QTimer(self)
        self._autosave_timer.setSingleShot(True)
        self._autosave_timer.timeout.connect(lambda: self.save_and_push(burn_eeprom=False))

        self.worker.serial_line.connect(self._on_serial_line)

    def _load_json(self) -> Dict[str, Any]:
        cal = json.loads(json.dumps(DEFAULT_CAL))
        if self.cal_file.exists():
            try:
                loaded = json.loads(self.cal_file.read_text(encoding="utf-8"))
                ver = int(loaded.get("schema_version", 1))
                if ver < 2:
                    # Migrate legacy v1 (2038/5750 3/4-scale fuel) cleanly to v2 (2718/9800 5-bar full scale)
                    for k in ("rpm_scale_permille", "speed_scale_permille", "speed_pulse_cal", "mpg_scale_permille"):
                        if k in loaded:
                            cal[k] = loaded[k]
                    cal["schema_version"] = 2
                else:
                    cal.update(loaded)
            except Exception:
                pass
        return cal

    def _gather_cal(self) -> Dict[str, Any]:
        self.cal["rpm_scale_permille"] = int(round(self.rpm_scale.value() * 10.0))
        self.cal["speed_scale_permille"] = int(round(self.spd_scale.value() * 10.0))
        self.cal["speed_pulse_cal"] = int(self.spd_pulse.value())
        self.cal["mpg_scale_permille"] = int(round(self.mpg_scale.value() * 10.0))
        self.cal["fuel_kwp_pts"] = [int(r.kwp_spin.value()) for r in self.fuel_rows]
        self.cal["fuel_can_pts"] = [int(r.can_spin.value()) for r in self.fuel_rows]
        return self.cal

    def _export_open_files(self, cal: Dict[str, Any]) -> None:
        self.cal_file.parent.mkdir(parents=True, exist_ok=True)
        self.cal_file.write_text(json.dumps(cal, indent=2), encoding="utf-8")

        targets = [self.cal_dir]
        ws_cal = self.paths.workspace_root / "calibration"
        if ws_cal.resolve() != self.cal_dir.resolve() and ws_cal.exists():
            targets.append(ws_cal)

        fk = cal["fuel_kwp_pts"]
        fc = cal["fuel_can_pts"]
        hdr_h = (
            "// Auto-generated by BMW E90 KOMBI Calibration Suite\n"
            "#pragma once\n"
            f"#define CAL_RPM_SCALE_PERMILLE   {cal['rpm_scale_permille']}U\n"
            f"#define CAL_SPEED_SCALE_PERMILLE {cal['speed_scale_permille']}U\n"
            f"#define CAL_SPEED_PULSE_OFFSET   {cal['speed_pulse_cal']}U\n"
            f"#define CAL_MPG_SCALE_PERMILLE   {cal['mpg_scale_permille']}U\n"
            f"#define CAL_FUEL_KWP_PTS         {{{fk[0]}, {fk[1]}, {fk[2]}, {fk[3]}, {fk[4]}}}\n"
            f"#define CAL_FUEL_CAN_PTS         {{{fc[0]}, {fc[1]}, {fc[2]}, {fc[3]}, {fc[4]}}}\n"
        )

        for out_dir in targets:
            out_dir.mkdir(parents=True, exist_ok=True)
            (out_dir / "calibrated_constants.json").write_text(json.dumps(cal, indent=2), encoding="utf-8")
            csv_p = out_dir / "calibrated_constants.csv"
            with csv_p.open("w", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                w.writerow(["parameter", "value", "unit_or_meaning"])
                w.writerow(["rpm_scale_permille", cal["rpm_scale_permille"], "1000 = 1.000x RPM"])
                w.writerow(["speed_scale_permille", cal["speed_scale_permille"], "1000 = 1.000x Speed"])
                w.writerow(["speed_pulse_cal", cal["speed_pulse_cal"], "SPEED_CALIBRATION offset in 0x1A6"])
                w.writerow(["mpg_scale_permille", cal["mpg_scale_permille"], "1000 = 1.000x Fuel Flow"])
                for pct, k, c in zip((0, 25, 50, 75, 100), fk, fc):
                    w.writerow([f"fuel_kwp_{pct}pct", k, f"KWP 0x30 0x22 stepper steps at {pct}%"])
                    w.writerow([f"fuel_can_{pct}pct", c, f"CAN 0x349 dual-sender raw at {pct}%"])
            (out_dir / "calibrated_constants.h").write_text(hdr_h, encoding="utf-8")

    def apply_to_firmware(self, burn_eeprom: bool = False) -> None:
        cal = self._gather_cal()
        if not self.worker.is_connected():
            return
        self.worker.send_cli(f"cal_rpm {cal['rpm_scale_permille']}")
        self.worker.send_cli(f"cal_speed {cal['speed_scale_permille']} {cal['speed_pulse_cal']}")
        self.worker.send_cli(f"cal_mpg {cal['mpg_scale_permille']}")
        fk = " ".join(str(x) for x in cal["fuel_kwp_pts"])
        fc = " ".join(str(x) for x in cal["fuel_can_pts"])
        self.worker.send_cli(f"cal_fuel_kwp {fk}")
        self.worker.send_cli(f"cal_fuel_can {fc}")
        if burn_eeprom:
            self.worker.send_cli("cal_save")

    def save_and_push(self, burn_eeprom: bool = True) -> None:
        cal = self._gather_cal()
        self._export_open_files(cal)
        self.apply_to_firmware(burn_eeprom=burn_eeprom)
        msg = (
            f"Saved JSON + CSV + C++ header ({self.cal_dir.name}/)"
            + (" & burned to Arduino EEPROM" if (burn_eeprom and self.worker.is_connected()) else "")
        )
        self.status_lbl.setText(msg)

    def reset_defaults(self) -> None:
        cal = json.loads(json.dumps(DEFAULT_CAL))
        self.cal = cal
        self.rpm_scale.blockSignals(True); self.rpm_scale.setValue(cal["rpm_scale_permille"] / 10.0); self.rpm_scale.blockSignals(False)
        self.spd_scale.blockSignals(True); self.spd_scale.setValue(cal["speed_scale_permille"] / 10.0); self.spd_scale.blockSignals(False)
        self.spd_pulse.blockSignals(True); self.spd_pulse.setValue(cal["speed_pulse_cal"]); self.spd_pulse.blockSignals(False)
        self.mpg_scale.blockSignals(True); self.mpg_scale.setValue(cal["mpg_scale_permille"] / 10.0); self.mpg_scale.blockSignals(False)
        for row, k, c in zip(self.fuel_rows, cal["fuel_kwp_pts"], cal["fuel_can_pts"]):
            row.set_values(k, c)
        self._export_open_files(cal)
        if self.worker.is_connected():
            self.worker.send_cli("cal_reset")
        self.status_lbl.setText("Restored default calibrated constants + saved JSON/CSV/EEPROM.")

    def _on_fuel_edited(self, _is_kwp: bool) -> None:
        self._autosave_timer.start(250)

    def _on_scalar_changed(self, _v: Any) -> None:
        self._autosave_timer.start(250)

    def _test_fuel_pt(self, pct: int, raw: int) -> None:
        self.worker.send_cli("mode 2")
        self.worker.send_cli("txmode 2")
        self.worker.send_cli("ign 3")
        fk = " ".join(str(r.kwp_spin.value()) for r in self.fuel_rows)
        fc = " ".join(str(r.can_spin.value()) for r in self.fuel_rows)
        self.worker.send_cli(f"cal_fuel_kwp {fk}")
        self.worker.send_cli(f"cal_fuel_can {fc}")
        self.worker.send_cli("kwpfuel 1")
        self.worker.send_cli(f"fuel {pct}")
        self.preview.update_tx_state(ign=3, fuel=pct, banner=f"CAL FUEL {pct}% -> KWP 0x30 0x22 = {raw}")

    def _test_speed_mph(self, mph: int) -> None:
        self.apply_to_firmware(burn_eeprom=False)
        self.worker.send_cli("mode 2")
        self.worker.send_cli("txmode 2")
        self.worker.send_cli("ign 3")
        kmh = int(round(mph * 1.60934))
        self.worker.send_cli(f"speed {kmh}")
        self.preview.update_tx_state(ign=3, speed=kmh, banner=f"CAL SPEED -> {mph} mph ({kmh} km/h)")

    def _test_rpm(self, rpm: int) -> None:
        self.apply_to_firmware(burn_eeprom=False)
        self.worker.send_cli("mode 2")
        self.worker.send_cli("txmode 2")
        self.worker.send_cli("ign 3")
        self.worker.send_cli(f"rpm {rpm}")
        self.preview.update_tx_state(ign=3, rpm=rpm, banner=f"CAL RPM -> {rpm}")

    def _test_mpg(self, uls: int) -> None:
        self.apply_to_firmware(burn_eeprom=False)
        self.worker.send_cli("mode 2")
        self.worker.send_cli("txmode 2")
        self.worker.send_cli("ign 3")
        self.worker.send_cli("rpm 1800")
        self.worker.send_cli("speed 64")
        self.worker.send_cli(f"fuelrate {uls}")
        self.preview.update_tx_state(ign=3, rpm=1800, speed=64, fuelrate=uls, banner=f"CAL MPG -> {uls} uL/s @ 64 km/h")

    def update_live_stats(self, stats: Dict[str, Any]) -> None:
        echo = stats.get("speed_echo_mph")
        if echo is not None:
            self.spd_echo_lbl.setText(f"Cluster 0x1B4 Echo: {echo:.1f} mph")

    def _on_serial_line(self, line: str) -> None:
        m = _CAL_RE.search(line)
        if not m:
            return
        rpm_p, spd_p, spd_off, mpg_p = int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4))
        fk = [int(x) for x in m.group(5).split(",")]
        fc = [int(x) for x in m.group(6).split(",")]
        self.rpm_scale.blockSignals(True); self.rpm_scale.setValue(rpm_p / 10.0); self.rpm_scale.blockSignals(False)
        self.spd_scale.blockSignals(True); self.spd_scale.setValue(spd_p / 10.0); self.spd_scale.blockSignals(False)
        self.spd_pulse.blockSignals(True); self.spd_pulse.setValue(spd_off); self.spd_pulse.blockSignals(False)
        self.mpg_scale.blockSignals(True); self.mpg_scale.setValue(mpg_p / 10.0); self.mpg_scale.blockSignals(False)
        if len(fk) == 5 and len(fc) == 5:
            for row, kv, cv in zip(self.fuel_rows, fk, fc):
                row.set_values(kv, cv)
        self._export_open_files(self._gather_cal())
        self.status_lbl.setText("Synced calibration from Arduino EEPROM & updated JSON/CSV/H.")
