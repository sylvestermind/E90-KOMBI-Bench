"""
Page 1: Main Dashboard.

Exact layout & controls requested from user's visual inspection (`Front panel dashboard/`):
- Master Ignition & Keepalive (0x130: IGN 0/1/2/3, Suppress Warns, Sync Clock, Full Test)
- Row 1 — Lighting & Signals: Left Blink, Right Blink, Hazards (native 0xF0 ~500ms blink+click),
          Signals OFF, Low Beam, High Beam, Front Fog, Rear Fog, Backlight (bl 1/0)
- Row 2 — Safety & Braking: Handbrake (!), ABS, DSC, DTC, Airbag / MRS, Seatbelt, Steering (EPS)
- Row 3 — Engine & Core Faults: Check Engine (MIL), Emissions, Low Fuel, Service Lift, Cold / Ice, All OFF / Clear
- Row 4 — Live Sliders: RPM, Speed (mph), Fuel (%), MPG (uL/s)
"""

from __future__ import annotations

from datetime import datetime
from typing import Dict, Set

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from widgets_cluster import SectionCard, make_big_tile


class _DashboardSlider(QWidget):
    def __init__(self, label: str, unit: str, vmin: int, vmax: int, default: int, on_apply, on_preview=None, parent=None):
        super().__init__(parent)
        self.on_apply = on_apply
        self.on_preview = on_preview
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 2, 0, 2)
        lay.setSpacing(10)

        lbl = QLabel(label)
        lbl.setMinimumWidth(165)
        lbl.setStyleSheet("font-weight:700; color:#E8F0FA;")

        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(vmin, vmax)
        self.slider.setValue(default)

        self.spin = QSpinBox()
        self.spin.setRange(vmin, vmax)
        self.spin.setValue(default)
        self.spin.setSuffix(f" {unit}")
        self.spin.setMinimumWidth(110)

        btn_zero = QPushButton("Reset")
        btn_zero.setObjectName("SmallPill")
        btn_zero.clicked.connect(lambda: self.set_and_emit(default))

        lay.addWidget(lbl)
        lay.addWidget(self.slider, 1)
        lay.addWidget(self.spin)
        lay.addWidget(btn_zero)

        self._deb = QTimer(self)
        self._deb.setSingleShot(True)
        self._deb.timeout.connect(lambda: self.on_apply(self.spin.value()))

        self.slider.valueChanged.connect(self._on_sl)
        self.spin.valueChanged.connect(self._on_sp)

    def _on_sl(self, v: int) -> None:
        self.spin.blockSignals(True)
        self.spin.setValue(v)
        self.spin.blockSignals(False)
        if self.on_preview is not None:
            self.on_preview(v)
        self._deb.start(25)

    def _on_sp(self, v: int) -> None:
        self.slider.blockSignals(True)
        self.slider.setValue(v)
        self.slider.blockSignals(False)
        self._deb.stop()
        self.on_apply(v)

    def set_and_emit(self, v: int) -> None:
        self._deb.stop()
        self.slider.blockSignals(True)
        self.spin.blockSignals(True)
        self.slider.setValue(v)
        self.spin.setValue(v)
        self.slider.blockSignals(False)
        self.spin.blockSignals(False)
        self.on_apply(v)


