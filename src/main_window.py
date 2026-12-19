"""
BMW E90 KOMBI Studio — Main Diagnostic Window.
"""

from __future__ import annotations

from typing import Any, Dict, List

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from can_worker import CanSerialWorker, list_serial_ports
from data_loader import StudioPaths, load_studio_dataset, save_app_config
from page_calibration import PageCalibration
from page_captured_frames import PageCapturedFrames
from page_check_control import PageCheckControl
from page_custom_can import PageCustomCan
from page_gauges_date import PageGaugesDate
from page_live_events import PageLiveEvents
from page_notebook import PageNotebook
from page_test_deck import PageTestDeck
from widgets_cluster import Kombi3DHeroPanel


class KombiStudioWindow(QMainWindow):
    def __init__(self, paths: StudioPaths, auto_connect: bool = False, profile_name: str | None = None, parent=None):
        super().__init__(parent)
        self.paths = paths
        self.dataset = load_studio_dataset(paths)
        if profile_name:
            for p in self.dataset.profiles:
                if p.get("profile_id") == profile_name or profile_name in str(p.get("_file", "")):
                    self.dataset.active_profile = p
                    break

        self.setWindowTitle("BMW E90/E91 KOMBI Diagnostic Studio  |  SW 89.45.80")
        self.resize(1380, 900)
        self.setMinimumSize(1120, 760)
        ico = paths.studio_root / "assets" / "bmw_studio.ico"
        if ico.exists():
            self.setWindowIcon(QIcon(str(ico)))

        self.worker = CanSerialWorker(self.dataset.can_map, self)
        self.worker.start()

        root = QWidget()
        self.setCentralWidget(root)
        main_lay = QVBoxLayout(root)
        main_lay.setContentsMargins(0, 0, 0, 0)
        main_lay.setSpacing(0)

        # ------------------------------------------------------------------
        # Top Control & Master Bus Bar
        # ------------------------------------------------------------------
        top = QFrame()
        top.setObjectName("TopControlBar")
        top_outer = QVBoxLayout(top)
        top_outer.setContentsMargins(14, 8, 14, 8)
        top_outer.setSpacing(6)

        row1 = QHBoxLayout()
        t1 = QLabel("BMW KOMBI DIAGNOSTIC STUDIO")
        t1.setStyleSheet("font-size:15px; font-weight:800; color:#F2F6FC; letter-spacing:1px;")
        hw_info = self.dataset.active_profile.get("display_name", "BMW E90/E91 KOMBI")
        self.sub_lbl = QLabel(f"{hw_info}  |  DB: {len(self.dataset.can_ids)} CAN IDs, {len(self.dataset.check_control_rows)} CC-IDs")
        self.sub_lbl.setObjectName("MutedLabel")
        row1.addWidget(t1)
        row1.addSpacing(12)
        row1.addWidget(self.sub_lbl, 1)

        # Cluster profile selector (ready for future BMW clusters)
        self.profile_cb = QComboBox()
        self.profile_cb.setMaximumWidth(210)
        for idx, prof in enumerate(self.dataset.profiles):
            self.profile_cb.addItem(prof.get("profile_id", "default"), prof)
            if prof is self.dataset.active_profile:
                self.profile_cb.setCurrentIndex(idx)
        self.profile_cb.currentIndexChanged.connect(self._on_profile_changed)
        row1.addWidget(QLabel("Cluster:"))
        row1.addWidget(self.profile_cb)

        btn_reload = QPushButton("Reload DB + CSVs")
        btn_reload.setObjectName("SmallPill")
        btn_reload.clicked.connect(self._reload_all_data)
        row1.addWidget(btn_reload)
        top_outer.addLayout(row1)

        top_lay = QHBoxLayout()
        top_lay.setSpacing(10)

        # Serial COM selector
        self.port_cb = QComboBox()
        self.port_cb.setMinimumWidth(200)
        self._refresh_ports()
        btn_ref = QPushButton("Scan Ports")
        btn_ref.setObjectName("SmallPill")
        btn_ref.clicked.connect(self._refresh_ports)

        self.btn_connect = QPushButton("CONNECT")
        self.btn_connect.setObjectName("ActionPrimary")
        self.btn_connect.setCheckable(True)
        self.btn_connect.clicked.connect(self._toggle_connect)

        top_lay.addWidget(self.port_cb)
        top_lay.addWidget(btn_ref)
        top_lay.addWidget(self.btn_connect)
        top_lay.addStretch(1)

        # Master Bus TX Mode Controls (Stop All / Wake 0x130)
        self.btn_tx_stop = QPushButton("STOP ALL CAN TX")
        self.btn_tx_stop.setObjectName("ActionDanger")
        self.btn_tx_stop.setCheckable(True)
        self.btn_tx_stop.setToolTip("Silences ALL TX including 0x130 keepalive (cluster will sleep/show CAN timeout until resumed)")
        self.btn_tx_stop.clicked.connect(lambda checked: self._set_txmode(0 if checked else 2))

        self.btn_tx_wake = QPushButton("WAKE ONLY (0x130)")
        self.btn_tx_wake.setObjectName("ActionAmber")
        self.btn_tx_wake.setCheckable(True)
        self.btn_tx_wake.clicked.connect(lambda checked: self._set_txmode(1 if checked else 2))

        top_lay.addWidget(self.btn_tx_stop)
        top_lay.addWidget(self.btn_tx_wake)
        top_outer.addLayout(top_lay)

        main_lay.addWidget(top)

        # ------------------------------------------------------------------
        # Body: Left Side Navigation + Center Preview & Pages
        # ------------------------------------------------------------------
        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)

        nav = QFrame()
        nav.setObjectName("SideNav")
        nav.setFixedWidth(226)
        nav_lay = QVBoxLayout(nav)
        nav_lay.setContentsMargins(6, 12, 6, 12)
        nav_lay.setSpacing(4)

        self.nav_btns: List[QPushButton] = []
        nav_items = [
            "1. Main Dashboard",
            "2. Gauges, Date + Text",
            "3. Check-Control Grid",
            "4. Live Events Translator",
            "5. Captured Frames + DB",
            "6. Verified Notebook",
            "7. Custom CAN / P2 / D2",
            "8. Calibration Suite",
        ]
        for idx, title in enumerate(nav_items):
            b = QPushButton(title)
            b.setObjectName("NavBtn")
            b.setCheckable(True)
            b.clicked.connect(lambda _c, i=idx: self._switch_page(i))
            self.nav_btns.append(b)
            nav_lay.addWidget(b)
        self.nav_btns[0].setChecked(True)

        nav_lay.addStretch(1)

        # Toggle Virtual Cluster Hero visibility + quick TEST EVERYTHING shortcut
        self.btn_toggle_hero = QPushButton("Show / Hide Virtual Cluster")
        self.btn_toggle_hero.setObjectName("SmallPill")
        self.btn_toggle_hero.setCheckable(True)
        self.btn_toggle_hero.setChecked(True)
        self.btn_toggle_hero.toggled.connect(self._toggle_hero)
        nav_lay.addWidget(self.btn_toggle_hero)

        self.btn_nav_test_all = QPushButton("TEST EVERYTHING")
        self.btn_nav_test_all.setObjectName("ActionHero")
        self.btn_nav_test_all.clicked.connect(self._quick_test_all)
        nav_lay.addWidget(self.btn_nav_test_all)

        # Live compact telemetry pill card in sidebar
        stat_box = QFrame()
        stat_box.setObjectName("Card")
        sb_lay = QVBoxLayout(stat_box)
        sb_lay.setContentsMargins(10, 8, 10, 8)
        self.conn_badge = QLabel("OFFLINE")
        self.conn_badge.setObjectName("BadgeCrit")
        self.rx_lbl = QLabel("RX: 0 | IDs: 0\nUptime: - | Temp: -")
        self.rx_lbl.setObjectName("MutedLabel")
        sb_lay.addWidget(self.conn_badge)
        sb_lay.addWidget(self.rx_lbl)
        nav_lay.addWidget(stat_box)

        body.addWidget(nav)

        # Right area: Animated Virtual Cluster Preview + QStackedWidget
        right_col = QVBoxLayout()
        right_col.setContentsMargins(12, 10, 12, 8)
        right_col.setSpacing(8)

        self.preview = Kombi3DHeroPanel()
        right_col.addWidget(self.preview)

        self.pages = QStackedWidget()
        self.p_deck = PageTestDeck(self.worker, self.preview)
        self.p_gauges = PageGaugesDate(self.worker, self.preview)
        self.p_cc = PageCheckControl(self.worker, self.dataset, self.preview)
        self.p_events = PageLiveEvents(self.worker)
        self.p_captured = PageCapturedFrames(self.worker, self.dataset, self.paths)
        self.p_notebook = PageNotebook(self.worker, self.dataset)
        self.p_custom = PageCustomCan(self.worker)
        self.p_cal = PageCalibration(self.worker, self.paths, self.preview)
        self.p_cal._export_open_files(self.p_cal._gather_cal())

        for p in (self.p_deck, self.p_gauges, self.p_cc, self.p_events, self.p_captured, self.p_notebook, self.p_custom, self.p_cal):
            self.pages.addWidget(p)

        self.p_deck.all_outputs_reset.connect(self._on_all_reset)
        self.p_deck.txmode_sync_requested.connect(self._sync_txmode_buttons)
        self.p_captured.jump_to_custom_tx.connect(self._jump_to_custom_tx)
        self.p_gauges.apply_profile(self.dataset.active_profile)

        right_col.addWidget(self.pages, 1)
        body.addLayout(right_col, 1)
        main_lay.addLayout(body, 1)

        # Worker signals
        self.worker.connection_changed.connect(self._on_conn_changed)
        self.worker.stats_updated.connect(self._on_stats_updated)
        self.worker.serial_line.connect(self._on_serial_banner)

        if auto_connect:
            self._toggle_connect(True)

    def _refresh_ports(self) -> None:
        cur = self.port_cb.currentData() or self.dataset.config.get("default_port", "AUTO")
        self.port_cb.clear()
        ports = list_serial_ports()
        if not ports:
            self.port_cb.addItem("No USB Serial Port Detected", "")
            return
        for dev, desc in ports:
            self.port_cb.addItem(f"{dev} — {desc[:28]}", dev)
        chosen = -1
        if cur and cur != "AUTO":
            for i in range(self.port_cb.count()):
                if self.port_cb.itemData(i) == cur:
                    chosen = i
                    break
        if chosen < 0:
            for i, (dev, desc) in enumerate(ports):
                dl = desc.lower()
                if any(k in dl for k in ("usb", "arduino", "ch340", "cp210", "ftdi", "serial")):
                    chosen = i
                    break
        self.port_cb.setCurrentIndex(max(0, chosen))

    def _toggle_connect(self, want_connect: bool) -> None:
        if want_connect:
            port = self.port_cb.currentData()
            if not port:
                self._refresh_ports()
                port = self.port_cb.currentData()
            if not port:
                self._on_conn_changed(False, "No Arduino serial port found")
                return
            baud = int(self.dataset.config.get("baudrate", 115200))
            self.worker.connect_port(port, baud)
        else:
            self.worker.disconnect_port()

    def _sync_txmode_buttons(self, mode: int) -> None:
        self.btn_tx_stop.blockSignals(True)
        self.btn_tx_wake.blockSignals(True)
        self.btn_tx_stop.setChecked(mode == 0)
        self.btn_tx_wake.setChecked(mode == 1)
        self.btn_tx_stop.blockSignals(False)
        self.btn_tx_wake.blockSignals(False)

    def _set_txmode(self, mode: int) -> None:
        self._sync_txmode_buttons(mode)
        if mode == 0:
            self.worker.clear_repeaters()
            self.worker.send_cli("alloff")
            self.p_cc.clear_ui_only()
        self.worker.send_cli(f"txmode {mode}")
        lbl = {0: "TX SILENCED (txmode 0) — Cluster Off", 1: "WAKE KEEPALIVE 0x130 ONLY (txmode 1)", 2: "NORMAL BUS TX (txmode 2)"}[mode]
        self.preview.update_tx_state(txmode=mode, banner=lbl)

    def _on_profile_changed(self, _idx: int) -> None:
        prof = self.profile_cb.currentData()
        if isinstance(prof, dict):
            self.dataset.active_profile = prof
            self.p_gauges.apply_profile(prof)
            hw_info = prof.get("display_name", "BMW KOMBI")
            self.sub_lbl.setText(f"{hw_info}  |  DB: {len(self.dataset.can_ids)} CAN IDs, {len(self.dataset.check_control_rows)} CC-IDs")

    def _on_all_reset(self) -> None:
        self.p_cc.clear_ui_only()
        self.p_gauges.reset_controls(send_to_hw=False)
        self.p_custom.reset_controls()

    def _reset_all_ui_to_default(self, ign_level: int = 0, send_to_hw: bool = False) -> None:
        self.p_deck.reset_ui_only(ign_level=ign_level)
        self.p_cc.clear_ui_only()
        self.p_gauges.reset_controls(send_to_hw=send_to_hw)
        self.p_custom.reset_controls()
        self._sync_txmode_buttons(2 if ign_level >= 1 else 1)

    def _jump_to_custom_tx(self, cid_hex: str, raw_hex: str) -> None:
        self.p_custom.prefill_tx(cid_hex, raw_hex)
        self._switch_page(6)

    def _on_serial_banner(self, line: str) -> None:
        if line.startswith(("[OFFLINE]", "[SERIAL LOST]", "[SERIAL WRITE", "[SERIAL OVERFLOW]", "[WATCHDOG]", "[CAN ERR]")):
            self.preview.update_tx_state(banner=line)

    def _switch_page(self, idx: int) -> None:
        for i, b in enumerate(self.nav_btns):
            b.setChecked(i == idx)
        self.pages.setCurrentIndex(idx)

    def _toggle_hero(self, vis: bool) -> None:
        self.preview.setVisible(vis)

    def _quick_test_all(self) -> None:
        self._switch_page(0)
        self.p_deck.start_test_everything()

    def _reload_all_data(self) -> None:
        self.dataset = load_studio_dataset(self.paths)
        self.worker.set_can_map(self.dataset.can_map)
        self.p_cc.reload_dataset(self.dataset)
        self.p_captured.reload_dataset(self.dataset)
        self.p_notebook.reload_dataset(self.dataset)
        hw_info = self.dataset.active_profile.get("display_name", "BMW E90/E91 KOMBI")
        self.sub_lbl.setText(f"{hw_info}  |  DB: {len(self.dataset.can_ids)} CAN IDs, {len(self.dataset.check_control_rows)} CC-IDs")

    def _on_conn_changed(self, ok: bool, msg: str) -> None:
        self.btn_connect.blockSignals(True)
        self.btn_connect.setChecked(ok)
        self.btn_connect.setText("DISCONNECT" if ok else "CONNECT")
        self.btn_connect.blockSignals(False)
        self.conn_badge.setText("ONLINE" if ok else "OFFLINE")
        self.conn_badge.setObjectName("BadgeOk" if ok else "BadgeCrit")
        self.conn_badge.style().unpolish(self.conn_badge)
        self.conn_badge.style().polish(self.conn_badge)
        self.preview.update_tx_state(ign=2 if ok else 0, txmode=2 if ok else 0, banner=msg)
        if ok:
            self._reset_all_ui_to_default(ign_level=2, send_to_hw=False)
            self.p_cal.apply_to_firmware(burn_eeprom=False)
            self.p_deck.sync_initial_sliders()
        else:
            self._reset_all_ui_to_default(ign_level=0, send_to_hw=False)
            self.preview.update_tx_state(
                ign=0, txmode=1, rpm=0, speed=0, fuel=0, fuelrate=0,
                low=False, high=False, ffog=False, rfog=False, hb=False, seatbelt=False,
                backlight=False, ind="off", cc_set=set(), cruise_active=False,
                banner=msg,
            )

    def _on_stats_updated(self, stats: Dict[str, Any]) -> None:
        self.preview.update_rx_telemetry(stats)
        self.p_cc.update_live_stats(stats)
        self.p_captured.update_live_stats(stats)
        self.p_cal.update_live_stats(stats)
        up = stats.get("uptime_s")
        tmp = stats.get("outside_temp_c")
        tstr = f"{tmp:+.1f}C" if tmp is not None else "-"
        txt = (
            f"RX: {stats.get('rx_total', 0)} | IDs: {stats.get('rx_unique_ids', 0)}\n"
            f"Uptime: {up if up is not None else '-'}s | Temp: {tstr}"
        )
        if self.rx_lbl.text() != txt:
            self.rx_lbl.setText(txt)

    def closeEvent(self, event) -> None:
        try:
            self.p_gauges._sweep_timer.stop()
        except Exception:
            pass
        try:
            self.preview.gl.cleanup()
        except Exception:
            pass
        try:
            if self.worker.is_connected():
                self.worker.send_cli("alloff")
                self.worker.send_cli("ign 0")
                self.worker.send_cli("txmode 1")
                self.worker.send_cli("ign 0")
                self.worker.send_cli("txmode 1")
        except Exception:
            pass
        self.worker.shutdown()
        super().closeEvent(event)
