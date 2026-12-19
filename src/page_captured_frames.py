"""
Page 5: Captured CAN Frames (Live Bus ID Table + SQLite Sessions & External CSV Logs).
"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any, Dict

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from data_loader import list_log_csv_files, load_session_frames, redact_vin
from widgets_cluster import SectionCard


class PageCapturedFrames(QWidget):
    jump_to_custom_tx = Signal(str, str)

    def __init__(self, worker, dataset, paths, parent=None):
        super().__init__(parent)
        self.worker = worker
        self.dataset = dataset
        self.paths = paths
        self._row_by_id: Dict[int, int] = {}

        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 10, 14, 14)

        tabs = QTabWidget()
        lay.addWidget(tabs)

        # Tab 1: Live Captured CAN IDs Table
        live_tab = QWidget()
        lt = QVBoxLayout(live_tab)
        lcard = SectionCard("LIVE BUS CAPTURED CAN IDs", "Per-ID live counters, latest payload & DB verification badge")
        self.live_summary = QLabel("Unique Live IDs: 0 | Total RX Frames: 0")
        self.live_summary.setObjectName("MutedLabel")
        lcard.body.addWidget(self.live_summary)

        self.live_table = QTableWidget(0, 7)
        self.live_table.setHorizontalHeaderLabels(["CAN ID", "RX Count", "DLC", "Latest Raw Hex", "Signal Name", "DB Status", "Live Decoded"])
        self.live_table.setAlternatingRowColors(True)
        self.live_table.setEditTriggers(QTableWidget.NoEditTriggers)
        h = self.live_table.horizontalHeader()
        for idx, w_px in ((0, 78), (1, 78), (2, 46), (3, 195), (4, 155), (5, 130)):
            h.setSectionResizeMode(idx, QHeaderView.Interactive)
            self.live_table.setColumnWidth(idx, w_px)
        h.setSectionResizeMode(6, QHeaderView.Stretch)
        self.live_table.cellDoubleClicked.connect(self._on_live_dbl)
        lcard.body.addWidget(self.live_table, 1)
        lt.addWidget(lcard)
        tabs.addTab(live_tab, "Live Captured CAN IDs")

        # Tab 2: Historical SQLite Sessions
        db_tab = QWidget()
        dt = QVBoxLayout(db_tab)
        dcard = SectionCard("SQLITE RECORDED SESSIONS (bmw_e90_kombi.db)", "Inspect stored capture sessions & raw frames")
        srow = QHBoxLayout()
        self.session_combo = QComboBox()
        self.session_filter = QLineEdit()
        self.session_filter.setPlaceholderText("Filter CAN ID / decoded text...")
        btn_load_sess = QPushButton("Load Session Frames")
        btn_load_sess.setObjectName("ActionPrimary")
        btn_load_sess.clicked.connect(self._load_selected_session)
        srow.addWidget(self.session_combo, 3)
        srow.addWidget(self.session_filter, 2)
        srow.addWidget(btn_load_sess, 1)
        dcard.body.addLayout(srow)

        self.sess_table = QTableWidget(0, 6)
        self.sess_table.setHorizontalHeaderLabels(["Seq", "Bus ms", "CAN ID", "Signal Name", "Raw Hex", "Decoded Text"])
        self.sess_table.setAlternatingRowColors(True)
        self.sess_table.setEditTriggers(QTableWidget.NoEditTriggers)
        sh = self.sess_table.horizontalHeader()
        for idx in (0, 1, 2, 3, 4):
            sh.setSectionResizeMode(idx, QHeaderView.ResizeToContents)
        sh.setSectionResizeMode(5, QHeaderView.Stretch)
        dcard.body.addWidget(self.sess_table, 1)
        dt.addWidget(dcard)
        tabs.addTab(db_tab, "Saved DB Sessions")

        # Tab 3: External CSV Logs Viewer (logs/suite*.csv, logs/*.csv)
        csv_tab = QWidget()
        ct = QVBoxLayout(csv_tab)
        ccard = SectionCard("EXTERNAL LOG CSV BROWSER (logs/*.csv)", "Direct live reader for Suite 1-5 CSVs and frame dumps")
        crow = QHBoxLayout()
        self.csv_combo = QComboBox()
        btn_load_csv = QPushButton("Load CSV File")
        btn_load_csv.setObjectName("ActionPrimary")
        btn_load_csv.clicked.connect(self._load_selected_csv)
        btn_refresh_csv = QPushButton("Refresh File List")
        btn_refresh_csv.setObjectName("SmallPill")
        btn_refresh_csv.clicked.connect(self._populate_combos)
        crow.addWidget(self.csv_combo, 4)
        crow.addWidget(btn_load_csv, 1)
        crow.addWidget(btn_refresh_csv, 1)
        ccard.body.addLayout(crow)

        self.csv_table = QTableWidget(0, 1)
        self.csv_table.setAlternatingRowColors(True)
        self.csv_table.setEditTriggers(QTableWidget.NoEditTriggers)
        ccard.body.addWidget(self.csv_table, 1)
        ct.addWidget(ccard)
        tabs.addTab(csv_tab, "Suite + Log CSV Files")

        self._populate_combos()

    def reload_dataset(self, dataset) -> None:
        self.dataset = dataset
        self._populate_combos()

    def _populate_combos(self) -> None:
        self.session_combo.clear()
        for s in self.dataset.sessions:
            self.session_combo.addItem(
                f"Session #{s['session_id']} | {s.get('source_mode')} | {s.get('total_frames')} frames | {s.get('started_at')}",
                s["session_id"],
            )
        self.csv_combo.clear()
        for p in list_log_csv_files(self.paths.logs_dir):
            self.csv_combo.addItem(p.name, str(p))
        if self.session_combo.count() > 0:
            self._load_selected_session()
        if self.csv_combo.count() > 0:
            self._load_selected_csv()

    def update_live_stats(self, stats: Dict[str, Any]) -> None:
        rows = stats.get("rx_table") or []
        self.live_summary.setText(
            f"Unique Live IDs: {stats.get('rx_unique_ids', 0)}  |  Total RX Frames: {stats.get('rx_total', 0)}  |  TX Sent: {stats.get('tx_total', 0)}  (Double-click row to load into Custom TX)"
        )
        for r in rows:
            cid = r["can_id"]
            meta = self.dataset.can_map.get(cid, {})
            st = meta.get("verified_status") or "UNKNOWN_NEW"
            vals = [r["can_id_hex"], str(r["count"]), str(r["dlc"]), r["raw_hex"], r["signal_name"], st, r["decoded"]]
            if cid not in self._row_by_id:
                row_idx = self.live_table.rowCount()
                self.live_table.insertRow(row_idx)
                self._row_by_id[cid] = row_idx
                for c_idx, val in enumerate(vals):
                    self.live_table.setItem(row_idx, c_idx, QTableWidgetItem(val))
            else:
                row_idx = self._row_by_id[cid]
                for c_idx, val in enumerate(vals):
                    it = self.live_table.item(row_idx, c_idx)
                    if it is None:
                        self.live_table.setItem(row_idx, c_idx, QTableWidgetItem(val))
                    elif it.text() != val:
                        it.setText(val)

    def _on_live_dbl(self, row: int, _col: int) -> None:
        id_item = self.live_table.item(row, 0)
        hex_item = self.live_table.item(row, 3)
        if id_item and hex_item:
            self.jump_to_custom_tx.emit(id_item.text(), hex_item.text())

    def _load_selected_session(self) -> None:
        sid = self.session_combo.currentData()
        if sid is None:
            return
        flt = self.session_filter.text().strip().lower()
        rows = load_session_frames(self.paths.db_path, str(sid), limit=2000)
        if flt:
            rows = [r for r in rows if flt in f"{r['can_id_hex']} {r['signal_name']} {r['raw_hex']} {r['decoded_text']}".lower()]
        self.sess_table.setRowCount(len(rows))
        for i, r in enumerate(rows):
            for c, key in enumerate(("seq", "bus_ms", "can_id_hex", "signal_name", "raw_hex", "decoded_text")):
                self.sess_table.setItem(i, c, QTableWidgetItem(str(r.get(key, ""))))

    def _load_selected_csv(self) -> None:
        pstr = self.csv_combo.currentData()
        if not pstr:
            return
        p = Path(pstr)
        if not p.exists():
            return
        with p.open("r", encoding="utf-8", errors="replace", newline="") as f:
            reader = list(csv.reader(f))
        if not reader:
            return
        headers = reader[0]
        body = reader[1:1501]
        self.csv_table.setColumnCount(len(headers))
        self.csv_table.setHorizontalHeaderLabels(headers)
        self.csv_table.setRowCount(len(body))
        for r_i, row in enumerate(body):
            for c_i, val in enumerate(row[:len(headers)]):
                self.csv_table.setItem(r_i, c_i, QTableWidgetItem(redact_vin(val)))
        self.csv_table.resizeColumnsToContents()