class PageTestDeck(QWidget):
    all_outputs_reset = Signal()
    txmode_sync_requested = Signal(int)

    def __init__(self, worker, preview, parent=None):
        super().__init__(parent)
        self.worker = worker
        self.preview = preview
        self._active_cc: Set[int] = set()
        self._cc_toggles: Dict[int, QPushButton] = {}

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

        # 0. Top Hero Automated Test & Ignition Card (0x130)
        hero = SectionCard(
            "MASTER IGNITION (0x130 KEEPALIVE) & AUTOMATED BENCH DEMO",
            "Keep IGN ON / ENGINE RUN active so gauges, blinkers & warning icons respond immediately",
        )
        hrow = QHBoxLayout()
        self.btn_test_all = QPushButton("RUN TEST EVERYTHING (CAN SEQUENCE)")
        self.btn_test_all.setObjectName("ActionHero")
        self.btn_test_all.setMinimumHeight(46)
        self.btn_test_all.clicked.connect(self.start_test_everything)

        self.btn_stop_seq = QPushButton("STOP SEQUENCE")
        self.btn_stop_seq.setObjectName("ActionDanger")
        self.btn_stop_seq.setMinimumHeight(46)
        self.btn_stop_seq.clicked.connect(self.worker.stop_sequence)

        self.btn_all_off_top = QPushButton("ALL OFF / CLEAR")
        self.btn_all_off_top.setObjectName("ActionAmber")
        self.btn_all_off_top.setMinimumHeight(46)
        self.btn_all_off_top.clicked.connect(self.reset_all_outputs)

        hrow.addWidget(self.btn_test_all, 3)
        hrow.addWidget(self.btn_stop_seq, 1)
        hrow.addWidget(self.btn_all_off_top, 2)
        hero.body.addLayout(hrow)

        seq_row = QHBoxLayout()
        self.seq_bar = QProgressBar()
        self.seq_bar.setRange(0, 100)
        self.seq_bar.setValue(0)
        self.seq_bar.setFixedHeight(14)
        self.seq_lbl = QLabel("Idle — Ready")
        self.seq_lbl.setObjectName("MutedLabel")
        seq_row.addWidget(self.seq_bar, 2)
        seq_row.addWidget(self.seq_lbl, 3)
        hero.body.addLayout(seq_row)

        ign_grid = QGridLayout()
        ign_grid.setSpacing(8)
        self.ign_btns: Dict[int, QPushButton] = {}
        ign_defs = [
            (0, "IGN 0 — KEY OFF", "0x130 b0=0x00 (Dark Off)", "red"),
            (1, "IGN 1 — ACCESSORY", "0x130 b0=0x41 (Clock/Temp LCD)", "amber"),
            (2, "IGN 2 — TERMINAL 15 ON", "0x130 b0=0x55 (Pre-Start Awake)", "blue"),
            (3, "IGN 3 — ENGINE RUNNING", "0x130 b0=0x45 (RPM, MPG + Full Bus)", "green"),
        ]
        for col, (val, title, sub, acc) in enumerate(ign_defs):
            b = make_big_tile(title, sub, acc, checkable=True, min_h=56)
            b.clicked.connect(lambda _c, v=val: self._set_ign(v))
            self.ign_btns[val] = b
            ign_grid.addWidget(b, 0, col)
        self.ign_btns[0].setChecked(True)

        self.btn_suppress = make_big_tile("SUPPRESS STARTUP WARNS", "suppress 1/0 (281, 73, 299, 21, 50)", "green", checkable=True, min_h=50)
        self.btn_suppress.setChecked(True)
        self.btn_suppress.toggled.connect(lambda on: self.worker.send_cli(f"suppress {1 if on else 0}"))
        ign_grid.addWidget(self.btn_suppress, 1, 0, 1, 2)

        btn_sync_rtc = make_big_tile("SYNC CLUSTER CLOCK NOW", "0x39E -> PC Local Date + Time", "blue", checkable=False, min_h=50)
        btn_sync_rtc.clicked.connect(self._sync_time_now)
        ign_grid.addWidget(btn_sync_rtc, 1, 2, 1, 2)
        hero.body.addLayout(ign_grid)
        lay.addWidget(hero)

        # ROW 1 — Lighting & Signals
        r1_card = SectionCard("1. LIGHTING & SIGNALS", "Real ~500 ms BMW blinker flash+click (0x1F6 b1=0xF0) & exterior lights (0x21A)")
        r1_grid = QGridLayout()
        r1_grid.setSpacing(8)
        self.ind_btns: Dict[str, QPushButton] = {}
        for col, (k, t, s, acc) in enumerate([
            ("left", "LEFT BLINK", "0x1F6 91 F0 (Real Blink+Click)", "green"),
            ("right", "RIGHT BLINK", "0x1F6 A1 F0 (Real Blink+Click)", "green"),
            ("hazard", "HAZARDS", "0x1F6 B1 F0 (Both Blink+Click)", "amber"),
            ("off", "SIGNALS OFF", "0x1F6 80 F0", "blue"),
        ]):
            b = make_big_tile(t, s, acc, checkable=True, min_h=56)
            b.clicked.connect(lambda _c, key=k: self._set_ind(key))
            self.ind_btns[k] = b
            r1_grid.addWidget(b, 0, col)
        self.ind_btns["off"].setChecked(True)

        self.btn_low = make_big_tile("LOW BEAM", "0x21A b0=0x01 (+Sidelights)", "green")
        self.btn_high = make_big_tile("HIGH BEAM", "0x21A b0=0x02 (Blue Icon)", "blue")
        self.btn_ffog = make_big_tile("FRONT FOG", "0x21A b0=0x20 (Green Icon)", "green")
        self.btn_rfog = make_big_tile("REAR FOG", "0x21A b0=0x40 (Amber Icon)", "amber")
        self.btn_bl = make_big_tile("BACKLIGHT", "bl 1/0 -> 0x21A b0=0x04", "amber")
        self.btn_bl.setChecked(False)

        self.btn_low.toggled.connect(lambda on: (self.worker.send_cli(f"low {1 if on else 0}"), self._sync_lights_preview()))
        self.btn_high.toggled.connect(lambda on: (self.worker.send_cli(f"high {1 if on else 0}"), self._sync_lights_preview()))
        self.btn_ffog.toggled.connect(lambda on: (self.worker.send_cli(f"fog {1 if on else 0}"), self._sync_lights_preview()))
        self.btn_rfog.toggled.connect(lambda on: (self.worker.send_cli(f"rfog {1 if on else 0}"), self._sync_lights_preview()))
        self.btn_bl.toggled.connect(lambda on: (self.worker.send_cli(f"bl {1 if on else 0}"), self._sync_lights_preview()))

        for col, b in enumerate([self.btn_low, self.btn_high, self.btn_ffog, self.btn_rfog, self.btn_bl]):
            r1_grid.addWidget(b, 1, col)
        r1_card.body.addLayout(r1_grid)
        lay.addWidget(r1_card)

        # ROW 2 — Safety & Braking
        r2_card = SectionCard("2. SAFETY & BRAKING", "Handbrake (0x34F), ABS / DSC / DTC / Airbag / Steering (0x592) & Seatbelt (0x581)")
        r2_grid = QGridLayout()
        r2_grid.setSpacing(8)

        self.btn_hb = make_big_tile("HANDBRAKE (!)", "0x34F FE/FD (Red !)", "red")
        self.btn_hb.toggled.connect(lambda on: (self.worker.send_cli(f"hb {1 if on else 0}"), self.preview.update_tx_state(hb=on)))

        btn_abs = self._make_cc_tile(42, "ABS", "CC 42 (ABS + Brake Triad)", "amber")
        btn_dsc = self._make_cc_tile(215, "DSC", "CC 215 (Traction Triangle)", "amber")
        btn_dtc = self._make_cc_tile(357, "DTC", "CC 357 (DTC Symbol)", "amber")
        btn_abg = self._make_cc_tile(97, "AIRBAG / MRS", "CC 97 (Red Airbag + Popup)", "red")

        self.btn_seatbelt = make_big_tile("SEATBELT", "0x581 [40 4D 00 29]", "red")
        self.btn_seatbelt.toggled.connect(self._toggle_seatbelt)

        btn_eps = self._make_cc_tile(73, "STEERING (EPS)", "CC 73 (Steering + !)", "amber")

        for i, b in enumerate([self.btn_hb, btn_abs, btn_dsc, btn_dtc, btn_abg, self.btn_seatbelt, btn_eps]):
            r2_grid.addWidget(b, i // 4, i % 4)
        r2_card.body.addLayout(r2_grid)
        lay.addWidget(r2_card)

        # ROW 3 — Engine & Core Faults
        r3_card = SectionCard("3. ENGINE & CORE FAULTS", "Core engine warnings, low fuel, service lift & ice alert (0x592)")
        r3_grid = QGridLayout()
        r3_grid.setSpacing(8)

        btn_mil = self._make_cc_tile(34, "CHECK ENGINE (MIL)", "CC 34 (Engine Fault)", "amber")
        btn_emi = self._make_cc_tile(31, "EMISSIONS", "CC 31 (MIL Emissions)", "amber")
        btn_fuel = self._make_cc_tile(275, "LOW FUEL", "CC 275 (Fuel Reserve)", "amber")
        btn_svc = self._make_cc_tile(281, "SERVICE LIFT", "CC 281 (Car on Lift)", "amber")
        btn_ice = self._make_cc_tile(79, "COLD / ICE", "CC 79 (Snowflake <=3C)", "amber")
        btn_clr = make_big_tile("ALL OFF / CLEAR", "Clear all warns, blinkers + lamps", "red", checkable=False)
        btn_clr.clicked.connect(self.reset_all_outputs)

        for i, b in enumerate([btn_mil, btn_emi, btn_fuel, btn_svc, btn_ice, btn_clr]):
            r3_grid.addWidget(b, i // 3, i % 3)
        r3_card.body.addLayout(r3_grid)
        lay.addWidget(r3_card)

        # ROW 4 — Live Sliders (Synced directly to real cluster & 3D model)
        r4_card = SectionCard("4. LIVE GAUGE SLIDERS", "Direct live sliders for RPM, Speed (mph), Fuel Level (0x349) & MPG Fuel Rate (0x1D0)")
        self.sl_rpm = _DashboardSlider("RPM (0x0AA)", "RPM", 0, 7000, 0, self._apply_rpm, lambda v: self.preview.update_tx_state(rpm=v))
        self.sl_mph = _DashboardSlider("Speed (mph -> 0x1A6)", "mph", 0, 160, 0, self._apply_mph, lambda v: self.preview.update_tx_state(speed=v * 1.60934))
        self.sl_fuel = _DashboardSlider("Fuel Level (0x349)", "%", 0, 100, 0, self._apply_fuel, lambda v: self.preview.update_tx_state(fuel=v))
        self.sl_mpg = _DashboardSlider("MPG Fuel Rate (0x1D0)", "uL/s", 0, 20000, 0, self._apply_mpg, lambda v: self.preview.update_tx_state(fuelrate=v))
        for s in (self.sl_rpm, self.sl_mph, self.sl_fuel, self.sl_mpg):
            r4_card.body.addWidget(s)
        lay.addWidget(r4_card)

        self.worker.sequence_status.connect(self._on_seq_status)

    def _make_cc_tile(self, cc_id: int, title: str, sub: str, accent: str) -> QPushButton:
        b = make_big_tile(title, sub, accent, checkable=True, min_h=56)
        b.toggled.connect(lambda on, c=cc_id: self._toggle_cc(c, on))
        self._cc_toggles[cc_id] = b
        return b

    def _toggle_cc(self, cc_id: int, on: bool) -> None:
        if on:
            self._active_cc.add(cc_id)
        else:
            self._active_cc.discard(cc_id)
        self.worker.send_cli(f"cc {cc_id} {1 if on else 0}")
        self.preview.update_tx_state(cc_set=set(self._active_cc))

    def _toggle_seatbelt(self, on: bool) -> None:
        if on:
            self.worker.set_repeater("seatbelt_581", True, 0x581, [0x40, 0x4D, 0x00, 0x29, 0xFF, 0xFF, 0xFF, 0xFF], 1000)
        else:
            self.worker.set_repeater("seatbelt_581", False)
            self.worker.send_raw_can(0x581, [0x40, 0x4D, 0x00, 0x28, 0xFF, 0xFF, 0xFF, 0xFF], 0)
        self.preview.update_tx_state(seatbelt=on, banner=f"SEATBELT {'UNBUCKLED (0x29)' if on else 'BUCKLED (0x28)'}")

    def _sync_lights_preview(self) -> None:
        self.preview.update_tx_state(
            low=self.btn_low.isChecked(),
            high=self.btn_high.isChecked(),
            ffog=self.btn_ffog.isChecked(),
            rfog=self.btn_rfog.isChecked(),
            backlight=self.btn_bl.isChecked() or self.btn_low.isChecked() or self.btn_high.isChecked(),
        )

    def _set_ign(self, v: int) -> None:
        for k, b in self.ign_btns.items():
            b.blockSignals(True)
            b.setChecked(k == v)
            b.blockSignals(False)
        self.worker.send_cli(f"ign {v}")
        self.preview.update_tx_state(ign=v, banner=f"IGNITION -> {('OFF','ACC','ON','RUN')[v]}")

    def _set_ind(self, key: str) -> None:
        for k, b in self.ind_btns.items():
            b.blockSignals(True)
            b.setChecked(k == key)
            b.blockSignals(False)
        self.worker.send_cli(f"ind {key}")
        self.preview.update_tx_state(ind=key, banner=f"INDICATORS -> {key.upper()} (0x1F6 b1=0xF0)")

    def _sync_time_now(self) -> None:
        now = datetime.now()
        self.worker.send_cli(f"time {now.hour} {now.minute} {now.second}")
        self.worker.send_cli(f"date {now.day} {now.month} {now.year}")
        self.preview.update_tx_state(banner=f"RTC SYNC -> {now.strftime('%H:%M:%S %d.%m.%Y')}")

    def _apply_rpm(self, rpm: int) -> None:
        self.worker.send_cli(f"rpm {rpm}")
        self.preview.update_tx_state(rpm=rpm)

    def _apply_mph(self, mph: int) -> None:
        kmh = int(round(mph * 1.60934))
        self.worker.send_cli(f"speed {kmh}")
        self.preview.update_tx_state(speed=mph * 1.60934)

    def _apply_fuel(self, pct: int) -> None:
        self.worker.send_cli(f"fuel {pct}")
        self.preview.update_tx_state(fuel=pct)

    def _apply_mpg(self, uls: int) -> None:
        if uls > 0:
            # E90 KOMBI MPG = Flow / Speed with Engine Running: ensure IGN 3 & Speed > 0 so real needle deflects
            if not self.ign_btns[3].isChecked():
                self._set_ign(3)
            if self.sl_rpm.spin.value() == 0:
                self.sl_rpm.set_and_emit(1800)
            if self.sl_mph.spin.value() < 5:
                self.sl_mph.set_and_emit(40)
        self.worker.send_cli(f"fuelrate {uls}")
        self.preview.update_tx_state(fuelrate=uls)

    def reset_ui_only(self, ign_level: int = 0) -> None:
        """Reset all dashboard buttons & sliders back to 0% / OFF without transmitting."""
        self._active_cc.clear()
        for b in list(self._cc_toggles.values()) + [
            self.btn_low, self.btn_high, self.btn_ffog, self.btn_rfog, self.btn_bl, self.btn_hb, self.btn_seatbelt
        ]:
            b.blockSignals(True)
            b.setChecked(False)
            b.blockSignals(False)
        for k, b in self.ind_btns.items():
            b.blockSignals(True)
            b.setChecked(k == "off")
            b.blockSignals(False)
        for k, b in self.ign_btns.items():
            b.blockSignals(True)
            b.setChecked(k == ign_level)
            b.blockSignals(False)
        for sl in (self.sl_rpm, self.sl_mph, self.sl_fuel, self.sl_mpg):
            sl._deb.stop()
            sl.slider.blockSignals(True)
            sl.spin.blockSignals(True)
            sl.slider.setValue(0)
            sl.spin.setValue(0)
            sl.slider.blockSignals(False)
            sl.spin.blockSignals(False)
        self.seq_bar.setValue(0)
        self.seq_lbl.setText("Idle — Ready (All outputs 0% / OFF)")

    def sync_initial_sliders(self) -> None:
        self.reset_ui_only(ign_level=2)
        self.worker.send_cli("mode 2")
        self.worker.send_cli("txmode 2")
        self.worker.send_cli("suppress 1")
        self.worker.send_cli("cruisealt 1")
        self.worker.send_cli("kwpfuel 1")
        for c in ("ind off", "low 0", "high 0", "fog 0", "rfog 0", "bl 0", "hb 0", "rpm 0", "speed 0", "fuel 0", "fuelrate 0", "cruise 0"):
            self.worker.send_cli(c)
        self.worker.send_cli("ign 2")
        self.preview.update_tx_state(
            ign=2, backlight=False, rpm=0, speed=0.0, fuel=0, fuelrate=0,
            low=False, high=False, ffog=False, rfog=False, hb=False, seatbelt=False,
            ind="off", cc_set=set(), banner="CONNECTED — All buttons OFF & gauges at 0%",
        )

    def reset_all_outputs(self) -> None:
        self.worker.clear_repeaters()
        self.reset_ui_only(ign_level=2 if self.worker.is_connected() else 0)
        self.worker.send_cli("txmode 2")
        self.txmode_sync_requested.emit(2)
        self.worker.send_cli("alloff")
        for c in ("ind off", "low 0", "high 0", "fog 0", "rfog 0", "bl 0", "hb 0", "rpm 0", "speed 0", "fuel 0", "fuelrate 0", "cruise 0"):
            self.worker.send_cli(c)
        self.all_outputs_reset.emit()
        self.preview.update_tx_state(
            rpm=0, speed=0, fuel=0, fuelrate=0, low=False, high=False, ffog=False, rfog=False,
            hb=False, seatbelt=False, backlight=False, ind="off", cc_set=set(),
            banner="ALL OUTPUTS CLEARED (0% / OFF)",
        )

    def start_test_everything(self) -> None:
        now = datetime.now()
        steps = [
            ("1/8 Wake + IGN RUN + Backlight + Clock Sync", 1200, [
                "mode 2", "txmode 2", "ign 3", "suppress 1", "kwpfuel 1", "bl 1",
                f"time {now.hour} {now.minute} {now.second}", f"date {now.day} {now.month} {now.year}",
            ]),
            ("2/8 Left Blinker (0x1F6 91 F0)", 2200, ["ind left"]),
            ("3/8 Right Blinker (0x1F6 A1 F0)", 2200, ["ind right"]),
            ("4/8 Hazard Flashers (0x1F6 B1 F0)", 2200, ["ind hazard"]),
            ("5/8 Exterior Lamps: Low + High + Front/Rear Fog + Handbrake", 1800, ["ind off", "low 1", "high 1", "fog 1", "rfog 1", "hb 1"]),
            ("6/8 Gauges Sweep (3200 RPM | 70 mph | 100% Fuel | 8000 uL/s MPG)", 2600, ["rpm 3200", "speed 113", "fuel 100", "fuelrate 8000"]),
            ("7/8 Brief Safety Alerts (CC 34 MIL + CC 79 Cold)", 1800, ["cc 34 1", "cc 79 1"]),
            ("8/8 Clean Restore Ready State", 600, ["alloff", "high 0", "fog 0", "rfog 0", "hb 0", "low 0", "bl 0", "rpm 0", "speed 0", "fuel 0", "fuelrate 0", "ign 2"]),
        ]
        self.worker.start_sequence(steps)

    def _on_seq_status(self, running: bool, pct: int, lbl: str) -> None:
        self.seq_bar.setValue(pct)
        self.seq_lbl.setText(lbl)
        self.preview.update_tx_state(banner=f"SEQ: {lbl}")
        if lbl.startswith("2/8"):
            self.preview.update_tx_state(ind="left", ign=3, backlight=True)
        elif lbl.startswith("3/8"):
            self.preview.update_tx_state(ind="right")
        elif lbl.startswith("4/8"):
            self.preview.update_tx_state(ind="hazard")
        elif lbl.startswith("5/8"):
            self.preview.update_tx_state(ind="off", low=True, high=True, ffog=True, rfog=True, hb=True)
        elif lbl.startswith("6/8"):
            self.preview.update_tx_state(rpm=3200, speed=113, fuel=100, fuelrate=8000)
        elif lbl.startswith("7/8"):
            self.preview.update_tx_state(cc_set={34, 79})
        elif lbl.startswith("8/8") or (not running and pct in (0, 100)):
            self.preview.update_tx_state(rpm=0, speed=0, fuel=0, fuelrate=0, ign=2, high=False, ffog=False, rfog=False, hb=False, low=False, backlight=False, ind="off", cc_set=set())
