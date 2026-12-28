"""
Page 2: Gauges, Custom Date/Time, Cruise (0x200) & Quick Check-Control Alert.
"""

from __future__ import annotations

import math
from datetime import datetime

from PySide6.QtCore import QDate, QTime, Qt, QTimer
from PySide6.QtWidgets import (
    QDateEdit,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QTimeEdit,
    QVBoxLayout,
    QWidget,
)

from widgets_cluster import SectionCard


class _GaugeControlRow(QWidget):
    def __init__(self, title: str, unit: str, vmin: int, vmax: int, default: int, presets: list[tuple[str, int]], on_apply, parent=None):
        super().__init__(parent)
        self.on_apply = on_apply
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 6)
        lay.setSpacing(6)

        top = QHBoxLayout()
        lbl = QLabel(f"{title}")
        lbl.setStyleSheet("font-weight:700; font-size:13px; color:#F2F6FC;")
        self.spin = QSpinBox()
        self.spin.setRange(vmin, vmax)
        self.spin.setValue(default)
        self.spin.setSuffix(f" {unit}")
        self.spin.setMinimumWidth(115)

        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(vmin, vmax)
        self.slider.setValue(default)

        top.addWidget(lbl, 2)
        top.addWidget(self.slider, 5)
        top.addWidget(self.spin, 1)
        lay.addLayout(top)

        prow = QHBoxLayout()
        for plabel, pval in presets:
            b = QPushButton(plabel)
            b.setObjectName("SmallPill")
            b.clicked.connect(lambda _c, v=pval: self.set_and_emit(v))
            prow.addWidget(b)
        prow.addStretch(1)
        lay.addLayout(prow)

        self.slider.valueChanged.connect(self._on_slider)
        self.spin.valueChanged.connect(self._on_spin)

        # Debounce rapid slider drags (~25 ms) so Arduino serial buffer stays smooth while 3D keeps up
        self._deb = QTimer(self)
        self._deb.setSingleShot(True)
        self._deb.timeout.connect(lambda: self.on_apply(self.spin.value()))

    def _on_slider(self, val: int) -> None:
        self.spin.blockSignals(True)
        self.spin.setValue(val)
        self.spin.blockSignals(False)
        self._deb.start(25)

    def _on_spin(self, val: int) -> None:
        self.slider.blockSignals(True)
        self.slider.setValue(val)
        self.slider.blockSignals(False)
        self._deb.stop()
        self.on_apply(val)

    def set_and_emit(self, val: int) -> None:
        self._deb.stop()
        self.slider.blockSignals(True)
        self.spin.blockSignals(True)
        self.slider.setValue(val)
        self.spin.setValue(val)
        self.slider.blockSignals(False)
        self.spin.blockSignals(False)
        self.on_apply(val)


class PageGaugesDate(QWidget):
    def __init__(self, worker, preview, parent=None):
        super().__init__(parent)
        self.worker = worker
        self.preview = preview
        self._sweep_phase = 0.0
        self._sweep_timer = QTimer(self)
        self._sweep_timer.timeout.connect(self._tick_sweep)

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

        # 1. Primary Analog Needles Card
        gcard = SectionCard(
            "ANALOG NEEDLES & ENGINE TELEMETRY",
            "Drives all 4 physical 320i gauges (RPM, Speed, calibrated 62L Fuel + KWP 0x30 0x22, Inst. MPG). Note: 320i has no Coolant/Oil temp dial (Hidden Menu 07 only).",
        )
        self.rpm_ctl = _GaugeControlRow(
            "Tachometer (0x0AA)", "RPM", 0, 8000, 0,
            [("0", 0), ("800 Idle", 800), ("2000", 2000), ("3500", 3500), ("5000", 5000), ("6800 Redline", 6800), ("8000 Max", 8000)],
            self._apply_rpm,
        )
        self.spd_ctl = _GaugeControlRow(
            "Speedometer (0x1A6 + 0x1A0)", "km/h", 0, 280, 0,
            [("0", 0), ("30", 30), ("50", 50), ("80", 80), ("120", 120), ("180", 180), ("240", 240), ("280 Max", 280)],
            self._apply_speed,
        )
        self.fuel_ctl = _GaugeControlRow(
            "Fuel Tank Level (0x349 Calibrated + KWP 0x30 0x22)", "%", 0, 100, 0,
            [("0% Empty", 0), ("12% Reserve", 12), ("25% (1/4)", 25), ("50% (1/2)", 50), ("75% (3/4)", 75), ("100% Full", 100)],
            self._apply_fuel,
        )
        self.mpg_ctl = _GaugeControlRow(
            "Fuel Injection / Econometer MPG (0x12F+0x1D0)", "uL/s", 0, 20000, 0,
            [("0 Coast", 0), ("800 Idle", 800), ("2500 Cruise", 2500), ("6000 Accel", 6000), ("15000 WOT", 15000)],
            self._apply_mpg,
        )
        for c in (self.rpm_ctl, self.spd_ctl, self.fuel_ctl, self.mpg_ctl):
            gcard.body.addWidget(c)

        # Sweep loop + Instant KWP Fuel toggle + Dual raw fuel overrides
        ex_row = QHBoxLayout()
        self.btn_sine = QPushButton("ANIMATE SINE SWEEP (RPM + SPEED + FUEL + MPG)")
        self.btn_sine.setObjectName("ActionPrimary")
        self.btn_sine.setCheckable(True)
        self.btn_sine.toggled.connect(self._toggle_sine)
        ex_row.addWidget(self.btn_sine)

        self.btn_kwp_fuel = QPushButton("Instant Fuel (KWP 0x30 0x22)")
        self.btn_kwp_fuel.setObjectName("SmallPill")
        self.btn_kwp_fuel.setCheckable(True)
        self.btn_kwp_fuel.setChecked(True)
        self.btn_kwp_fuel.toggled.connect(lambda on: self.worker.send_cli(f"kwpfuel {1 if on else 0}"))
        ex_row.addWidget(self.btn_kwp_fuel)

        ex_row.addWidget(QLabel("Raw Fuel L/R:"))
        self.raw_l = QSpinBox(); self.raw_l.setRange(0, 65535); self.raw_l.setValue(3530)
        self.raw_r = QSpinBox(); self.raw_r.setRange(0, 65535); self.raw_r.setValue(3530)
        btn_rawf = QPushButton("Send fuelraw")
        btn_rawf.setObjectName("SmallPill")
        btn_rawf.clicked.connect(self._send_fuelraw)
        ex_row.addWidget(self.raw_l)
        ex_row.addWidget(self.raw_r)
        ex_row.addWidget(btn_rawf)
        gcard.body.addLayout(ex_row)
        lay.addWidget(gcard)

        # 2. Custom Date / Time (0x39E) & Cruise Control (0x200)
        dt_card = SectionCard(
            "CUSTOM DATE, TIME (0x39E) & CRUISE CONTROL (0x200)",
            "Sets KOMBI RTC directly and drives Pre-LCI 0x200 Cruise setpoint cleanly without CC-ID 26 faults",
        )
        dt_grid = QGridLayout()
        self.date_edit = QDateEdit(QDate.currentDate())
        self.date_edit.setDisplayFormat("dd.MM.yyyy")
        self.date_edit.setCalendarPopup(True)
        self.time_edit = QTimeEdit(QTime.currentTime())
        self.time_edit.setDisplayFormat("HH:mm:ss")

        btn_send_dt = QPushButton("APPLY CUSTOM DATE && TIME")
        btn_send_dt.setObjectName("ActionPrimary")
        btn_send_dt.clicked.connect(self._send_custom_dt)

        btn_now_dt = QPushButton("SYNC PC CLOCK NOW")
        btn_now_dt.setObjectName("ActionGreen")
        btn_now_dt.clicked.connect(self._sync_pc_dt)

        dt_grid.addWidget(QLabel("Custom Date:"), 0, 0)
        dt_grid.addWidget(self.date_edit, 0, 1)
        dt_grid.addWidget(QLabel("Custom Time:"), 0, 2)
        dt_grid.addWidget(self.time_edit, 0, 3)
        dt_grid.addWidget(btn_send_dt, 0, 4)
        dt_grid.addWidget(btn_now_dt, 0, 5)

        # Cruise row (always Pre-LCI 0x200 — no 0x193 yellow error)
        cruise_row = QHBoxLayout()
        cruise_row.addWidget(QLabel("Cruise Setpoint (0x200):"))
        self.cruise_spd = QSpinBox(); self.cruise_spd.setRange(0, 155); self.cruise_spd.setValue(50); self.cruise_spd.setSuffix(" mph")
        self.cruise_spd.valueChanged.connect(lambda _v: self._apply_cruise(True) if self.btn_cruise_on.isChecked() else None)
        self.btn_cruise_on = QPushButton("CRUISE ON (0x200)")
        self.btn_cruise_on.setObjectName("ActionGreen")
        self.btn_cruise_on.setCheckable(True)
        self.btn_cruise_on.toggled.connect(self._apply_cruise)
        cruise_note = QLabel("Always uses Pre-LCI 0x200 (zero CC-ID 26 error). Displays on LCD independently of Speedo (0x1A6).")
        cruise_note.setObjectName("MutedLabel")
        cruise_note.setWordWrap(True)
        cruise_row.addWidget(self.cruise_spd)
        cruise_row.addWidget(self.btn_cruise_on)
        cruise_row.addWidget(cruise_note, 1)

        dt_card.body.addLayout(dt_grid)
        dt_card.body.addLayout(cruise_row)
        lay.addWidget(dt_card)

        # 3. Quick CC-ID Check-Control Alert (0x592)
        txt_card = SectionCard(
            "QUICK CHECK-CONTROL ALERT (0x592)",
            "Trigger or clear any standard BMW E90 Check-Control ID directly on the center LCD",
        )
        tgrid = QGridLayout()
        self.cc_num_spin = QSpinBox(); self.cc_num_spin.setRange(1, 999); self.cc_num_spin.setValue(34)
        btn_cc_on = QPushButton("Show CC-ID ON (0x592)")
        btn_cc_on.setObjectName("ActionAmber")
        btn_cc_on.clicked.connect(lambda: (self.worker.send_cli(f"cc {self.cc_num_spin.value()} 1"), self.preview.update_tx_state(cc_set={self.cc_num_spin.value()})))
        btn_cc_off = QPushButton("Clear CC-ID OFF")
        btn_cc_off.setObjectName("SmallPill")
        btn_cc_off.clicked.connect(lambda: (self.worker.send_cli(f"cc {self.cc_num_spin.value()} 0"), self.preview.update_tx_state(cc_set=set())))

        tgrid.addWidget(QLabel("Quick CC-ID Alert (0x592):"), 0, 0)
        tgrid.addWidget(self.cc_num_spin, 0, 1)
        tgrid.addWidget(btn_cc_on, 0, 2)
        tgrid.addWidget(btn_cc_off, 0, 3)
        tgrid.setColumnStretch(4, 1)

        txt_card.body.addLayout(tgrid)
        lay.addWidget(txt_card)
        lay.addStretch(1)

    def _send_fuelraw(self) -> None:
        self.btn_kwp_fuel.blockSignals(True)
        self.btn_kwp_fuel.setChecked(False)
        self.btn_kwp_fuel.blockSignals(False)
        self.worker.send_cli(f"fuelraw {self.raw_l.value()} {self.raw_r.value()}")

    def _apply_rpm(self, v: int) -> None:
        self.worker.send_cli(f"rpm {v}")
        self.preview.update_tx_state(rpm=v)

    def _apply_speed(self, v: int) -> None:
        self.worker.send_cli(f"speed {v}")
        self.preview.update_tx_state(speed=v)

    def _apply_fuel(self, v: int) -> None:
        self.worker.send_cli(f"fuel {v}")
        self.preview.update_tx_state(fuel=v)

    def _apply_mpg(self, v: int) -> None:
        if v > 0:
            if self.spd_ctl.spin.value() < 8:
                self.spd_ctl.set_and_emit(64)
            if self.rpm_ctl.spin.value() == 0:
                self.rpm_ctl.set_and_emit(1800)
            self.worker.send_cli("ign 3")
            self.preview.update_tx_state(ign=3, fuelrate=v)
        else:
            self.preview.update_tx_state(fuelrate=0)
        self.worker.send_cli(f"fuelrate {v}")

    def _toggle_sine(self, on: bool) -> None:
        if on:
            self.worker.send_cli("ign 3")
            self._sweep_timer.start(220)
        else:
            self._sweep_timer.stop()

    def _tick_sweep(self) -> None:
        self._sweep_phase += 0.16
        s = (math.sin(self._sweep_phase) + 1.0) * 0.5
        s_fuel = (math.sin(self._sweep_phase * 0.65) + 1.0) * 0.5
        rpm = int(600 + s * 6200)
        spd = int(max(12, s * 240))
        fuel = int(round(s_fuel * 100))
        frate = int(800 + s * 11000)
        self.rpm_ctl.set_and_emit(rpm)
        self.spd_ctl.set_and_emit(spd)
        self.fuel_ctl.set_and_emit(fuel)
        self.worker.send_cli(f"fuelrate {frate}")
        self.mpg_ctl.slider.blockSignals(True)
        self.mpg_ctl.spin.blockSignals(True)
        self.mpg_ctl.slider.setValue(frate)
        self.mpg_ctl.spin.setValue(frate)
        self.mpg_ctl.slider.blockSignals(False)
        self.mpg_ctl.spin.blockSignals(False)
        self.preview.update_tx_state(ign=3, rpm=rpm, speed=spd, fuel=fuel, fuelrate=frate)

    def _send_custom_dt(self) -> None:
        d = self.date_edit.date()
        t = self.time_edit.time()
        self.worker.send_cli(f"time {t.hour()} {t.minute()} {t.second()}")
        self.worker.send_cli(f"date {d.day()} {d.month()} {d.year()}")
        self.preview.update_tx_state(banner=f"DATE SET -> {d.toString('dd.MM.yyyy')} {t.toString('HH:mm:ss')}")

    def _sync_pc_dt(self) -> None:
        now = datetime.now()
        self.date_edit.setDate(QDate(now.year, now.month, now.day))
        self.time_edit.setTime(QTime(now.hour, now.minute, now.second))
        self._send_custom_dt()

    def _apply_cruise(self, on: bool) -> None:
        mph = int(self.cruise_spd.value())
        kmh = int(round(mph * 1.60934))
        self.worker.send_cli("cruisealt 1")
        self.worker.send_cli(f"cruise {1 if on else 0} {kmh}")
        self.preview.update_tx_state(cruise_active=on, cruise_spd=mph)

    def reset_controls(self, send_to_hw: bool = True) -> None:
        self._sweep_timer.stop()
        self.btn_sine.blockSignals(True)
        self.btn_sine.setChecked(False)
        self.btn_sine.blockSignals(False)
        self.btn_cruise_on.blockSignals(True)
        self.btn_cruise_on.setChecked(False)
        self.btn_cruise_on.blockSignals(False)
        self.btn_kwp_fuel.blockSignals(True)
        self.btn_kwp_fuel.setChecked(True)
        self.btn_kwp_fuel.blockSignals(False)
        for ctl in (self.rpm_ctl, self.spd_ctl, self.fuel_ctl, self.mpg_ctl):
            if send_to_hw:
                ctl.set_and_emit(0)
            else:
                ctl._deb.stop()
                ctl.slider.blockSignals(True)
                ctl.spin.blockSignals(True)
                ctl.slider.setValue(0)
                ctl.spin.setValue(0)
                ctl.slider.blockSignals(False)
                ctl.spin.blockSignals(False)
        if send_to_hw:
            self.worker.send_cli("cruise 0")
        self.preview.update_tx_state(rpm=0, speed=0, fuel=0, fuelrate=0, cruise_active=False)

    def apply_profile(self, prof: dict) -> None:
        g = prof.get("gauges") or {}
        if "rpm_max" in g:
            rm = int(g["rpm_max"])
            self.rpm_ctl.slider.setMaximum(rm)
            self.rpm_ctl.spin.setMaximum(rm)
        if "speed_max_kmh" in g:
            sm = int(g["speed_max_kmh"])
            self.spd_ctl.slider.setMaximum(sm)
            self.spd_ctl.spin.setMaximum(sm)
